r"""Study 1's main-set outcome: the real runs' records read, audited, and assembled into the report.

What this is
------------
The post-lock composer the registry re-audit of 2026-12-04 found eight entries waiting on. After K,
each real run writes its record: Phase 1's verdict (§11), Phase 3's record
(``scripts/study1_phase3_run.py``), Phase 4's verdict and the main-set clone's
(``scripts/study1_phase4_run.py``), Phase 5's record (``scripts/study1_phase5_run.py``); and the K
step writes the lock-in gate's demotions (:mod:`gcpsig.supervised.lock_in_demotions`). This module
reads each one, refuses any it cannot vouch for, and assembles what §7.4 reports and what is
reported beside it:

1. the §7.4 outcome with its §10 standing
   (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`): the §7.5 routing and label, the
   base pattern, Outcome 5's criterion carried beside every outcome, Outcomes 8 and 13 satisfied
   together, and the battery overlay owed; and §7.7's attribution on it
   (:func:`battery_attribution_report`): on a base Outcome 1, 4, 6, 8 or 12, the battery record's
   verdicts read by :func:`gcpsig.alternatives.attribution.attribute` at the base outcome's level,
   or the overlay reported not run, or not applicable, with the reason; under the attribution,
   §7.7's residual and attributable fraction from §6.9.2's entry (:func:`residual_fraction_report`),
   a substantial residual making an Outcome-9 attribution a §7.5 mixed pattern with Outcome 9
   stated beside it with its own standing (:func:`residual_routing`; amendment 2026-12-06, ninth
   entry);
2. Outcome 13's pre-committed reading (amendment 2026-11-28, third entry), when its pattern is
   satisfied: Phase 3's period reading alone at §7.1's zones, and the Phase-4 rule that carried the
   enrichment (:func:`outcome_13_reading`);
3. the §12.1 ledger (:func:`gcpsig.supervised.ledger.assemble_ledger`), every entry listed with why
   it was not run where it was not, with an entry for each primary battery test the lock-in gate
   demoted at K, and those tests, with the gate's keys and reasons
   (:func:`battery_test_demotions_report`); and the phases the gate demoted at K, with its keys,
   its reasons and what §10 then reports of each (:func:`phase_demotions_report`), which add no
   ledger entry (§10: "its tests are not ledger entries");
4. §8's arms in one counted table across Phases 3, 4 and 5 (:func:`arms_table`): the Phase-3
   record's out-of-bound, error-list and strata rows, §6.1's 23 combinations beside the headline
   (the depth and kernel arms and the other windows), Test D's twelve perturbations under each
   rule, Phase 5's joint test on its two arms, and Phase 4's §6.6 test and Q on each of the two arms
   whose verdict is given (:func:`phase4_arm_rows`), each once; and beside them §8's active-egg
   strata with the count of events under 4 active eggs (:func:`active_egg_strata_reading`);
5. §7.8-C2's lag reading (:func:`lag_reading`) and §6.8.6's per-axis report (:func:`gate_axes`);
6. what the report states beside a reading (2026-12-04): §7.6's locus with the quantities it was
   read from (:func:`locus_reading`); on an Outcome-8 call, Test A's effect size against §9.2's
   boundary (:func:`outcome_8_reading`); on an Outcome-11 call, the rate at which a true null
   reads it (:func:`outcome_11_reading`); §6.1's table of 24 read one window at a time
   (:func:`grid_reading`); and the τ_s = 15 rung per level (:func:`tau_rung_reading`). A
   rejection §6.8.6's gate has no verdict on is reported under §7.5 with its base pattern
   (item 1) and ES_full, the floor and the gate's readings (item 5), as §7.7 asks;
7. beside Phase 4's §6.6 reading, §6.6's day-of-year diagnostic, "a label-free Phase-1 profile"
   deciding nothing, from Phase 1's own step, or the diagnostic reported not run
   (:func:`day_of_year_report`; the owner's decision of 2026-12-06,
   ``docs/preregistration_design_notes.md`` fourth entry, item 1).

The audits
----------
Every input is read as a real run's on the main set, at one commit, tied to R:

- **K's two readings of the battery's demotions agree** (:func:`lock_in_test_failures`): the
  primary battery tests K's demotions file says the gate demoted are exactly those K's
  ``registered.yaml`` leaves out of its surviving tests, as the gate held them at K. The battery
  record's demotions by K are held to those surviving tests by its own audit, so to the file too;
- **one commit**, R, K, or the freeze commit F, whose only difference from K is §7.8-D2's era
  freeze (:func:`run_commit_failures`, read through the era check's own chain rule; the owner's
  decision of 2026-12-06, seventh entry): Phase 1's and Phase 4's verdicts and the clone's name
  it, and Phases 3 and 5 name it through the Phase-1 verdict their hold released them on, whose
  sha256 must be the Phase-1 verdict's given here (:func:`commit_failures`); Phase 4's verdict
  names the Phase-1 verdict its fit was released on too, at its own commit (its reader's audit),
  and its sha256 is held to the one given here in the same way (2026-12-06);
- **tied to R**: every input's import manifest is clean and names R's blob for every module it
  imported (:func:`import_tie_failures`), as the lock-in gate ties a calibration verdict;
- **the Phase-1 hold has ended** with check 2's failure disclosed (§11, amendment 2026-12-27, second
  entry): :func:`gcpsig.acquisition.failure_disclosed.require_disclosed_release` at the runs'
  commit, on the Phase-1 verdict given and the release beside it, refused as a
  :class:`~gcpsig.acquisition.phase1_run.Phase1HoldError`; and every released run says of the
  failure what that release says (:func:`disclosure_failures`);
- **the era decision** every real run that makes or rebuilds a §4.5 match was released on
  (``era_check``; §10, amendment 2026-12-06, fourth entry): Phase 3's, Phase 5's, the
  supplementaries' and the battery's records each name one, in the form
  :func:`gcpsig.controls.era_freeze.admit_era_verdict` records it (:func:`era_named_failures`; the
  owner's decision of 2026-12-06, seventh entry), and all four name Phase 3's. The report states it
  (``era_check``), and, where the era match was adopted, that the §6.8.1 and §6.8.2 null controls
  calibrated the unrestricted match (:func:`era_check_report`; review round 5, K3);
- **Phase 3's record** (:func:`phase3_record_failures`): a real run, its span the main set, its
  registry the pinned snapshot, its configuration the registered one, its verdict §7.2's of its
  own zones, its §7.6 locus the rule's on the quantities it carries
  (:func:`locus_profile_failures`), and §8's active-egg strata cut on its events' own counts
  (:func:`strata_failures`);
- **Phase 4's** verdict and the clone's, by their own readers
  (:func:`gcpsig.controls.phase4_run.read_phase4_verdict`, ``read_clone_verdict``);
- **§8's Phase-4 arms**, optional (:func:`phase4_arm_failures`), each written by
  ``scripts/study1_phase4_arms.py``: read by their own reader
  (:func:`gcpsig.controls.phase4_arms.read_arm_verdict`), at the one commit, tied to R, one verdict
  an arm, and tied to the Phase-4 verdict given here by its sha256 and its two unscored counts. An
  arm §8 refused gives its refusal record instead (:func:`phase4_arm_refusal_failures`), read by
  its own reader (:func:`gcpsig.controls.phase4_arms.read_arm_refusal`), at the one commit, tied to
  R and to the Phase-4 verdict by its sha256, one record an arm and none beside a verdict; it is
  listed refused with its window and reason, apart from an arm not run. An arm with neither is
  listed not run with :data:`NOT_RUN_PHASE4_ARM`;
- **Phase 5's record** (:func:`phase5_record_failures`): a real run, its configuration the
  registered one, its span the main set and its registry the pinned snapshot (as Phase 3's), its
  zone §7.4's of its carrying reading, and its period-rule events Phase 3's. Its D² test and 1/IPR
  means are read from each central block's ``second_moment`` and ``diagnostics``, in the form the
  Phase-5 driver's owner gave on 2026-12-04, and enter the ledger from the primary arm's block
  (:class:`~gcpsig.supervised.ledger.Phase5LedgerValues`). D²'s block also carries each window's
  count of pairs left out, which the report states per window (:class:`D2PairsLeftOut`; amendment
  2026-12-04, third entry), and states D² not run, with its reason, where fewer than two windows on
  a side of its contrast have a D² (amendment 2026-12-06, eighth entry): its ledger entry is then
  listed not run. Beside D², for the primary arm and each arm with D², the report states §6.7's
  nonlinear reading (:func:`nonlinear_reading`; amendment 2026-11-28, fifth entry), exploratory and
  deciding nothing, read on the arm's central reading at §6.7's reading level, 0.05 (amendment
  2026-12-07, fourth entry: D² present at p < 0.05, the off-diagonal mean and the central joint,
  its own p not doubled, null at p ≥ 0.05); where D² is not run there is no D² to read, and the
  reading is not stated, with why. A record carrying neither D² nor 1/IPR, in every block, has them
  listed not run with the reason; one carrying them anywhere else, one without the other, in some
  blocks and not others, or in another form, is refused. Each central block also carries §6.7's
  three per-summary tests (the record's version 2, 2026-12-07), each p held to a permutation p at
  the registered B and each linear statistic to within its means (:func:`summary_tests_failures`);
  the report states them beside the joint test for every arm, deciding nothing
  (:func:`summary_tests_report`). Every permutation p the record carries (each central block's
  joint p and linear p, D²'s, each per-summary p and RBF p, and each period reading's) is
  ``(1 + k)/(B + 1)`` at K's registered B, read at that B and never at one the record states, so a
  record computed at another B is refused (:func:`permutation_p_failures`, 2026-12-07). Each
  arm's carrying reading is §6.7's: twice the smaller of its central and period p's, at most 1,
  the smaller carrying; or the one reading run, read alone, its p not doubled; or none, where
  neither ran; its carrier, statistic, floor and interval the carrier's own
  (:func:`carrying_reading_failures`, 2026-12-07). A reading left without a contrast is recorded
  not run with its reason (:func:`readings_not_run_failures`; amendment 2026-12-07, second
  entry). Each arm's windows and tiles left with fewer than two
  Phase-5 eggs, which the primary reading leaves out of its contrast and an arm refuses on where
  its removal made one short, leaving out one already short in the primary reading as the primary
  does, are read and reported (:class:`WindowsLeftOut`, :func:`windows_left_out_failures`;
  amendment 2026-12-06, eighth entry; the owner's decision of 2026-12-08, item 27 (a)). Its
  **era decision** is Phase 3's: the two records read
  one era-check verdict on one freeze and took one decision
  (:func:`gcpsig.controls.era_freeze.era_record_failures`; §10, amendment 2026-12-06, fourth entry).
- **§7.8's supplementaries' record**, optional (:func:`supplementaries_record_failures`), written
  by ``scripts/study1_supplementaries_run.py``: absent, all five are listed not run with
  :data:`NOT_RUN_SUPPLEMENTARIES`; given, it is audited as Phase 5's is (a real run, at the one
  commit, released on the Phase-1 verdict given here, tied to R, its span the main set, its
  registry the pinned snapshot, its two configurations K's), and tied to the other inputs: the
  Phase-3 record it read the carrying rule from is the one given here, by sha256, and A1's events
  are the Phase-5 record's (:func:`supplementaries_tie_failures`), and its era decision is the
  Phase-3 record's (:func:`era_tie_failures`). A1's period half (the owner's
  decision of 2026-12-05) ran only where Phase 5's period reading carried: the Phase-5 record it
  read its carrier from is the one given here, by sha256, and its blocks are that record's
  period-rule events; a period half run when the central reading carried is refused, and one not
  run states why, which is reported. A1's two halves, A2 and C1 then enter the ledger from it, and
  each supplementary it did not run is listed with its reason.
- **§6.9's battery record**, optional (:func:`battery_record_failures`), written by
  ``scripts/study1_battery_run.py``: absent, §7.7's attribution is reported not run where it is
  owed (:data:`NOT_RUN_BATTERY`); given, it is audited as the supplementaries' is (a real run, at
  the one commit, released on the Phase-1 verdict given here, tied to R, its span the main set, its
  registry the pinned snapshot), its echo of K is K's, its verdicts are at K's levels and are its
  own evaluation's, and a test carries none exactly where K's surviving tests or a dataset it
  records failed demoted it, and §6.9.2's residual block is its evaluation's, its β̂ the slope the
  entry states, its numbers finite where its reading is estimable
  (:func:`residual_record_failures`); and it is tied to the other inputs: the Phase-3 record whose carrying
  reading §6.9.1–§6.9.4 stratified, and the Phase-5 record whose carrying reading §6.9.9 read, are
  the ones given here, by sha256, and their readings those records' own
  (:func:`battery_tie_failures`), and its era decision is the Phase-3 record's
  (:func:`era_tie_failures`).
- **§6.6's day-of-year diagnostic's record**, optional (:func:`day_of_year_record_failures`),
  written by Phase 1's day-of-year step
  (:func:`gcpsig.acquisition.phase1_run.day_of_year_diagnostic`): absent, it is reported not run
  (:data:`NOT_RUN_DAY_OF_YEAR`); given, it is audited as a real run's (at the one commit, released
  on the Phase-1 verdict given here, its primary cleaning the one that verdict names, tied to R),
  its span the main set, its unit K's ``day_of_year.fixed_date_unit``, its construction the
  module's, and its departure and calendar profile consistent with each other and with every day
  of the main set. It decides nothing and enters no ledger.

What it does not do
-------------------
It recomputes no statistic: every number is the record's, and the rules it re-applies, §7.6's and
§7.7's, it applies to the records' own numbers, §7.7's through
:func:`gcpsig.alternatives.attribution.attribute`. An outcome §7.7's rules 1 to 3 attribute takes
the lock-in gate's standing for its own number joined with its base outcome's demotions, read from
K's demotions file (:func:`gcpsig.supervised.outcome.attributed_standing`; the owner's decision of
2026-12-06, fork B). From the battery record the ledger reads §6.9.5 under both its schemes,
§6.9.6, and each primary test the run left out, with the reason the record states (the owner's
decision of 2026-12-06: a failed auxiliary dataset, §6.9.9 "not evaluable", K's demotion). §7.8's
supplementaries are not run here: their record is a run of its own, and C2 and B1 need codings that
do not exist.

References
----------
- ``docs/pre_registration.md`` §6.1 ("How the 24 are read"), §6.9 ("Which reading the battery
  stratifies"), §6.9.9, §7.4 (Outcome 8's detection-margin caveat, Outcome 11's note), §7.5, §7.6,
  §7.7 (the attribution rules, "Underpowered coordinates", "Calibration and fallback"), §7.8 (A6,
  C2, the supplementaries), §6.8.6 ("Reporting. Per axis"), §8 (the arms' table), §10, §11, §12.1,
  the Lock-in clause.
- ``docs/preregistration_design_notes.md`` 2026-12-06 (second entry: forks A and B of §7.7's
  attribution).
- ``docs/amendments.md`` 2026-09-18 (both entries: §7.6's reporting), 2026-11-06 (Outcome 11's
  rate), 2026-11-13 (third entry: R, K and the verdicts' tie), 2026-11-19 (third entry: the
  table of 24), 2026-11-28 (first entry: the RBF cells' disclosure; third: Outcome 13's reading;
  sixth and seventh: the ledger and §7.5's demotions), 2026-11-29 (eighth entry: the Phase-1
  hold), 2026-12-06 (fifth, seventh and ninth entries: §7.7's residual and fraction, and where a
  substantial residual routes).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any, Final, get_args

import numpy as np
import numpy.typing as npt

import gcpsig.alternatives.attribution as at
import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_run as br
from gcpsig.acquisition.day_of_year import TOLERANCES, in_new_year_window, read_against
from gcpsig.acquisition.failure_disclosed import require_disclosed_release
from gcpsig.acquisition.phase1_run import (
    DAY_OF_YEAR_CONTROL_ID,
    DAY_OF_YEAR_DECIDES,
    REGISTRY_SNAPSHOT_SHA256,
    RELEASED_CLEANING_KEYS,
    Phase1HoldError,
    Phase1Reading,
    day_of_year_construction,
    read_phase1_verdict,
)
from gcpsig.alternatives.attribution import (
    ALPHA as BATTERY_ALPHA,
)
from gcpsig.alternatives.attribution import (
    Attribution,
    BatteryVerdicts,
    Coordinate,
    MaskFamily,
    attribute,
    per_test_alpha,
)
from gcpsig.alternatives.day_of_week import DayOfWeekResult, StratumEffect
from gcpsig.alternatives.spectral_band import BandComparison, SpectralBandResult
from gcpsig.anomaly.enrichment import AGGREGATE_P_THRESHOLD
from gcpsig.audit.post_lock_freeze import ERA_FREEZE_REL, commit_chain_failures
from gcpsig.config import MAIN_SET
from gcpsig.controls.era_freeze import ERA_RECORD_FIELDS, era_record_failures
from gcpsig.controls.genuineness import AxisStatus, GateVerdict
from gcpsig.controls.phase4_arms import (
    SECTION_8_ARMS,
    Phase4ArmReading,
    Phase4ArmRefusalReading,
    read_arm_refusal,
    read_arm_verdict,
)
from gcpsig.controls.phase4_run import (
    Phase4CloneReading,
    Phase4Reading,
    read_clone_verdict,
    read_phase4_verdict,
)
from gcpsig.controls.runners._verdict import git_blob_sha
from gcpsig.controls.runners.era_check import clean_adoption_rate
from gcpsig.eventset.epochs import MERGED_SEPARATOR, epoch_labels
from gcpsig.eventset.plan import LOCKED_DURATIONS
from gcpsig.mmd.bootstrap import interval_above_zero
from gcpsig.network.lagged import (
    LaggedCorrelationResult,
    LaggedPeriodResult,
    ShadowComparison,
    SummaryComparison,
)
from gcpsig.network.phase5 import SUMMARY_NAMES as PHASE5_SUMMARY_NAMES
from gcpsig.network.phase5_run import ARMS as PHASE5_ARMS
from gcpsig.network.phase5_run import INTERVAL_P, Phase5Config
from gcpsig.network.phase5_run import RECORD_SCHEMA_VERSION as PHASE5_RECORD_SCHEMA_VERSION
from gcpsig.network.phase5_run import REFUSAL_FIELDS as PHASE5_REFUSAL_FIELDS
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS
from gcpsig.paths.signature import LOCKED_DEPTHS
from gcpsig.registered import RegisteredValues
from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.lag_structure import (
    LAG_DECAY_THRESHOLD,
    LagStructure,
    classify_lag_readout,
    lag_readout_contrast,
)
from gcpsig.supervised.ledger import (
    LEDGER_ITEMS,
    Category,
    EntryState,
    MultipleComparisonLedger,
    Phase5LedgerValues,
    assemble_ledger,
    battery_run_owed,
    day_of_week_failures,
)
from gcpsig.supervised.level_locus import (
    CORRELATION_LEVEL2_MIN,
    CORRELATION_LEVEL5_MAX,
    DIRECTIONAL_ODD_SHARE_MIN,
    LEVEL_LOCUS_C,
    LEVEL_LOCUS_DEPTH,
    LEVEL_LOCUS_TAU,
    PERSISTENCE_SHARE_MAX,
    LevelLocus,
    LocusQuantities,
)
from gcpsig.supervised.lock_in_demotions import (
    BATTERY_PRIMARY_TESTS,
    DEMOTABLE_PHASES,
    OUTCOMES_READ_THROUGH_PHASE5,
    PHASE_4,
    PHASE_5,
    LockInRecord,
    battery_demotions_problem,
    phase_demotions_problem,
    with_phase_demotion,
)
from gcpsig.supervised.outcome import (
    ATTRIBUTED_STANDING_RULE,
    AttributedStanding,
    BaseOutcome,
    GenuinenessGate,
    LockInDemotions,
    OutcomeInputs,
    Phase5Reading,
    Phase5Resolution,
    ReportedOutcome,
    assemble_reported_outcome,
    attributed_standing,
    read_phase5,
)
from gcpsig.supervised.period_rule import N_SHADOWS, Rule
from gcpsig.supervised.phase3.driver import ARMS as RECORD_ARMS
from gcpsig.supervised.phase3.reports import (
    ACTIVE_EGG_STRATA,
    ARMS_ALPHA,
    STRATA_RULE,
    STRATUM_EMPTY,
    STRATUM_TOO_FEW,
    ArmRow,
    Direction,
    SignedShift,
    arms_reading,
    arms_reading_of,
    shift_direction,
    stratum_label,
)
from gcpsig.supervised.phase3.run import (
    HEADLINE_DEPTH,
    HEADLINE_KERNEL,
    HEADLINE_T,
    KERNELS,
    TEST_A_REJECTING_ZONES,
    Phase3Config,
)
from gcpsig.supervised.supplementaries_run import SCHEMA_VERSION as SUPPLEMENTARIES_SCHEMA_VERSION
from gcpsig.supervised.supplementary import EventScan, PerEventContributions, SubWindowScanResult
from gcpsig.supervised.test_d import PERTURBATION_LABELS, ROBUSTNESS_LABELS
from gcpsig.supervised.test_d import window_robust as section_6_4_criterion

#: The report's form; a report of another version is not this module's. 2 since 2026-12-06 (the
#: owner's decision, docs/preregistration_design_notes.md 2026-12-06): §8's Phase-4 arms changed the
#: arms table's shape (``not_run.phase4`` a dict; ``phase4_rows``, ``phase4_rules`` and ``refused``
#: added; ``ArmsTableRow.p_value`` and ``headline_p`` optional, ``band`` and
#: ``headline_statistic`` added) while it stayed at 1. 3 since the same day: §7.7's attribution
#: added (``battery_attribution``; ``inputs.battery`` where a battery record is given). 4 since
#: the same day: the primary battery tests the lock-in gate demoted at K, read from K's demotions
#: file, added (``battery_test_demotions``), each also a §12.1 ledger entry. 5 since the same day:
#: an outcome §7.7's rules 1 to 3 attribute is given its standing (fork B, the owner's decision of
#: 2026-12-06): ``battery_attribution.attributed_standing`` added, its ``outcome_standing`` set for
#: rules 1 to 4, and ``outcome_standing_not_read`` removed. 6 since the same day: §8's arms the
#: Phase-3 run refused at a window or tile are listed apart from those not run
#: (``arms.refused.phase3`` added; until then a refusal sat in ``arms.not_run.phase3``). 7 since the
#: same day: the phases the lock-in gate demoted at K, read from K's demotions file (form 3), added
#: (``phase_demotions``). 8 since the same day (the owner's decision): each ledger entry carries
#: ``reasons``, the reason the battery record states for a primary test its run left out, and
#: §6.9.5's entry holds both schemes' statistics, each named by its scheme. (Two branches built 6
#: and 7 apart on 2026-12-06; they were renumbered in merge order.) 9 since the same day (the
#: owner's decisions, docs/preregistration_design_notes.md 2026-12-06 fifth entry, items 1 and 2):
#: §6.9.5's ledger entry holds the weekday/weekend contrast once and each scheme's per-stratum
#: MMD², two and seven, named by scheme and stratum, in place of each scheme's contrast and two
#: MMD² values; and the ledger's ``unread_sources`` lists the battery's archive run where the base
#: outcome engages the battery and no battery record is given. 10 since the same day (the owner's
#: decision, docs/preregistration_design_notes.md 2026-12-06 fourth entry, item 1): §6.6's
#: day-of-year diagnostic, Phase 1's own step, reported beside §6.6 (``day_of_year``, with
#: ``inputs.day_of_year`` where its record is given), or reported not run. 11 since the same day
#: (amendment 2026-12-06, sixth entry): Phase 5's arms §8 refused at a window or tile are listed
#: (``arms.refused.phase5``); each Phase-5 arm's eggs left out of its windows' matrices are reported
#: (``phase5.eggs_left_out``), and D²'s windows left out of its contrast
#: (``event_windows_without_d2`` and ``baseline_windows_without_d2`` in each arm's
#: ``phase5.d2_pairs_left_out``).
#: 12: since the same day (amendment 2026-12-06, eighth entry): Phase 5's windows and tiles left
#: with fewer than two Phase-5 eggs, which the primary reading leaves out of its contrast, are
#: reported by arm (``phase5.windows_left_out``); D² recorded not run is stated, with its reason
#: (``d2_not_run`` in ``phase5.second_moment_and_diagnostics`` and each arm's, and the ledger's
#: D² entry not run with it); §7.8-A1's eggs left out of its lag-augmented matrices are reported
#: in the supplementaries' result; and §6.9.9's pairs left out for zero variance in the battery's
#: mask-family entry (``pairs_left_out``).
#: 13 since the same day (amendment 2026-12-06, fifth, seventh and ninth entries; 12 was taken the
#: same day by a branch built beside this one): §7.7's residual at the least-exposed unit and
#: attributable fraction, read from the battery record's §6.9.2 entry, are stated
#: (``battery_attribution.residual_fraction``), not estimable for an attribution other than Outcome
#: 9; a substantial residual makes an Outcome-9 attribution a §7.5 mixed pattern, so
#: ``battery_attribution.attribution`` then names no outcome and carries the §7.5 text, with
#: ``section_7_5_label`` added, and Outcome 9 is stated beside it with its own standing
#: (``outcome_beside`` added).
#: 14 since 2026-12-07: §6.7's nonlinear reading (amendment 2026-11-28, fifth entry) is stated beside
#: D², for the primary arm (``phase5.nonlinear_reading``) and each arm with D²
#: (``phase5.arms_nonlinear_reading``), not read and saying why (:func:`nonlinear_reading`); and the
#: ledger's entry for an Outcome 9 stated beside a §7.5 mixed pattern says so
#: (:data:`gcpsig.supervised.ledger.ATTRIBUTED_BESIDE_SECTION_7_5`), the label of a key it already
#: had.
#: 15 since the same day: §6.7's per-summary tests are stated beside the joint test, for every
#: arm's central reading (``phase5.summary_tests``: the joint's p and statistic, and each summary's
#: linear headline p and statistic, RBF p and means), read from the Phase-5 record's version 2
#: (:data:`gcpsig.network.phase5_run.RECORD_SCHEMA_VERSION`), deciding nothing
#: (:data:`SUMMARY_TESTS_DECIDE`); and §6.7's nonlinear reading is read at its level (amendment
#: 2026-12-07, fourth entry; :data:`NONLINEAR_READING_LEVEL`) on each arm's central reading, from
#: D²'s p, the off-diagonal mean's own p and the central joint's own p: ``read`` true, ``reading``
#: §6.7's sentence or that its condition does not hold, with the new keys ``halves``, ``p_values``
#: and ``level``; not stated only where D² is not run or the per-summary tests are absent. Its old
#: reasons, the absent level and the absent p, are retired.
#: 16 since the same day (the owner's decision of 2026-12-07 on round 0's finding 1): §7.4's
#: signed aggregate shift S is stated beside the verdict whenever Test A rejects
#: (``signed_shift_reading``: S, its two one-sided p-values, the direction, §7.4's reading of it
#: and whether Outcome 1 is called), and where it does not, not stated and saying why. It decides
#: nothing: the outcome is the sign-blind rules'.
#: 17 since the same day (amendment 2026-12-07, second entry), reading the Phase-5 record's version
#: 3: a Phase-5 reading recorded not run is stated with its reason (``phase5.readings_not_run`` by
#: arm, and ``phase5.not_run`` where neither of the primary's ran); with one not run, Phase 5 is
#: read by the other alone, its p not doubled; with neither, the zone is §7.4's reading of a Phase
#: 5 not run and §7's outcomes read it as §10 reads a Phase 5 demoted by its own Type-I control
#: (``phase_demotions`` names Phase 5, demoted by :data:`PHASE5_NOT_RUN_KEY`, and the outcomes read
#: through Phase 5 are held unreachable by it); a central reading not run has its per-summary tests,
#: its D² and 1/IPR and its nonlinear reading stated not run with its reason, and no per-window eggs
#: left out (``central_not_run`` in ``phase5.eggs_left_out``); an arm with neither reading run is
#: listed not run in ``arms.not_run.phase5`` and has no row. The carrying reading is now tied whole:
#: its carrier, statistic, floor and interval, not its p alone (:func:`carrying_reading_failures`).
#: 18 since 2026-12-08 (review round 13, K3): the ``phase4`` block carries §6.6's three
#: sensitivity arms' min-p, which §6.6 reports and which decide nothing
#: (``phase4.sensitivity_arm_p_values`` by arm, ``None`` for the Peace-Day arm where it has no
#: scored event; :attr:`~gcpsig.controls.phase4_run.Phase4Reading.sensitivity_arm_p_values`). The
#: same round's K2 made ``phase4.n_skipped`` and ``phase4.n_partial`` the whole grid's, holdout
#: included, with no key of their own moved. Within 18 as well (review round 14, I1, merged the
#: same series before any report was written): each refusal copied into ``arms.refused.phase5``
#: carries ``removed``, the eggs the arm's own removal took from the primary's window.
#: 19 since 2026-12-08 (review round 5, K3): ``era_check`` states the era decision Phase 3's record
#: names (adopted, and its failing epochs) and, where §7.8-D2's era match was adopted, that the
#: §6.8.1 and §6.8.2 null controls calibrated the unrestricted match (:func:`era_check_report`;
#: §10, the §7.8-D2 bullet, amendment 2026-12-06, fourth entry).
#: 20 since 2026-12-09 (the owner's decision on item 1 (a), amendment 2026-12-08, eighth entry):
#: ``signed_shift_reading`` states S's ``rule``, the window rule whose windows S was read on, the
#: one carrying Test A, which the Phase-3 record's ``signed_shift`` now carries and the report holds
#: to the record's carrier (:func:`signed_shift_failures`); under the period rule S is read on its
#: tiles, ``n_events`` its blocks and ``n_baselines`` their shadow schedules. The same day (item
#: 21 (b)) the Phase-5 record's version 8 and the battery record's version 7 are read, whose
#: ``window_sharing`` gained the period rule's ``period_tiles`` (amendment 2026-12-09, seventh
#: entry); the report reads no field of it.
#: 21 since 2026-12-09 (the owner's decision on review round 2's K1, §10's two bullets read
#: apart, built 2026-12-08 as version 19 on its own branch and renumbered at the merge): a primary
#: test a failed auxiliary dataset demoted reads ``no_reading`` in ``battery_attribution.engaged``
#: and ``descriptive``, where it read ``demoted``, and is named in the attribution's new
#: ``no_reading``, not its ``demoted``; no signature naming it is asserted.
#: 22 since 2026-12-10 (amendment 2026-12-08, seventh entry: §9.5 retired, E ten by rule):
#: ``era_check`` gains ``merged_epoch_count``, E′, the freeze's epoch count after the merge, and
#: ``clean_adoption_rate``, a clean archive's probability of adopting the era-augmented match at
#: E′, 1 − (1 − 0.0924)^E′ (:func:`era_check_report`). Both are reported; neither decides.
#: 23 since 2026-12-10 (review round 3, K1; built as 22 on its own branch and renumbered at the
#: merge after C7's 22): Outcome 13's reading states, in every reading, the reported anomaly §7.4
#: makes the result (``outcome_13_reading.reported_anomaly``: the disagreement, and roster
#: composition and seasonal period named as the unmatched covariates), which it had stated, inside
#: reading (a)'s text, under that reading alone. Within 23 as well
#: (review round 3, I1; the owner's decision of 2026-12-10, amendment 2026-12-10, second entry), the
#: battery record's version 9 is read: beside a Phase 5 with neither reading run its Phase-5 carrier
#: is ``None`` (``battery_attribution.reading.phase5``), §6.9.9's entry reads no reading
#: (:data:`gcpsig.alternatives.battery_run.NO_PHASE5_READING`), named among the tests the run left
#: out, and §7.7's attribution of a base Outcome 12, the one base outcome the battery attributes
#: that stays reachable there, is read from §6.9.1–§6.9.4 as usual, where the report had been
#: refused. Within 23 as well (review round 3, K2; the owner's decision of 2026-12-10, amendment
#: 2026-12-10, first entry), ``test_a_grid.rates`` states the M §6.1's rates were drawn at, 450
#: (``measured_at.m_events``), beside K's (``locked.m_events``); its flag ``at_the_locked_values``
#: compares the two values §6.1's re-measurement reads, c and N_cal, and no M. Within 23 as well
#: (review round 3, K2's rename; the code note of draft [E-1], amendment 2026-12-10, first entry,
#: which the owner read on 2026-12-10), that flag is named ``at_the_locked_c_and_n_cal``, which is
#: what it compares.
#: 24 since 2026-12-10 (review round 7, K1): ``era_check`` gains ``disclosure``, §7.8-D2's
#: statement that the check's power against an era imbalance that does inflate Test A is
#: unmeasured (:data:`ERA_CHECK_POWER_UNMEASURED`), in every report. It decides nothing.
#: 25 since 2026-12-27 (that day's second amendment): ``phase1_failure_disclosed``, what §11 has
#: every report say of check 2's failure, and an Outcome 2 worded as not reproduced to its band
#: (:func:`outcome_2_as_disclosed`).
#: Nothing reads the report's version: the report is the run's last output, written once and read
#: back whole (:func:`write_outcome_report`).
OUTCOME_REPORT_SCHEMA_VERSION: Final[int] = 25
#: The report's file name.
OUTCOME_REPORT_FILE: Final[str] = "study1_main_set_outcome.json"

_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")

#: Why the Phase-5 record's two ledger entries are not run.
NOT_RUN_PHASE5_LEDGER: Final[str] = (
    "Not run: this Phase-5 record (gcpsig.network.phase5_run.phase5_record) carries neither "
    "second_moment (D²) nor diagnostics (1/IPR) in any central block, so neither is read; nothing "
    "is put in their place."
)
#: The key under which §7's outcomes read a Phase 5 not run "as §10 reads a Phase 5 demoted by its
#: own Type-I control" (amendment 2026-12-07, second entry): it demotes Phase 5 and the outcomes
#: read through it (:data:`gcpsig.supervised.lock_in_demotions.OUTCOMES_READ_THROUGH_PHASE5`) as
#: the gate's ``pseudorandom_control.phase5`` would, so the report names it where §10 names the
#: failed control. It is not a control: no control failed, and the report says so.
PHASE5_NOT_RUN_KEY: Final[str] = "phase5.not_run"
#: Why Phase 5 is reported not run, and how §7 reads it; the two readings' reasons follow.
PHASE5_NOT_RUN: Final[str] = (
    "Not run: neither of Phase 5's readings has a contrast, so Phase 5 is reported as not run, and "
    "§7's outcomes read it as §10 reads a Phase 5 demoted by its own Type-I control (§6.7, "
    "amendment 2026-12-07, second entry); no control failed. The readings' reasons: "
)
#: Why an entry, a per-summary test or a reading of a central reading recorded not run is not
#: stated; the record's reason follows.
NOT_RUN_PHASE5_CENTRAL: Final[str] = (
    "Not run: the Phase-5 record states its central reading not run (§6.7, amendment 2026-12-07, "
    "second entry: fewer than two event windows or fewer than two baseline windows, so no "
    "contrast; it decides nothing), so nothing is read on it. The record's reason: "
)
#: Why §6.9.5's and §6.9.6's ledger entries are not run when no battery record is given.
NOT_RUN_BATTERY_LEDGER: Final[str] = (
    "Not run: no battery record was given (scripts/study1_battery_run.py, whose record carries "
    "§6.9.5 and §6.9.6 on the main set)."
)
#: Why §6.9.5's or §6.9.6's ledger entry is not run where the battery's run refused it, the
#: record's reason following (:func:`gcpsig.alternatives.battery_run.exploratory_entries`: no
#: events, or a window with no power outside DC). Until 2026-12-06 the composer read neither section
#: of the record given, and listed both not read.
REFUSED_BATTERY_LEDGER: Final[str] = "Not run: the battery's archive run refused it: "
#: Why §7.8's five supplementaries are not run when no supplementaries' record is given.
NOT_RUN_SUPPLEMENTARIES: Final[str] = (
    "Not run: no supplementaries' record was given (scripts/study1_supplementaries_run.py). A1, A2 "
    "and C1 read contrasts rebuilt from the cleaned archive (Phase 5's central windows, and its "
    "period tiles where its period reading carried; Test A's central windows and matched "
    "baselines; the carrying rule's contrast), which only that run "
    "rebuilds, and the Phase-3 record saves none of them. C2 needs a valence coding and B1 §6.9.8's "
    "origin coding, neither of which exists."
)
#: Why one of §8's arms has no Phase-4 rows in the table.
NOT_RUN_PHASE4_ARM: Final[str] = (
    "Not run: neither a verdict nor a refusal record of this arm's Phase-4 run was given "
    "(scripts/study1_phase4_arms.py, which re-runs §6.6's test with Q on the arm, amendment "
    "2026-11-12, decision 3). An arm run that meets a window the primary scores and the arm's "
    "removal leaves short is refused (§8), writes no verdict and records its refusal, which is "
    "reported as refused, not here. The Phase-4 verdict's own sensitivity arms are §6.6's, not §8's."
)
#: Why §6.6's day-of-year diagnostic is reported not run when no record of it is given.
NOT_RUN_DAY_OF_YEAR: Final[str] = (
    "Not run: no record of §6.6's day-of-year diagnostic was given (Phase 1's day-of-year step, "
    "scripts/study1_phase1_run.py day-of-year). It decides nothing: the headline's exclusion of 29 "
    "December to 4 January is unconditional."
)


class OutcomeInputError(ValueError):
    """An input the composer cannot vouch for, with every reason found.

    Attributes
    ----------
    source
        Which input: ``"phase3"``, ``"phase4"``, ``"phase4_clone"``, ``"phase4_arms"``,
        ``"phase5"``, ``"supplementaries"``, ``"battery"``, ``"day_of_year"``, ``"lock_in"``, or
        ``"inputs"`` for a check across them.
    failures
        Every reason, one a string.
    """

    def __init__(self, source: str, failures: Sequence[str]) -> None:
        super().__init__(f"{source}: " + "; ".join(failures))
        self.source = source
        self.failures = tuple(failures)


@dataclass(frozen=True)
class InputDocument:
    """One input as the composer reads it: its parsed JSON and its file's sha256."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    @classmethod
    def read(cls, path: Path) -> InputDocument:
        """Read ``path`` as JSON, keeping the sha256 of its bytes.

        Raises
        ------
        OSError
            If the file cannot be read.
        ValueError
            If it is not a JSON object.
        """
        data = Path(path).read_bytes()
        document = json.loads(data)
        if not isinstance(document, dict):
            raise ValueError(f"{path} is not a JSON object")
        return cls(Path(path), hashlib.sha256(data).hexdigest(), document)


# ----------------------------------------------------------------------------- shared readings


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _interval(value: object) -> tuple[float, float] | None:
    if not isinstance(value, list) or len(value) != 2:
        return None
    lo, hi = _number(value[0]), _number(value[1])
    return None if lo is None or hi is None else (lo, hi)


def _json_equal(recorded: object, expected: object) -> bool:
    """Whether ``recorded`` is ``expected`` after a JSON round trip, compared exactly by type."""
    want = json.loads(json.dumps(expected))
    return _same(recorded, want)


def _same(a: object, b: object) -> bool:
    if isinstance(b, dict):
        return isinstance(a, dict) and a.keys() == b.keys() and all(_same(a[k], b[k]) for k in b)
    if isinstance(b, list):
        return isinstance(a, list) and len(a) == len(b) and all(map(_same, a, b))
    return type(a) is type(b) and a == b


def _released_on(record: Mapping[str, Any], what: str) -> list[str]:
    """Whether a record names the Phase-1 verdict its hold released it on, by commit and sha256."""
    seen = record.get("phase1_verdict")
    if not isinstance(seen, dict):
        return [f"{what} names no Phase-1 verdict it was released on: {seen!r}"]
    failures = []
    if not isinstance(seen.get("git_commit"), str) or not _COMMIT.fullmatch(seen["git_commit"]):
        failures.append(f"{what}'s Phase-1 verdict names no commit: {seen.get('git_commit')!r}")
    if not isinstance(seen.get("sha256"), str) or not _SHA256.fullmatch(seen["sha256"]):
        failures.append(f"{what}'s Phase-1 verdict names no sha256: {seen.get('sha256')!r}")
    return failures


def cleaning_named_failures(named: object, what: str) -> list[str]:
    """Why ``named`` is not a real run's record of the cleanings it read; empty when it is.

    A real run records each archive it read, by arm, as
    :func:`gcpsig.acquisition.phase1_run.read_released_cleaning` returned it (``phase1_cleaning``,
    2026-12-06): the primary analysis's always, and §8's error-list arm's where it was given one
    (``None`` where not). Each names its clean record by a sha256 and is of its own arm. Whether
    those records are the ones the Phase-1 verdict given here names is
    :func:`cleaning_release_failures`'.
    """
    if not isinstance(named, dict) or not isinstance(named.get("primary"), dict):
        return [f"{what} names no cleaning it read: {named!r:.80}"]
    failures = []
    for arm, seen in named.items():
        if arm not in RELEASED_CLEANING_KEYS:
            failures.append(f"{what} names a cleaning of no arm Phase 1 cleans: {arm!r}")
        elif seen is None:
            continue
        elif not isinstance(seen, dict) or not (
            isinstance(seen.get("record_sha256"), str) and _SHA256.fullmatch(seen["record_sha256"])
        ):
            failures.append(f"{what}'s {arm} cleaning is named by no sha256: {seen!r:.80}")
        elif seen.get("arm") != arm:
            failures.append(f"{what}'s {arm} cleaning is of the {seen.get('arm')!r} arm")
    return failures


def error_list_read_failures(named: object, not_run: object, what: str) -> list[str]:
    """Why a Phase-3 or Phase-5 record's error-list arm and the cleanings it names disagree.

    The run reads §8's error-list arm's archive exactly when it is given one, and records the arm
    not run exactly when it is not (``NOT_RUN_ERROR_LIST``): so an arm run or refused names the
    cleaning it read (``phase1_cleaning["error_list"]``), and an arm not run names none
    (2026-12-06). A record naming no cleanings at all is :func:`cleaning_named_failures`' to refuse.
    """
    if not isinstance(named, dict) or not isinstance(not_run, dict):
        return []
    read = named.get("error_list") is not None
    if read is ("error_list" in not_run):
        return [
            f"{what}'s error-list arm is {'not run' if 'error_list' in not_run else 'run'} and "
            f"it names {'a' if read else 'no'} cleaning it read for the arm"
        ]
    return []


def era_named_failures(named: object, what: str) -> list[str]:
    """Why ``named`` is not a real run's record of the era decision it was released on; empty if it is.

    §10 adopts §7.8-D2's era-augmented match, once any epoch fails, "in every §4.5 match the
    main-set analyses make" (amendment 2026-12-06, fourth entry), so every real run that makes or
    rebuilds one (Phase 3, Phase 5, the supplementaries and the battery) is released by the era
    check's verdict (:func:`gcpsig.controls.era_freeze.admit_era_verdict`) and records the decision
    it was released on (``era_check``, :attr:`~gcpsig.controls.era_freeze.EraDecision.record`). A
    real record names one: the owner's decision of 2026-12-06 (seventh entry) requires the field,
    and no protocol text keeps a real run made before the era hold was built. It holds each of
    :data:`~gcpsig.controls.era_freeze.ERA_RECORD_FIELDS`: the verdict and the freeze by sha256,
    the merged epochs as a non-empty list, the failing epochs as a list of labels, and the decision
    the era check's own rule gives them (the match adopted exactly when an epoch failed,
    :func:`gcpsig.controls.runners.era_check.era_check_verdict`). Whether two records name one
    decision is :func:`gcpsig.controls.era_freeze.era_record_failures`'.
    """
    if not isinstance(named, dict):
        return [f"{what} names no era decision it was released on: {named!r:.80}"]
    missing = [key for key in ERA_RECORD_FIELDS if key not in named]
    if missing:
        return [f"{what}'s era decision has no {missing}"]
    failures = [
        f"{what}'s era decision names its {key} by no sha256: {named[key]!r:.80}"
        for key in ("sha256", "freeze_sha256")
        if not (isinstance(named[key], str) and _SHA256.fullmatch(named[key]))
    ]
    failing = named["failing_epochs"]
    if not (isinstance(failing, list) and all(isinstance(label, str) for label in failing)):
        failures.append(f"{what}'s era decision names its failing epochs as {failing!r:.80}")
    elif named["adopted"] is not bool(failing):
        failures.append(
            f"{what}'s era decision reads adopted {named['adopted']!r} with failing epochs "
            f"{failing}: the match is adopted exactly when an epoch fails"
        )
    merged = named["merged_epochs"]
    if not (isinstance(merged, list) and merged):
        failures.append(f"{what}'s era decision names its merged epochs as {merged!r:.80}")
    return failures


def era_cut_failures(named: object, epoch_count: int) -> list[str]:
    """Why the era decision's freeze is not cut at K's E; empty when it is (or not read here).

    §7.8-D2 cuts the main set into E roster epochs, E from K (``era_check.epoch_count``, ten by
    rule: amendment 2026-12-08, seventh entry), and each run's hold compares the freeze it read
    with its own ``--registered`` file's E (:func:`gcpsig.controls.era_freeze.admit_era_verdict`),
    which need not be K's. The record names the freeze by sha256 and its merged epochs
    (``merged_epochs``), each labelled by the roster epochs it joins
    (:data:`~gcpsig.eventset.epochs.MERGED_SEPARATOR`), and those are ``e00`` ... for E epochs
    (:func:`~gcpsig.eventset.epochs.epoch_labels`), so the freeze's E is read from the record the
    composer already ties every §4.5 match to (review round 7's E guard). A record whose form
    :func:`era_named_failures` refuses is left to it.
    """
    if not isinstance(named, dict):
        return []
    merged = named.get("merged_epochs")
    if not (isinstance(merged, list) and merged):
        return []
    labels = [row.get("label") if isinstance(row, dict) else None for row in merged]
    if not all(isinstance(label, str) for label in labels):
        return [f"the era decision names its merged epochs by no labels: {labels!r:.80}"]
    members = [m for label in labels for m in str(label).split(MERGED_SEPARATOR)]
    if members != list(epoch_labels(epoch_count)):
        return [
            f"the era decision's freeze is cut into {members!r:.80}, not K's E = {epoch_count} "
            f"epochs ({', '.join(epoch_labels(epoch_count)[:2])}, ...)"
        ]
    return []


def era_tie_failures(phase3: object, other: object, what: str) -> list[str]:
    """Why ``what``'s era decision is not the Phase-3 record's; empty when it is.

    The supplementaries and the battery rebuild Phase 3's and Phase 5's §4.5 matches from the
    archive (``prepare_phase3``, ``prepare_phase5``), and §10 adopts the era match in every one of
    them (amendment 2026-12-06, fourth entry), so each rebuild takes the decision Phase 3's run
    took: one verdict, one freeze, one decision. Read by the rule the composer holds Phase 3's and
    Phase 5's records to (:func:`gcpsig.controls.era_freeze.era_record_failures`), whose messages
    call the second record Phase 5's; here they name it ``what``.
    """
    return [failure.replace("Phase 5", what) for failure in era_record_failures(phase3, other)]


def _real_run_failures(record: Mapping[str, Any], what: str) -> list[str]:
    failures = []
    if record.get("synthetic_stand_in") is not False:
        failures.append(
            f"{what} is not a real run: synthetic_stand_in reads "
            f"{record.get('synthetic_stand_in')!r}"
        )
    failures.extend(_released_on(record, what))
    failures.extend(cleaning_named_failures(record.get("phase1_cleaning"), what))
    failures.extend(era_named_failures(record.get("era_check"), what))
    return failures


def _manifest_of(document: Mapping[str, Any], *, in_provenance: bool) -> object:
    if not in_provenance:
        return document.get("import_manifest")
    provenance = document.get("provenance")
    return provenance.get("import_manifest") if isinstance(provenance, dict) else None


def import_tie_failures(what: str, manifest: object, blobs_at_r: Mapping[str, str]) -> list[str]:
    """Return why ``manifest`` does not tie its run to R; empty when every blob is R's, clean.

    The Lock-in clause (amendment 2026-11-13, third entry), as the lock-in gate reads a calibration
    verdict's: every ``gcpsig`` module the writing process imported, and its driver, at R's blob,
    from a clean tree. A manifest naming no driver whose blob it records (``None``: a script
    outside the repository, or untracked in it) is refused, as the gate refuses one (review round
    4, K3: both read the driver as optional until 2026-12-08).
    """
    if not isinstance(manifest, dict):
        return [f"{what} records no import manifest"]
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        return [f"{what} records no import manifest"]
    if manifest.get("clean") is not True:
        return [f"{what} was written from a tree that was not clean"]
    driver = manifest.get("driver")
    if not isinstance(driver, str) or driver not in files:
        return [f"{what} names no driver whose blob it records (driver {driver!r})"]
    moved = sorted(path for path, blob in files.items() if blobs_at_r.get(path) != blob)
    if moved:
        return [f"{what} ran code other than R's: {moved[:5]}"]
    return []


# --------------------------------------------------------------------------- Phase 3's record


@dataclass(frozen=True)
class PeriodReadingAlone:
    """Phase 3's period reading read alone at §7.1's zones, as Outcome 13's reading reads it.

    Amendment 2026-11-28 (third entry): "The period reading decides, read alone at §7.1's zones
    against its own floor". Its p is the rule's pair p, its statistic and floor the carrying
    half's, its interval the rule's permutation shift. ``zone`` is ``None`` for an event set with
    no period reading.
    """

    events: int
    p: float | None
    statistic: float | None
    floor: float | None
    interval: tuple[float, float] | None
    carrying_half: str | None
    zone: Zone | None


@dataclass(frozen=True)
class LocusProfile:
    """The quantities §7.6's locus was read from: the carrying rule's Test B at c = 0.5, τ_s = 3.

    As the record carries them (``test_b_carrying_locus``): the level profile at c = 0.5 and at
    c = 1, the sign-breaking (odd) share and the persistence share, beside the total they divide.
    """

    c_phi: float
    tau: int
    total_mmd_squared: float
    level_share: dict[int, float]
    level_share_unscaled: dict[int, float]
    odd_share: float
    persistence_share: float


@dataclass(frozen=True)
class TestADecision:
    """Test A's decision as the record carries it (``test_a_decision``; amendment 2026-11-25).

    ``statistic`` and ``floor`` are the carrying reading's, the pair §7.1's effect conjunct
    compared; ``central_p`` is the central rule's own p, the grid's headline cell.
    """

    p: float
    carrier: str
    statistic: float
    floor: float
    central_p: float

    __test__ = False


@dataclass(frozen=True)
class GridCell:
    """One of §6.1's 24 combinations as the record carries it: its MMD² and permutation p."""

    mmd_squared: float
    p_value: float


@dataclass(frozen=True)
class PerturbationReading:
    """One of §6.4's twelve perturbations under one window rule, as the record carries it.

    The central rule's curve (``test_d.curve``) records the perturbed Test A's MMD² and p and no
    count; the period rule (``period_rule.test_d``) records its pair p and the blocks the move
    kept, and no statistic. What the record does not carry is ``None``.
    """

    statistic: float | None
    p_value: float
    n_blocks: int | None


@dataclass(frozen=True)
class TauRungReading:
    """§5.1's τ_s = 15 robustness rung as the record carries it (``tau_rung``).

    The pooled Test A at the headline cell, and Test B's level decomposition at the selected c:
    each level's MMD², its three p-values and its shares at that c and at c = 1.
    """

    tau: int
    test_a_mmd_squared: float
    test_a_p_value: float
    c_phi: float
    total_mmd_squared: float
    level_mmd_squared: dict[int, float]
    level_p_max_statistic: dict[int, float]
    level_p_unadjusted: dict[int, float]
    level_p_bonferroni: dict[int, float]
    level_share: dict[int, float]
    level_share_unscaled: dict[int, float]
    max_statistic_p_value: float
    bonferroni_p_value: float


@dataclass(frozen=True)
class StratumReading:
    """One of §8's active-egg strata as the record carries it (``active_egg_strata``)."""

    label: str
    lower: int
    upper: int | None
    event_ids: tuple[int, ...]
    #: The count the record states beside the stratum's events.
    n_events: int
    n_baselines: int
    statistic: float | None
    p_value: float | None
    not_run: str | None


@dataclass(frozen=True)
class ActiveEggStrataReading:
    """§8's active-egg strata as the record carries them, with the count of events under 4.

    ``active_eggs`` is each of the run's events with its headline window's active-egg count, the
    count the strata are cut on; ``n_events`` the run's event count the record states.
    """

    rule: str
    T_seconds: int
    depth: int
    kernel: str
    tau: int
    n_events: int
    active_eggs: dict[int, int]
    below_4: tuple[int, ...]
    n_below_4: int
    strata: tuple[StratumReading, ...]
    #: The p the record reads the strata beside; ``None`` where it is not a number, which
    #: :func:`strata_failures` refuses as not the central rule's.
    headline_p: float | None


@dataclass(frozen=True, eq=False)
class Phase3RecordReading:
    """What the outcome report reads from the real Phase-3 record, once audited."""

    #: The commit the run named to its Phase-1 hold.
    commit: str
    #: The sha256 of the Phase-1 verdict the hold released the run on.
    phase1_verdict_sha256: str
    verdict: Verdict
    test_a_zone: Zone
    test_b_zone: Zone
    test_c_zone: Zone
    window_robust: bool
    locus: LevelLocus | None
    genuineness_gate: GenuinenessGate
    #: The window rule carrying Test A's decision.
    carrier: str
    period: PeriodReadingAlone
    period_event_ids: tuple[int, ...]
    #: §7.8-C2's readout: the carrying rule's Test B at c = 0.5, its lag excesses by lag and their
    #: covariance.
    lag_rule: str
    lag_excess: dict[int, float]
    lag_covariance: npt.NDArray[np.float64]
    #: §6.8.6's gate block, as recorded: its verdict, ES_full, floor and per-axis report.
    gate: dict[str, Any]
    arms: tuple[ArmRow, ...]
    arms_not_run: dict[str, str]
    #: §8's arms the run refused, each with the window or tile the arm's removal left with no
    #: complete sub-path, as the record keeps it (2026-12-06): apart from an arm not run.
    arms_refused: dict[str, dict[str, Any]]
    #: Test A's decision: the carrying reading's p, statistic and floor, and the central p.
    decision: TestADecision
    #: §7.6's quantities, the carrying rule's Test B at c = 0.5 and τ_s = 3.
    locus_profile: LocusProfile
    #: §6.1's 24 combinations, by ``(T, depth, kernel)``.
    grid: dict[tuple[int, int, str], GridCell]
    #: §5.1's τ_s = 15 rung.
    tau_rung: TauRungReading
    #: §8's active-egg strata.
    strata: ActiveEggStrataReading
    #: §6.4's twelve perturbations under each window rule, by rule then label; the period rule's
    #: are empty for an event set with no period reading.
    test_d: dict[str, dict[str, PerturbationReading]]
    #: §7.4's signed aggregate shift S, its two one-sided p-values and the direction read, as the
    #: driver computed it on Test A's rejection; ``None`` where Test A did not reject and the run
    #: computed none (:func:`signed_shift_failures`). Read only by :func:`signed_shift_reading`.
    signed_shift: SignedShift | None


#: §6.1's 24 combinations: every locked window, depth and kernel, each once.
GRID_CELLS: Final[frozenset[tuple[int, int, str]]] = frozenset(
    (t, depth, kernel) for t in LOCKED_DURATIONS for depth in LOCKED_DEPTHS for kernel in KERNELS
)


def _recorded_number(value: object, where: str) -> float:
    """Return a number the record states, finite or not: not a ``bool`` or a string.

    Read for §7.6's block (:func:`_locus_profile`, :func:`_levels`), the τ_s = 15 rung's scalars
    (:func:`_tau_rung`), the carrying rule's lag excesses and Test A's decision
    (:func:`_parse_phase3`), §6.1's grid (:func:`_grid`), Test D's curves (:func:`_test_d_central`,
    :func:`_test_d_period`), and Phase 5's recorded zone and its reading's p (:func:`_zone_of_arm`):
    ``float()`` would read ``"0.25"`` and ``True`` as numbers. A non-finite value is returned, not
    refused: :func:`locus_profile_failures` names it in §7.6's block.

    Raises
    ------
    ValueError
        If ``value`` is not an ``int`` or a ``float``, or is a ``bool``.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} {value!r} is not a number")
    return float(value)


def _recorded_key(key: object, where: str) -> int:
    """Return a level or lag the record keys an object by: a count, spelled as JSON spells one.

    A JSON object's keys are text, so the writer's ``1`` reads back ``"1"``. ``int()`` would also
    read ``"01"``, ``" 1"`` and ``"+1"`` as 1, and two keys read as one level would leave one value
    silently dropped; only the spelling ``str(n)`` of a count is read.

    Raises
    ------
    ValueError
        If ``key`` is not the decimal spelling of a non-negative ``int``.
    """
    try:
        level = int(str(key))
    except ValueError:
        level = -1
    if not isinstance(key, str) or level < 0 or str(level) != key:
        raise ValueError(f"{where} key {key!r} is not a count")
    return level


def _recorded_matrix(value: object, where: str) -> npt.NDArray[np.float64]:
    """Return a matrix the record states as rows of numbers (:func:`_recorded_number`).

    ``np.asarray(..., dtype=np.float64)`` would read ``"0.25"`` and ``True`` as numbers, as
    ``float()`` does.

    Raises
    ------
    ValueError
        If ``value`` is not a list of equally long lists of numbers.
    """
    if not isinstance(value, list) or not all(isinstance(row, list) for row in value):
        raise ValueError(f"{where} {value!r} is not rows of numbers")
    rows = [[_recorded_number(x, where) for x in row] for row in value]
    if len({len(row) for row in rows}) > 1:
        raise ValueError(f"{where} has rows of {sorted({len(row) for row in rows})} entries")
    return np.asarray(rows, dtype=np.float64)


def _levels(block: Mapping[str, Any], key: str) -> dict[int, float]:
    """Return a per-level field of a recorded Test B block, keyed by level 1 … 5.

    Raises
    ------
    ValueError
        If the field is not an object, a value is not a number (:func:`_recorded_number`) or a key
        not a level (:func:`_recorded_key`), or its levels are not 1 … 5 (the depth §7.6 and
        §7.8-A6 read).
    """
    raw = block[key]
    if not isinstance(raw, Mapping):
        raise ValueError(f"{key} {raw!r} is not an object keyed by level")
    levels = {_recorded_key(k, key): _recorded_number(v, f"{key}[{k}]") for k, v in raw.items()}
    if sorted(levels) != list(range(1, LEVEL_LOCUS_DEPTH + 1)):
        raise ValueError(f"{key} holds levels {sorted(levels)}, not 1 … {LEVEL_LOCUS_DEPTH}")
    return levels


def _locus_profile(block: Mapping[str, Any]) -> LocusProfile:
    """Return §7.6's quantities as the record carries them.

    Raises
    ------
    ValueError
        If a number is not one (:func:`_recorded_number`), τ_s is not a count (:func:`_count`), or
        a per-level field is not (:func:`_levels`).
    """
    return LocusProfile(
        c_phi=_recorded_number(block["c_phi"], "c_phi"),
        tau=_count(block["tau"]),
        total_mmd_squared=_recorded_number(block["total_mmd_squared"], "total_mmd_squared"),
        level_share=_levels(block, "level_share"),
        level_share_unscaled=_levels(block, "level_share_unscaled"),
        odd_share=_recorded_number(block["odd_share"], "odd_share"),
        persistence_share=_recorded_number(block["persistence_share"], "persistence_share"),
    )


def _grid(cells: Sequence[Mapping[str, Any]]) -> dict[tuple[int, int, str], GridCell]:
    """Parse the record's ``test_a_grid``.

    Raises
    ------
    ValueError
        If it does not hold §6.1's 24 combinations, each once; if a cell's T or depth is not a
        count (:func:`_count`), or its MMD² or p not a number (:func:`_recorded_number`).
    """
    grid: dict[tuple[int, int, str], GridCell] = {}
    for cell in cells:
        key = (_count(cell["T_seconds"]), _count(cell["depth"]), str(cell["kernel"]))
        if key in grid:
            raise ValueError(f"Test A's grid holds {key} twice")
        grid[key] = GridCell(
            _recorded_number(cell["mmd_squared"], f"Test A's cell {key} mmd_squared"),
            _recorded_number(cell["p_value"], f"Test A's cell {key} p_value"),
        )
    if set(grid) != GRID_CELLS:
        raise ValueError(
            f"Test A's grid holds {len(grid)} combinations, not §6.1's {len(GRID_CELLS)}: missing "
            f"{sorted(GRID_CELLS - set(grid))}, extra {sorted(set(grid) - GRID_CELLS)}"
        )
    return grid


def _tau_rung(rung: Mapping[str, Any]) -> TauRungReading:
    """Parse the record's ``tau_rung``.

    Raises
    ------
    ValueError
        If the rung or its Test B is not at τ_s = 15 (§5.1's rung, which §7.8-A6 reads), either τ_s
        is not a count (:func:`_count`), or a scalar is not a number (:func:`_recorded_number`).
    """
    test_a, test_b = rung["test_a"], rung["test_b"]
    if (
        _count(rung["tau"]) != SUBPATH_TAU_ROBUSTNESS
        or _count(test_b["tau"]) != SUBPATH_TAU_ROBUSTNESS
    ):
        raise ValueError(
            f"the rung is at tau_s = {rung['tau']!r} with its Test B at {test_b['tau']!r}, not "
            f"§5.1's {SUBPATH_TAU_ROBUSTNESS}"
        )

    def scalar(block: Mapping[str, Any], key: str, where: str) -> float:
        return _recorded_number(block[key], f"the rung's {where} {key}")

    return TauRungReading(
        tau=SUBPATH_TAU_ROBUSTNESS,
        test_a_mmd_squared=scalar(test_a, "mmd_squared", "Test A"),
        test_a_p_value=scalar(test_a, "p_value", "Test A"),
        c_phi=scalar(test_b, "c_phi", "Test B"),
        total_mmd_squared=scalar(test_b, "total_mmd_squared", "Test B"),
        level_mmd_squared=_levels(test_b, "level_mmd_squared"),
        level_p_max_statistic=_levels(test_b, "level_p_values_max_statistic"),
        level_p_unadjusted=_levels(test_b, "level_p_values_unadjusted"),
        level_p_bonferroni=_levels(test_b, "level_p_values_bonferroni"),
        level_share=_levels(test_b, "level_share"),
        level_share_unscaled=_levels(test_b, "level_share_unscaled"),
        max_statistic_p_value=scalar(test_b, "max_statistic_p_value", "Test B"),
        bonferroni_p_value=scalar(test_b, "bonferroni_p_value", "Test B"),
    )


#: The label of the curve's first row, the unperturbed run, which is the headline and no arm
#: (:func:`gcpsig.supervised.phase3.reports.robustness_curve`).
TEST_D_UNPERTURBED: Final[str] = "registered"


def _test_d_central(block: Mapping[str, Any]) -> dict[str, PerturbationReading]:
    """Parse the record's ``test_d`` curve: the central rule's twelve perturbations.

    Raises
    ------
    ValueError
        If the curve does not hold the unperturbed row and each of §6.4's twelve, each once, or a
        perturbation's MMD² or p is not a number (:func:`_recorded_number`).
    """
    curve = block["curve"]
    labels = [str(row["perturbation"]) for row in curve]
    expected = [TEST_D_UNPERTURBED, *PERTURBATION_LABELS]
    if sorted(labels) != sorted(expected):
        raise ValueError(
            f"Test D's curve holds {sorted(labels)}, not the unperturbed run and §6.4's twelve "
            "perturbations, each once"
        )
    return {
        str(row["perturbation"]): PerturbationReading(
            _recorded_number(row["mmd_squared"], f"Test D's {row['perturbation']} mmd_squared"),
            _recorded_number(row["p_value"], f"Test D's {row['perturbation']} p_value"),
            None,
        )
        for row in curve
        if row["perturbation"] != TEST_D_UNPERTURBED
    }


def _test_d_period(rule: Mapping[str, Any]) -> dict[str, PerturbationReading]:
    """Parse the record's ``period_rule.test_d``: the period rule's twelve perturbations.

    Raises
    ------
    ValueError
        If it does not hold §6.4's twelve where the rule has events, or holds any where it has none;
        if a move's pair p is not a number (:func:`_recorded_number`) or its blocks not a count
        (:func:`_count`).
    """
    moves = rule["test_d"]
    expected = set(PERTURBATION_LABELS) if rule["events"] else set()
    if set(moves) != expected:
        raise ValueError(
            f"the period rule's Test D holds {sorted(moves)} with {rule['events']!r} events, not "
            "§6.4's twelve perturbations where the rule has events and none where it has none"
        )
    return {
        str(label): PerturbationReading(
            None,
            _recorded_number(move["p_pair"], f"the period rule's Test D {label} p_pair"),
            _count(move["n_blocks"]),
        )
        for label, move in moves.items()
    }


def _period_alone(rule: Mapping[str, Any], config: Phase3Config) -> PeriodReadingAlone:
    """Parse the record's ``period_rule`` block and zone the reading alone."""
    events = rule["events"]
    if type(events) is not int or events < 0:
        raise ValueError(f"the period rule's event count {events!r} is not a count")
    if events == 0:
        return PeriodReadingAlone(0, None, None, None, None, None, None)
    half = rule["carrying_half"]
    if half not in ("keep", "flip"):
        raise ValueError(f"the period rule's carrying half {half!r} is neither keep nor flip")
    p, statistic = _number(rule["p_pair"]), _number(rule[f"statistic_{half}"])
    interval = _interval(rule["interval"])
    if p is None or statistic is None or interval is None:
        raise ValueError("the period rule's p, statistic or interval is not a number")
    floor = config.period_floor(half)
    zone = zone_of(
        p,
        effect_exceeds_threshold=bool(statistic > floor),
        effect_ci_excludes_null=interval_above_zero(interval),
    )
    return PeriodReadingAlone(events, p, statistic, floor, interval, half, zone)


def _count(value: object) -> int:
    """Return a count the record states: a non-negative ``int``, not a ``bool``.

    Raises
    ------
    ValueError
        If ``value`` is not one.
    """
    if type(value) is not int or value < 0:
        raise ValueError(f"{value!r} is not a count")
    return value


def _optional_number(value: object) -> float | None:
    """Return a finite number, or ``None`` where the record states none.

    Raises
    ------
    ValueError
        If ``value`` is neither.
    """
    if value is None:
        return None
    number = _number(value)
    if number is None:
        raise ValueError(f"{value!r} is not a finite number")
    return number


def _stratum(block: Mapping[str, Any]) -> StratumReading:
    upper = block["upper"]
    not_run = block["not_run"]
    return StratumReading(
        label=str(block["label"]),
        lower=_count(block["lower"]),
        upper=None if upper is None else _count(upper),
        event_ids=tuple(_count(e) for e in block["event_ids"]),
        n_events=_count(block["n_events"]),
        n_baselines=_count(block["n_baselines"]),
        statistic=_optional_number(block["statistic"]),
        p_value=_optional_number(block["p_value"]),
        not_run=None if not_run is None else str(not_run),
    )


def _strata(block: Mapping[str, Any]) -> ActiveEggStrataReading:
    """Parse the record's ``active_egg_strata``.

    Raises
    ------
    ValueError
        If a count is not a count, or an event is counted twice.
    """
    pairs = [(_count(e["event"]), _count(e["active_eggs"])) for e in block["events"]]
    counts = dict(pairs)
    if len(counts) != len(pairs):
        raise ValueError("the strata's events count an event twice")
    below = block["below_4"]
    return ActiveEggStrataReading(
        rule=str(block["rule"]),
        T_seconds=_count(block["T_seconds"]),
        depth=_count(block["depth"]),
        kernel=str(block["kernel"]),
        tau=_count(block["tau"]),
        n_events=_count(block["n_events"]),
        active_eggs=counts,
        below_4=tuple(_count(e) for e in below["event_ids"]),
        n_below_4=_count(below["n_events"]),
        strata=tuple(_stratum(s) for s in block["strata"]),
        headline_p=_number(block["headline_p"]),
    )


#: The fields a Phase-3 record keeps of an arm's refusal
#: (:meth:`gcpsig.supervised.phase3.features.ArmLeftNoSubpathError.record`).
_ARM_REFUSAL_FIELDS: Final[tuple[str, ...]] = ("reason", "unit", "start", "tau", "what")


def _arm_refusal(block: object) -> dict[str, Any]:
    """Parse one arm's refusal as a Phase-3 record keeps it: its unit, start, scale and words."""
    if not isinstance(block, dict) or set(block) != set(_ARM_REFUSAL_FIELDS):
        raise ValueError(f"an arm's refusal is not {_ARM_REFUSAL_FIELDS}: {block!r:.80}")
    if block["unit"] not in ("window", "tile"):
        raise ValueError(f"an arm's refusal names no window or tile: {block['unit']!r}")
    if not all(isinstance(block[k], str) and block[k] for k in ("reason", "start", "what")):
        raise ValueError(f"an arm's refusal is not stated: {block!r:.80}")
    return {**block, "tau": _count(block["tau"])}


def _parse_phase3(doc: Mapping[str, Any], config: Phase3Config) -> Phase3RecordReading:
    """Parse the record's fields the report reads; any field missing or malformed raises.

    Its numbers are numbers: the lag excesses and Test A's decision by :func:`_recorded_number`,
    the lags they are keyed by by :func:`_recorded_key`, their covariance by
    :func:`_recorded_matrix`, and the period rule's events by :func:`_count`, none reading text or
    a ``bool`` as one.
    """
    zones = doc["zones"]
    test_a, test_b, test_c = Zone(zones["A"]), Zone(zones["B"]), Zone(zones["C"])
    locus_raw = doc["locus"]
    window_robust = doc["window_robust"]
    if type(window_robust) is not bool:
        raise ValueError(f"window_robust {window_robust!r} is not a bool")
    carrying = doc["test_b_carrying_locus"]
    lag_excess = {
        _recorded_key(k, "lag_excess"): _recorded_number(v, f"lag_excess[{k}]")
        for k, v in carrying["lag_excess"].items()
    }
    covariance = _recorded_matrix(carrying["lag_excess_covariance"], "lag_excess_covariance")
    rule = doc["period_rule"]
    event_ids = tuple(_count(e) for e in rule["event_ids"])
    if len(event_ids) != rule["events"]:
        raise ValueError(
            f"the period rule names {len(event_ids)} events and counts {rule['events']}"
        )
    gate = dict(doc["gate"])
    arms = doc["arms"]
    rows = tuple(ArmRow(**row) for row in arms["rows"])
    if arms["count"] != len(rows):
        raise ValueError(f"§8's table states {arms['count']} results and holds {len(rows)}")
    decision = doc["test_a_decision"]
    # Audited by _released_on, which owns the refusal of a record naming none.
    seen = doc.get("phase1_verdict") or {}
    return Phase3RecordReading(
        commit=str(seen.get("git_commit")),
        phase1_verdict_sha256=str(seen.get("sha256")),
        verdict=Verdict(doc["verdict"]),
        test_a_zone=test_a,
        test_b_zone=test_b,
        test_c_zone=test_c,
        window_robust=window_robust,
        locus=None if locus_raw is None else LevelLocus(locus_raw),
        genuineness_gate=GenuinenessGate(GateVerdict(gate["verdict"]).value),
        carrier=str(decision["carrier"]),
        period=_period_alone(rule, config),
        period_event_ids=event_ids,
        lag_rule=str(carrying["rule"]),
        lag_excess=lag_excess,
        lag_covariance=covariance,
        gate=gate,
        arms=rows,
        arms_not_run={str(k): str(v) for k, v in arms["not_run"].items()},
        arms_refused={str(k): _arm_refusal(v) for k, v in arms["refused"].items()},
        decision=TestADecision(
            p=_recorded_number(decision["p"], "Test A's decision p"),
            carrier=str(decision["carrier"]),
            statistic=_recorded_number(decision["statistic"], "Test A's decision statistic"),
            floor=_recorded_number(decision["floor"], "Test A's decision floor"),
            central_p=_recorded_number(decision["central_p"], "Test A's decision central_p"),
        ),
        locus_profile=_locus_profile(carrying),
        grid=_grid(doc["test_a_grid"]),
        tau_rung=_tau_rung(doc["tau_rung"]),
        strata=_strata(doc["active_egg_strata"]),
        test_d={"central": _test_d_central(doc["test_d"]), "period": _test_d_period(rule)},
        signed_shift=_signed_shift(doc["signed_shift"]),
    )


#: The fields of §7.4's signed shift as the Phase-3 driver records it, ``asdict`` of
#: :class:`~gcpsig.supervised.phase3.reports.SignedShift`.
SIGNED_SHIFT_FIELDS: Final[frozenset[str]] = frozenset(f.name for f in fields(SignedShift))
#: The three directions §7.4 reads S as.
SIGNED_SHIFT_DIRECTIONS: Final[dict[str, Direction]] = {d: d for d in get_args(Direction)}
#: The window rules S is read on: the one carrying Test A (amendment 2026-12-08, eighth entry).
SIGNED_SHIFT_RULES: Final[dict[str, Rule]] = {r: r for r in get_args(Rule)}


def _signed_shift(value: object) -> SignedShift | None:
    """Parse the record's ``signed_shift``: ``None`` where the run computed none, else its block.

    Its numbers by :func:`_recorded_number`, its counts by :func:`_count`, its direction one of
    §7.4's three; the block holds exactly :data:`SIGNED_SHIFT_FIELDS`. Whether S belongs beside the
    record's Test A, and whether its direction is the rule's on its numbers, is
    :func:`signed_shift_failures`' to say.

    Raises
    ------
    ValueError
        If ``value`` is neither ``None`` nor the driver's block.
    """
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != SIGNED_SHIFT_FIELDS:
        raise ValueError(f"the signed shift {value!r} is not the driver's block")
    direction = value["direction"]
    if not isinstance(direction, str) or direction not in SIGNED_SHIFT_DIRECTIONS:
        raise ValueError(f"the signed shift's direction {direction!r} is not one of §7.4's three")
    rule = value["rule"]
    if not isinstance(rule, str) or rule not in SIGNED_SHIFT_RULES:
        raise ValueError(f"the signed shift's rule {rule!r} is neither window rule")
    return SignedShift(
        statistic=_recorded_number(value["statistic"], "the signed shift's statistic"),
        p_excess=_recorded_number(value["p_excess"], "the signed shift's p_excess"),
        p_deficit=_recorded_number(value["p_deficit"], "the signed shift's p_deficit"),
        direction=SIGNED_SHIFT_DIRECTIONS[direction],
        n_events=_count(value["n_events"]),
        n_baselines=_count(value["n_baselines"]),
        B=_count(value["B"]),
        rule=SIGNED_SHIFT_RULES[rule],
    )


def signed_shift_failures(reading: Phase3RecordReading, *, config: Phase3Config) -> list[str]:
    """Return why the record's §7.4 signed shift is not one the driver writes; empty when it is.

    The driver computes S exactly when Test A rejects (``phase3.driver.run_phase3``, on
    :data:`~gcpsig.supervised.phase3.run.TEST_A_REJECTING_ZONES`), on the windows of the rule
    carrying Test A (amendment 2026-12-08, eighth entry; :func:`~gcpsig.supervised.phase3.reports.
    carrying_signed_shift`), so its ``rule`` is the record's carrier, from ``config.B``
    permutations, and reads its direction by
    :func:`~gcpsig.supervised.phase3.reports.shift_direction`. The report states S's numbers and
    its direction side by side (:func:`signed_shift_reading`), so it re-applies the rule through
    its one copy and refuses a record whose direction its own numbers do not give; a statistic or
    p that is not finite, or a p outside [0, 1], gives one failure in place of that comparison.
    """
    shift, zone = reading.signed_shift, reading.test_a_zone
    rejects = zone in TEST_A_REJECTING_ZONES
    if shift is None:
        if rejects:
            return [
                f"Test A rejects in {zone.value} and the record carries no signed shift: §7.4 "
                "reports S whenever the set-level Test A rejects"
            ]
        return []
    if not rejects:
        return [
            f"the record carries a signed shift beside Test A in {zone.value}: the driver computes "
            "S only on Test A's rejection"
        ]
    failures = []
    if shift.B != config.B:
        failures.append(
            f"the signed shift is read from {shift.B} permutations, not the registered B = "
            f"{config.B}"
        )
    if shift.rule != reading.carrier:
        # Amendment 2026-12-08, eighth entry: S is read on the windows of the reading that carries
        # Test A.
        failures.append(
            f"the signed shift is read on the {shift.rule} rule's windows, where the {reading.carrier} "
            "rule carries Test A: §7.4 reads S on the carrying reading's windows"
        )
    numbers = {
        "statistic": shift.statistic,
        "p_excess": shift.p_excess,
        "p_deficit": shift.p_deficit,
    }
    unreadable = [name for name, value in numbers.items() if not math.isfinite(value)]
    if unreadable:
        return [*failures, f"the signed shift's {', '.join(unreadable)} not finite"]
    outside = [n for n in ("p_excess", "p_deficit") if not 0.0 <= numbers[n] <= 1.0]
    if outside:
        return [*failures, f"the signed shift's {', '.join(outside)} outside [0, 1]"]
    read = shift_direction(shift.statistic, shift.p_excess, shift.p_deficit)
    if read != shift.direction:
        failures.append(
            f"the record's signed shift reads {shift.direction}, where §7.4's rule on its own "
            f"numbers gives {read}"
        )
    return failures


def _span_failures(record: Mapping[str, Any], what: str) -> list[str]:
    span = record.get("span")
    first, last = MAIN_SET
    expected = {"first_day": first.isoformat(), "last_day": last.isoformat()}
    if span != expected:
        return [f"{what} read the span {span!r}, not the main set {expected}"]
    return []


def _registry_failures(record: Mapping[str, Any], what: str) -> list[str]:
    registry = record.get("registry")
    registry_sha = registry.get("sha256") if isinstance(registry, dict) else None
    if registry_sha != REGISTRY_SNAPSHOT_SHA256:
        return [
            f"{what} read the registry {registry_sha!r}, not the pinned snapshot "
            f"{REGISTRY_SNAPSHOT_SHA256}"
        ]
    return []


def _stratum_runs(stratum: StratumReading) -> bool:
    """Whether the unbiased MMD² (§6.1) is defined on the stratum: two events and two baselines."""
    return len(stratum.event_ids) >= 2 and stratum.n_baselines >= 2


def strata_failures(reading: Phase3RecordReading) -> list[str]:
    """Return every way the record's active-egg strata are not §8's; empty is a pass.

    Each check reads one thing, so a record wrong in one way gives one failure:

    - the strata read the **central window's headline cell** (T = 900 s, L = 5, the linear kernel,
      τ_s = 3), the rule §8's matched baselines belong to;
    - the **cuts** are exactly [4, 15), [15, 40) and 40 or more, in that order;
    - each stratum holds **exactly the events its bounds give** by their own recorded counts, and
      the events under 4 are exactly those under 4 (read only where the cuts are §8's);
    - each **count is its list's length**, a stratum's and the events under 4;
    - the strata's events and the events under 4 **sum to the run's event count**, which is the
      number of events the record counts;
    - a stratum **is run exactly when** it holds two events and two baselines, with a p in [0, 1]
      and no reason; one not run has no p or statistic, and the reason for an empty stratum or one
      too small;
    - **§8's table** holds a row for each stratum that runs, with the statistic, p and counts the
      block records for it, and no other stratum row;
    - the strata, and each of their rows in §8's table, are read beside the **central rule's p**,
      Test A's decision's ``central_p``.
    """
    strata = reading.strata
    failures = []
    cell = (strata.rule, strata.T_seconds, strata.depth, strata.kernel, strata.tau)
    headline_cell = (
        STRATA_RULE,
        HEADLINE_T,
        HEADLINE_DEPTH,
        HEADLINE_KERNEL,
        SUBPATH_TAU_HEADLINE,
    )
    if cell != headline_cell:
        failures.append(
            f"the strata read (rule, T, L, kernel, tau_s) = {cell}, not the central window's "
            f"headline cell {headline_cell}"
        )
    bounds = [(s.lower, s.upper, s.label) for s in strata.strata]
    expected = [(lo, hi, stratum_label(lo, hi)) for lo, hi in ACTIVE_EGG_STRATA]
    if bounds != expected:
        failures.append(f"the strata are cut {bounds}, not §8's {expected}")
    else:
        counts = strata.active_eggs
        misplaced = [
            s.label
            for s, (lo, hi) in zip(strata.strata, ACTIVE_EGG_STRATA, strict=True)
            if sorted(s.event_ids)
            != sorted(e for e, n in counts.items() if n >= lo and (hi is None or n < hi))
        ]
        floor = ACTIVE_EGG_STRATA[0][0]
        if sorted(strata.below_4) != sorted(e for e, n in counts.items() if n < floor):
            misplaced.append(f"under {floor}")
        if misplaced:
            failures.append(
                f"the strata {misplaced} do not hold the events their bounds give by the events' "
                "own active-egg counts"
            )
    if strata.n_below_4 != len(strata.below_4) or any(
        s.n_events != len(s.event_ids) for s in strata.strata
    ):
        failures.append("a stratum's count, or the count under 4, is not its events' number")
    # Where the cuts are §8's, membership makes the lists a partition of the events listed, so
    # their sum is the list's length; what is read here is the count the record states.
    total = sum(len(s.event_ids) for s in strata.strata) + len(strata.below_4)
    if total != strata.n_events:
        failures.append(
            f"the strata and the events under 4 hold {total} events, the record counts "
            f"{strata.n_events}"
        )
    wrong_state = []
    for s in strata.strata:
        if _stratum_runs(s):
            correct = (
                s.statistic is not None
                and s.p_value is not None
                and 0.0 <= s.p_value <= 1.0
                and s.not_run is None
            )
        else:
            why = STRATUM_EMPTY if not s.event_ids else STRATUM_TOO_FEW
            correct = s.statistic is None and s.p_value is None and s.not_run == why
        if not correct:
            wrong_state.append(s.label)
    if wrong_state:
        failures.append(
            f"the strata {wrong_state} are not run exactly when they hold two events and two "
            "baselines, with a p, or not run with the reason"
        )
    run = {
        s.label: (s.statistic, s.p_value, len(s.event_ids), s.n_baselines)
        for s in strata.strata
        if _stratum_runs(s)
    }
    labels = {stratum_label(lo, hi) for lo, hi in ACTIVE_EGG_STRATA}
    table_rows = [row for row in reading.arms if row.arm in labels]
    in_table = {
        row.arm: (row.statistic, row.p_value, row.n_events, row.n_baselines)
        for row in table_rows
        if row.test == "A" and row.carrier == STRATA_RULE
    }
    if in_table != run or len(table_rows) != len(run):
        failures.append(
            "§8's table and the strata disagree: the table's stratum rows are not the strata run"
        )
    central_p = reading.decision.central_p
    beside = [strata.headline_p, *(row.headline_p for row in table_rows)]
    if any(p != central_p for p in beside):
        failures.append(
            f"the strata and their rows are read beside p = {beside}, not the central rule's "
            f"{central_p}"
        )
    return failures


#: The tests §8's out-of-bound and error-list arms re-run in Phase 3 (amendment 2026-11-12,
#: decision 3: "Tests A, B and C"), the only ones the record's table holds for them.
RECORD_ARM_TESTS: Final[frozenset[str]] = frozenset({"A", "B", "C"})


def arms_record_failures(reading: Phase3RecordReading) -> list[str]:
    """Return every way the record cannot give §8's table what :func:`arms_table` reads from it.

    Each check reads one thing, so a record wrong in one way gives one failure:

    - the record's table holds **only** the out-of-bound and error-list arms' Tests A, B and C
      and the active-egg strata (whose rows :func:`strata_failures` audits). :func:`arms_table`
      adds §6.1's combinations and Test D's perturbations itself, so a row of either in the
      record's table would be counted twice;
    - §6.1's **headline cell** is Test A's decision's ``central_p``: the record carries the central
      rule's p twice, and the table reads every central-rule row beside one p;
    - the record's **window robustness** is §6.4's criterion on the carrying rule's p under the
      four smallest perturbations (amendment 2026-11-25: "The criterion reads the carrying rule's
      own p"), so the four rows the table marks as deciding are the ones that decided;
    - each of §8's two arms is **run, not run or refused, once**: an arm with rows was neither
      left out for want of an archive nor refused at a window (2026-12-06);
    - an arm that ran holds **each of Tests A, B and C once** (:data:`RECORD_ARM_TESTS`): the
      record is written once, so an arm written without its Test C row, its blocks absent when
      the record step ran, would state §8's table one result short with nothing saying so
      (round 1, K1).
    """
    failures = []
    ran = {row.arm for row in reading.arms if row.arm in RECORD_ARMS}
    kinds = (ran, set(reading.arms_not_run), set(reading.arms_refused))
    unknown = sorted((set(reading.arms_not_run) | set(reading.arms_refused)) - set(RECORD_ARMS))
    once = {arm: sum(arm in kind for kind in kinds) for arm in RECORD_ARMS}
    if unknown or any(n != 1 for n in once.values()):
        failures.append(
            f"§8's arms are not each run, not run or refused once: ran {sorted(ran)}, not run "
            f"{sorted(reading.arms_not_run)}, refused {sorted(reading.arms_refused)}"
        )
    held = {
        arm: sorted(
            row.test for row in reading.arms if row.arm == arm and row.test in RECORD_ARM_TESTS
        )
        for arm in sorted(ran)
    }
    short = {arm: tests for arm, tests in held.items() if tests != sorted(RECORD_ARM_TESTS)}
    if short:
        failures.append(
            f"§8's arms that ran hold Tests {short}, not each of A, B and C once: an arm re-runs "
            "Tests A, B and C (amendment 2026-11-12, decision 3), and the record is its only copy"
        )
    strata_labels = {stratum_label(lo, hi) for lo, hi in ACTIVE_EGG_STRATA}
    foreign = sorted(
        {
            (row.arm, row.test)
            for row in reading.arms
            if row.arm not in strata_labels
            and not (row.arm in RECORD_ARMS and row.test in RECORD_ARM_TESTS)
        }
    )
    if foreign:
        failures.append(
            f"the record's §8 table holds rows {foreign}, beside the out-of-bound and error-list "
            "arms' Tests A, B and C and the strata; the report adds §6.1's combinations and Test "
            "D's perturbations itself, so they would be counted twice"
        )
    headline = reading.grid[(HEADLINE_T, HEADLINE_DEPTH, HEADLINE_KERNEL)].p_value
    if headline != reading.decision.central_p:
        failures.append(
            f"§6.1's headline cell has p = {headline}, Test A's decision a central p of "
            f"{reading.decision.central_p}: the central rule's p is one number"
        )
    carrying = reading.test_d.get(reading.carrier, {})
    try:
        robust: bool | None = section_6_4_criterion(
            {label: point.p_value for label, point in carrying.items()}
        )
    except (KeyError, ValueError):
        robust = None
    if robust is not reading.window_robust:
        failures.append(
            f"the record reads window_robust = {reading.window_robust}, where §6.4's criterion on "
            f"the {reading.carrier} rule's four smallest perturbations reads {robust}"
        )
    return failures


def locus_profile_failures(locus: LevelLocus, profile: LocusProfile) -> list[str]:
    """Return why ``locus`` is not §7.6's rule on ``profile``; empty when it is.

    The record's locus is the Phase-3 run's reading of the carrying rule's Test B at c = 0.5 and
    τ_s = 3 (``phase3.run.phase3_verdict`` → ``outcome.locus_for`` → ``classify_level_locus``,
    under either window rule: ``phase3.run.locus_input`` only chooses which Test B), and its
    profile is that Test B as the driver records it (``test_b_carrying_locus``). The report prints
    the two side by side (:func:`locus_reading`), so it re-applies the rule to the profile, through
    the rule's one copy (:class:`~gcpsig.supervised.level_locus.LocusQuantities`), and refuses a
    record whose locus its own numbers do not give. JSON carries every finite float exactly, so a
    record the driver wrote re-reads to its own locus bit for bit.

    A profile the rule cannot read gives one failure in place of the comparison: the total, a level
    share at c = 0.5, the odd share or the persistence share not finite. A missing level is the
    parse's to refuse (:func:`_levels`). A total at or below zero is readable: §7.6 reads it
    neither, so a record claiming another locus beside it is refused by the comparison.
    """
    quantities = {
        "total_mmd_squared": profile.total_mmd_squared,
        **{f"level_share[{n}]": share for n, share in sorted(profile.level_share.items())},
        "odd_share": profile.odd_share,
        "persistence_share": profile.persistence_share,
    }
    unreadable = [name for name, value in quantities.items() if not math.isfinite(value)]
    if unreadable:
        return [
            f"the record's locus is {locus.value}, beside a profile §7.6's rule cannot read: "
            f"{', '.join(unreadable)} not finite"
        ]
    read = LocusQuantities(
        total_mmd_squared=profile.total_mmd_squared,
        level_share=profile.level_share,
        odd_share=profile.odd_share,
        persistence_share=profile.persistence_share,
    ).locus()
    if read is not locus:
        return [
            f"the record's locus is {locus.value}, where §7.6's rule on the record's own profile "
            f"(the carrying rule's Test B at c = 0.5) reads {read.value}"
        ]
    return []


def phase3_record_failures(doc: Mapping[str, Any], *, config: Phase3Config) -> list[str]:
    """Return every reason the report cannot read ``doc`` as the real Phase-3 run; empty is a pass.

    Each check reads one thing the record holds:

    - it is a **real run**, released by a Phase-1 verdict it names by commit and sha256, and
      names the cleaning of each archive it read by its record's sha256, the error-list
      arm's exactly where that arm was given one (:func:`cleaning_named_failures`,
      :func:`error_list_read_failures`, 2026-12-06);
    - its **provenance** is a clean import manifest and no exploratory reason;
    - its **configuration** is ``config``, K's registered values read through
      :meth:`~gcpsig.supervised.phase3.run.Phase3Config.from_registered`, compared exactly;
    - its **span** is the main set, and its **registry** the pinned snapshot
      (:data:`~gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`);
    - its **verdict** is §7.2's of its own three zones and Test D's robustness, and it holds a
      §7.6 locus exactly when Test A rejects;
    - one **window rule** carries Test A's decision, Test B's locus, the lag readout and the gate;
    - the Test B **§7.6 reads** is at c = 0.5 and τ_s = 3, where its cuts are defined (§7.6;
      amendment 2026-10-01, second entry), so the quantities the report states beside the locus
      are the ones it was read from;
    - where it holds a **locus**, §7.6's rule on those quantities gives it
      (:func:`locus_profile_failures`): a locus its own numbers do not give, or numbers the rule
      cannot read, would be reported beside each other unchallenged;
    - it holds §7.4's **signed shift** exactly when Test A rejects, read from K's B, with the
      direction §7.4's rule gives on its own numbers (:func:`signed_shift_failures`), for the same
      reason;
    - §8's **active-egg strata** are cut as §8 cuts them, on the events' own counts, and agree
      with §8's table (:func:`strata_failures`);
    - what §8's table reads from it is the record's once: its own rows, §6.1's headline cell and
      Test D's deciding perturbations (:func:`arms_record_failures`).

    A record whose fields the report reads cannot be parsed gives one failure saying so: among
    them, a grid that is not §6.1's 24 combinations each once, a rung not at τ_s = 15, and a Test
    D that does not hold §6.4's twelve perturbations under each rule that has a reading.
    """
    failures = _real_run_failures(doc, "the Phase-3 record")
    arms_block = doc.get("arms")
    failures.extend(
        error_list_read_failures(
            doc.get("phase1_cleaning"),
            arms_block.get("not_run") if isinstance(arms_block, dict) else None,
            "the Phase-3 record",
        )
    )
    provenance = doc.get("provenance")
    if not isinstance(provenance, dict):
        failures.append("the Phase-3 record carries no provenance")
    elif provenance.get("exploratory_reason") is not None:
        failures.append(f"the Phase-3 run is exploratory: {provenance.get('exploratory_reason')!r}")
    if not _json_equal(doc.get("config"), asdict(config)):
        failures.append("the Phase-3 record's configuration is not K's registered values")
    failures.extend(_span_failures(doc, "the Phase-3 record"))
    failures.extend(_registry_failures(doc, "the Phase-3 run"))
    try:
        reading = _parse_phase3(doc, config)
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        return [*failures, f"the Phase-3 record cannot be read: {unreadable!r}"]
    expected = combined_verdict(
        reading.test_a_zone,
        reading.test_b_zone,
        reading.test_c_zone,
        window_robust=reading.window_robust,
    )
    if reading.verdict is not expected:
        failures.append(
            f"the record reads {reading.verdict.value}, where §7.2 gives {expected.value} for its "
            "own zones"
        )
    rejects = reading.test_a_zone in TEST_A_REJECTING_ZONES
    if (reading.locus is not None) is not rejects:
        failures.append(
            f"the record's locus is {reading.locus!r} beside Test A in {reading.test_a_zone.value}: "
            "§7.6 is read exactly when Test A rejects"
        )
    rules = {
        "Test A's decision": reading.carrier,
        "Test B's locus": str(doc.get("test_b_locus_rule")),
        "the lag readout": reading.lag_rule,
        "the gate": str(reading.gate.get("rule")),
    }
    if len(set(rules.values())) != 1:
        failures.append(f"the carrying rule is not one rule: {rules}")
    profile = reading.locus_profile
    if (profile.c_phi, profile.tau) != (LEVEL_LOCUS_C, LEVEL_LOCUS_TAU):
        failures.append(
            f"the carrying rule's Test B §7.6 reads is at c = {profile.c_phi}, tau_s = "
            f"{profile.tau}: §7.6 is read at c = {LEVEL_LOCUS_C} and tau_s = {LEVEL_LOCUS_TAU}, "
            "so its quantities would not be the ones the locus was read from"
        )
    if reading.locus is not None:
        failures.extend(locus_profile_failures(reading.locus, profile))
    failures.extend(signed_shift_failures(reading, config=config))
    failures.extend(strata_failures(reading))
    failures.extend(arms_record_failures(reading))
    return failures


def read_phase3_record(doc: Mapping[str, Any], *, config: Phase3Config) -> Phase3RecordReading:
    """Read the real Phase-3 record, refusing it unless :func:`phase3_record_failures` is empty.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"phase3"``, listing every failure.
    """
    failures = phase3_record_failures(doc, config=config)
    if failures:
        raise OutcomeInputError("phase3", failures)
    return _parse_phase3(doc, config)


# --------------------------------------------------------------------------- Phase 5's record


@dataclass(frozen=True)
class Phase5ArmReading:
    """One reading of Phase 5's joint test as §8's table reads it: an arm, or the primary.

    Its p, statistic, carrier and counts are the carrying reading's: the two readings combined, or
    the one that ran read alone (amendment 2026-12-07, second entry). Each is ``None`` where neither
    reading ran, so Phase 5 is not run on that arm.
    """

    p: float | None
    statistic: float | None
    carrier: str | None
    n_events: int | None
    n_baselines: int | None


@dataclass(frozen=True)
class ReadingsNotRun:
    """Why each of an arm's two readings is recorded not run; ``None`` where it ran (§6.7).

    Amendment 2026-12-07 (second entry): "A reading left by these rules with fewer than two event
    windows or fewer than two baseline windows, or a period reading left with no block, is recorded
    as not run, with its reason, and decides nothing, as D² is."
    """

    central: str | None
    period: str | None

    @property
    def neither(self) -> bool:
        """Whether neither reading ran: Phase 5 is not run on this arm."""
        return self.central is not None and self.period is not None


@dataclass(frozen=True)
class Phase5RecordReading:
    """What the outcome report reads from the real Phase-5 record, once audited."""

    commit: str
    phase1_verdict_sha256: str
    #: §7.4's reading of the carrying reading: its zone, p, MMD², floor and resolution.
    zone: Phase5Reading
    primary: Phase5ArmReading
    arms: dict[str, Phase5ArmReading]
    arms_not_run: dict[str, str]
    period_event_ids: tuple[int, ...]
    #: The primary arm's D² test and 1/IPR means, which §12.1's two entries read; ``None`` when
    #: the record carries neither in any central block.
    ledger_values: Phase5LedgerValues | None
    #: §8's arms' own D² and 1/IPR, reported beside them and outside the ledger, as the arms are.
    arms_exploratory: dict[str, Phase5LedgerValues]
    #: Each central block's per-window counts of D² pairs left out, by arm (``"primary"`` or the
    #: arm's name); empty when the record carries no D² block.
    d2_pairs_left_out: dict[str, D2PairsLeftOut]
    #: Each arm's eggs left out of its windows' matrices, by arm (``"primary"`` or the arm's name):
    #: §6.7 reports the number left out (amendment 2026-12-06, sixth entry).
    eggs_left_out: dict[str, EggsLeftOut] = field(default_factory=dict)
    #: §8's arms the run refused, each with the window or tile it left with fewer than two eggs
    #: (:meth:`gcpsig.network.phase5_run.Phase5ArmRefusedError.record`; the same entry).
    arms_refused: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: Each arm's windows and tiles left with fewer than two Phase-5 eggs, by arm: the primary
    #: reading leaves them out of its contrast (§6.7, amendment 2026-12-06, eighth entry).
    windows_left_out: dict[str, WindowsLeftOut] = field(default_factory=dict)
    #: Each arm's central reading's three per-summary tests beside its joint test, by arm
    #: (``"primary"`` or the arm's name): §6.7 reports each summary's p individually. Stated,
    #: deciding nothing (:data:`SUMMARY_TESTS_DECIDE`). An arm whose central reading is not run has
    #: none.
    summary_tests: dict[str, Phase5SummaryTests] = field(default_factory=dict)
    #: Each arm's readings recorded not run, with their reasons, by arm (amendment 2026-12-07,
    #: second entry).
    readings_not_run: dict[str, ReadingsNotRun] = field(default_factory=dict)

    @property
    def not_run(self) -> bool:
        """Whether neither of the primary's readings ran: Phase 5 is reported not run (§6.7)."""
        primary = self.readings_not_run.get("primary")
        return primary is not None and primary.neither


@dataclass(frozen=True)
class D2PairsLeftOut:
    """Each window's count of pairs with no D² value, in the record's window order.

    §6.7: a pair with no common measured second, or a zero sum of squares on them for either egg,
    "has no value; it is left out of the off-diagonal mean, and the number left out is reported"
    (amendment 2026-12-04, third entry), per window
    (:attr:`gcpsig.network.phase5.SecondMomentTest.event_pairs_left_out`).
    """

    event: tuple[int, ...]
    baseline: tuple[int, ...]
    #: The event windows, and the baseline windows, with no valued pair, so no D², left out of
    #: its contrast (amendment 2026-12-06, sixth entry).
    event_windows: int = 0
    baseline_windows: int = 0


@dataclass(frozen=True)
class EggsLeftOut:
    """One arm's eggs left out of its windows' matrices, their series of zero variance (§6.7).

    §6.7 (amendment 2026-12-06, sixth entry; 2026-12-08, nineteenth entry): such an egg "is left
    out of M_b and of D² for that window, in every reading, and the number left out is reported,
    counted over the windows and tiles the reading keeps in its contrast". Per central window in
    the record's window order, and for the period reading the tiles that left any out and the eggs
    left out in all.
    """

    event: tuple[int, ...]
    baseline: tuple[int, ...]
    period_tiles: int
    period_eggs: int
    #: Why the central reading is not run, where it is: no matrix was read, so no window's eggs
    #: are counted and ``event`` and ``baseline`` are empty (amendment 2026-12-07, second entry).
    central_not_run: str | None = None


@dataclass(frozen=True)
class WindowsLeftOut:
    """One arm's windows and tiles left with fewer than two Phase-5 eggs, so with no M_b (§6.7).

    §6.7 (amendment 2026-12-06, eighth entry; 2026-12-08, eighteenth entry): "In the primary
    reading, such a window or tile is left out of Phase 5's event-versus-baseline contrast, as §4.5
    leaves out an event with no baseline, and the number left out is reported. An event window left
    out takes its event out of Phase 5; a baseline window left out takes that baseline out. In an
    arm, one the arm's removal left so refuses the arm's Phase-5 run, and one short in the primary
    reading and still short in the arm is left out as there (§8; amendment 2026-12-08, eighteenth
    entry)." Until that entry the last sentence read "In an arm it refuses the arm's Phase-5 run
    (§8)"; the owner's decision of 2026-12-08 (item 27 (a)) read it as §8 words it, "the removal
    leaves". So an arm run leaves out only windows and tiles the primary left out
    (:func:`windows_left_out_failures`). The events are by registry id, as the record's
    ``unmatched`` names §4.5's.
    """

    #: The events whose own window was left out.
    events: tuple[int, ...]
    #: The baseline windows left out.
    baseline_windows: int
    #: The events §4.5's rule took out once every baseline of theirs was left out.
    events_without_baseline: tuple[int, ...]
    #: The period reading's tiles left out, the block positions they took out, and the events
    #: whose block kept no position.
    period_tiles: int
    period_positions: int
    period_blocks: tuple[int, ...]


@dataclass(frozen=True)
class Phase5SummaryTest:
    """One of §6.7's per-summary tests on M_b, as a central block records it.

    §6.7: "the three per-summary tests use the linear kernel as the headline (RBF as robustness)".
    """

    #: The linear-kernel headline's permutation p, and its unbiased MMD².
    p: float
    statistic: float
    #: The RBF robustness check's permutation p.
    rbf_p: float
    #: The summary's mean over the event windows, and over the baseline windows.
    event_mean: float
    baseline_mean: float


@dataclass(frozen=True)
class Phase5SummaryTests:
    """One arm's central reading: its joint test on the triple, and the three per-summary tests."""

    #: The central block's joint test (RBF headline): its p and MMD².
    joint_p: float
    joint_statistic: float
    #: Each summary's test, by :data:`gcpsig.network.phase5.SUMMARY_NAMES`.
    tests: dict[str, Phase5SummaryTest]


#: A per-summary test's fields exactly, as ``gcpsig.network.phase5_run`` writes them (2026-12-07).
_SUMMARY_TEST_FIELDS: Final[frozenset[str]] = frozenset(
    {"p", "statistic", "rbf_p", "event_mean", "baseline_mean"}
)
_SUMMARY_TESTS_KEY: Final[str] = "summary_tests"

#: How far ``p·(B + 1)`` may sit from a whole number for ``p`` to be read as the permutation p
#: ``(1 + k)/(B + 1)`` at ``B`` (:func:`_permutation_p`). The run writes each p as one correctly
#: rounded float64 division (:mod:`gcpsig.mmd.permutation`, :func:`gcpsig.network.period.
#: period_phase5_test`), so within half an ulp of the exact quotient, and a float's JSON round
#: trip is exact (``repr`` is the shortest string that reads back to the same double). The
#: product ``p·(B + 1)`` rounds once more, so it lies within ``(1 + k)·(2·2⁻⁵³ + 2⁻¹⁰⁶)`` of
#: ``1 + k``: about ``(B + 1)·2⁻⁵²`` at most, ``2.2e-12`` at B = 10,000. ``1e-9`` is about 450 times
#: that, and a billionth of the lattice's spacing (1 in these units), so no p the run writes is
#: refused and a p off the lattice by more than ``1e-9/(B + 1)`` (about ``1e-13`` at B = 10,000)
#: is. It is the allowance this module's floor check on the same product used before the lattice
#: check replaced it (2026-12-07).
_PERMUTATION_P_TOLERANCE: Final[float] = 1e-9


def _permutation_p(p: float, B: int) -> bool:
    """Whether ``p`` is a permutation p at ``B``: ``(1 + k)/(B + 1)`` for a whole ``0 ≤ k ≤ B``.

    The run counts ``k`` permuted statistics at or above the observed one among ``B`` and writes
    ``(1 + k)/(B + 1)`` (:mod:`gcpsig.mmd.permutation`), so its p's are that lattice and nothing
    else: at least ``1/(B + 1)``, at most 1 (written as exactly 1.0, ``(B + 1)/(B + 1)``), and
    ``p·(B + 1)`` whole to :data:`_PERMUTATION_P_TOLERANCE`. A record computed at another B
    carries p's off it (at B = 99 every p but 1, since 100 and 10,001 share no factor).
    ``p`` is a finite number; its reader checks that first.
    """
    scaled = p * (B + 1)
    whole = round(scaled)
    return 1 <= whole <= B + 1 and abs(scaled - whole) <= _PERMUTATION_P_TOLERANCE and p <= 1.0


def _summary_tests(where: str, central: Mapping[str, Any], *, B: int) -> Phase5SummaryTests:
    """Read one central block's per-summary tests; raise ``ValueError`` naming what is wrong.

    The block names exactly §6.7's three summaries, each with exactly its fields, every one a
    finite number (:func:`_number`). Two ties hold each test to the record's other numbers:

    - **Each p is a permutation p at the registered B.** The run's p is ``(1 + #{T* ≥ T}) /
      (B + 1)`` (:mod:`gcpsig.mmd.permutation`), so it is on that lattice (:func:`_permutation_p`),
      ``B`` the registered one, which :func:`phase5_record_failures` passes from K's
      configuration and never from the record's own. A p off the lattice, below its floor or above
      1, is not one the run could give at that B.
    - **The linear statistic is at most the squared difference of the means.** On one column the
      linear kernel's unbiased MMD² is ``(x̄ − ȳ)² − s²_x/n − s²_y/m`` exactly, ``s²`` the sample
      variance (the unbiased estimator of Gretton et al. 2012 with ``k(x, y) = xy``), so it never
      exceeds ``(x̄ − ȳ)²``, the means the block records. The allowance, ``1e-9`` of the larger
      squared mean (or of 1), is several orders of magnitude above the summation's rounding.

    The joint's p and statistic are read as finite numbers, to be stated beside them.

    References
    ----------
    Gretton, Borgwardt, Rasch, Schölkopf & Smola (2012), "A kernel two-sample test", JMLR 13:
    723–773 (the unbiased MMD² estimator). docs/pre_registration.md §6.7.
    """
    joint_p, joint_statistic = _number(central["p"]), _number(central["statistic"])
    if joint_p is None or joint_statistic is None:
        raise ValueError(f"{where}: the joint test's p or statistic is not a finite number")
    block = central[_SUMMARY_TESTS_KEY]
    if not isinstance(block, dict) or set(block) != set(PHASE5_SUMMARY_NAMES):
        raise ValueError(f"{where}.summary_tests does not name {list(PHASE5_SUMMARY_NAMES)}")
    tests: dict[str, Phase5SummaryTest] = {}
    for name in PHASE5_SUMMARY_NAMES:
        entry, here = block[name], f"{where}.summary_tests.{name}"
        if not isinstance(entry, dict) or set(entry) != _SUMMARY_TEST_FIELDS:
            raise ValueError(f"{here} is not {sorted(_SUMMARY_TEST_FIELDS)}")
        numbers = {key: _number(entry[key]) for key in sorted(_SUMMARY_TEST_FIELDS)}
        missing = sorted(key for key, value in numbers.items() if value is None)
        if missing:
            raise ValueError(f"{here}: {missing} are not finite numbers")
        test = Phase5SummaryTest(**{key: float(entry[key]) for key in _SUMMARY_TEST_FIELDS})
        for key, p in (("p", test.p), ("rbf_p", test.rbf_p)):
            if not _permutation_p(p, B):
                raise ValueError(f"{here}.{key} {p!r} is not a permutation p at B = {B}")
        gap = (test.event_mean - test.baseline_mean) ** 2
        allowance = 1e-9 * max(1.0, test.event_mean**2, test.baseline_mean**2)
        if test.statistic > gap + allowance:
            raise ValueError(
                f"{here}.statistic {test.statistic!r} exceeds the squared difference of its means "
                f"{gap!r}, which the linear MMD² cannot"
            )
        tests[name] = test
    return Phase5SummaryTests(joint_p=joint_p, joint_statistic=joint_statistic, tests=tests)


#: The key under which a reading states why it is not run, ``None`` where it ran (the Phase-5
#: record's version 3; amendment 2026-12-07, second entry).
_NOT_RUN: Final[str] = "not_run"
#: A central reading recorded not run states its reason, the windows it kept and what the rules
#: left out, and nothing else: no contrast was read, so nothing was computed.
_CENTRAL_NOT_RUN_FIELDS: Final[frozenset[str]] = frozenset(
    {_NOT_RUN, "n_events", "n_baselines", "windows_left_out"}
)
#: A period reading recorded not run states its reason and its blocks, none.
_PERIOD_NOT_RUN_FIELDS: Final[frozenset[str]] = frozenset({_NOT_RUN, "n_blocks"})
#: The carrying reading's five fields, each ``None`` where neither reading ran.
_READING_FIELDS: Final[frozenset[str]] = frozenset(
    {"p", "carrier", "statistic", "floor", "interval"}
)


def _not_run(block: object) -> bool:
    """Whether a reading's block states a reason it is not run (§6.7, 2026-12-07 second entry).

    Whether the reason is one, and the block of its form, is :func:`readings_not_run_failures`'s.
    """
    return isinstance(block, dict) and block.get(_NOT_RUN) is not None


def _a_count(value: object) -> bool:
    """Whether ``value`` is a count as the record writes one: an ``int``, not a ``bool``."""
    return type(value) is int and value >= 0


def readings_not_run_failures(doc: Mapping[str, Any]) -> list[str]:
    """Return why the record's readings are not each run or recorded not run of its form.

    §6.7 (amendment 2026-12-07, second entry): "A reading left by these rules with fewer than two
    event windows or fewer than two baseline windows, or a period reading left with no block, is
    recorded as not run, with its reason, and decides nothing, as D² is." Every arm's central and
    period blocks state ``not_run``, ``None`` or a reason (a non-blank string). A central reading
    not run is exactly its reason, its kept counts and its windows left out, the counts leaving
    fewer than two windows on a side; one that ran keeps two a side. A period reading not run is
    exactly its reason and ``n_blocks`` 0; one that ran reads two blocks at least, which its test
    needs. A count that is not one is another guard's, and is not compared, so one fault is one
    failure.
    """
    failures: list[str] = []
    for name, arm in _arm_blocks(doc).items():
        if not isinstance(arm, dict):
            continue
        for rule, form in (
            ("central", _CENTRAL_NOT_RUN_FIELDS),
            ("period", _PERIOD_NOT_RUN_FIELDS),
        ):
            block, where = arm.get(rule), f"{name}.{rule}"
            if not isinstance(block, dict):
                continue
            if _NOT_RUN not in block:
                failures.append(f"{where} states no not_run: neither run nor recorded not run")
                continue
            why = block[_NOT_RUN]
            keys = ("n_events", "n_baselines") if rule == "central" else ("n_blocks",)
            counts = [block.get(key) for key in keys]
            kept = [n for n in counts if _a_count(n) and isinstance(n, int)]
            whole = len(kept) == len(counts)
            if why is None:
                least = 2  # two windows a side, or two blocks
                if whole and min(kept) < least:
                    failures.append(
                        f"{where} ran on {kept}: a {rule} reading with fewer than {least} "
                        "is recorded not run (§6.7, amendment 2026-12-07, second entry)"
                    )
                continue
            if not (isinstance(why, str) and why.strip()):
                failures.append(f"{where}.not_run {why!r:.80} is not a reason")
            elif set(block) != form:
                failures.append(
                    f"{where} is recorded not run and is not {sorted(form)}: {sorted(block)}"
                )
            elif not whole:
                failures.append(f"{where} is recorded not run on {counts!r:.80}, not counts")
            elif (min(kept) >= 2) if rule == "central" else (kept != [0]):
                failures.append(
                    f"{where} is recorded not run on {kept}, which leaves it a contrast"
                )
    return failures


def _arm_name(where: str) -> str:
    """Return the arm a central block's path names: ``"primary"`` or the arm's own name."""
    if where == "primary.central":
        return "primary"
    return where.removeprefix("arms.").removesuffix(".central")


def summary_tests_failures(doc: Mapping[str, Any], *, B: int) -> list[str]:
    """Return why the record's per-summary tests cannot be read, block by block; empty passes.

    Every central block that ran carries them (:data:`gcpsig.network.phase5_run.
    RECORD_SCHEMA_VERSION` 2, 2026-12-07), and nothing else does: the period reading has no
    per-summary test, and a central reading recorded not run has none (version 3).
    """
    failures: list[str] = []
    blocks = _central_blocks(doc)
    allowed = {f"{where}.{_SUMMARY_TESTS_KEY}" for where in blocks}
    found = _keys_anywhere(doc, frozenset({_SUMMARY_TESTS_KEY}))
    stray = [path for path in found if path not in allowed]
    if stray:
        failures.append(
            f"the Phase-5 record carries per-summary tests outside a central block: {stray}"
        )
    for where, central in blocks.items():
        if _not_run(central):
            continue  # no contrast, so no test: its form is readings_not_run_failures'
        try:
            _summary_tests(where, central, B=B)
        except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
            failures.append(f"{where}'s per-summary tests cannot be read: {unreadable!r}")
    return failures


def _summary_tests_by_arm(doc: Mapping[str, Any], *, B: int) -> dict[str, Phase5SummaryTests]:
    """Every central block's per-summary tests by arm, from a record already audited.

    A central reading recorded not run has none (amendment 2026-12-07, second entry).
    """
    return {
        _arm_name(where): _summary_tests(where, central, B=B)
        for where, central in _central_blocks(doc).items()
        if not _not_run(central)
    }


def permutation_p_failures(doc: Mapping[str, Any], *, B: int) -> list[str]:
    """Return each joint-test p of the record that is not a permutation p at ``B``; empty passes.

    Every arm's central joint p (the RBF headline) and its linear p, and its period reading's p,
    are each ``(1 + k)/(B + 1)`` as the run writes them (:func:`_permutation_p`), ``B`` the
    registered one: a record computed at another B carries p's off that lattice, even where it
    states K's B. The other p's of the record are held to the same lattice where they are read:
    the per-summary tests' (:func:`_summary_tests`) and D²'s (:func:`_exploratory_values`). The
    carrying reading's p is not a permutation p (twice the smaller of the central and period
    p's, capped at 1: :func:`gcpsig.supervised.period_rule.combined_p` and §7.4) and is not read
    here: :func:`carrying_reading_failures` ties it to the two.

    The linear and period p's are read by nothing else, so one that is not a finite number is
    refused here; the joint p is read as one by :func:`_summary_tests`, which refuses it there.

    References
    ----------
    Phipson & Smyth (2010), "Permutation P-values should never be zero", Stat. Appl. Genet. Mol.
    Biol. 9(1): 39 (the ``(1 + k)/(B + 1)`` p). docs/pre_registration.md §6.7.
    """
    failures: list[str] = []
    for name, arm in _arm_blocks(doc).items():
        if not isinstance(arm, dict):
            continue
        central, period = arm.get("central"), arm.get("period")
        sites = (
            (f"{name}.central.p", central, "p", False),
            (f"{name}.central.linear_p", central, "linear_p", True),
            (f"{name}.period.p", period, "p", True),
        )
        for where, block, key, own in sites:
            if not isinstance(block, dict) or _not_run(block):
                continue  # a reading not run has no p (amendment 2026-12-07, second entry)
            p = _number(block.get(key))
            if p is None:
                if own:
                    failures.append(f"{where} {block.get(key)!r} is not a finite number")
            elif not _permutation_p(p, B):
                failures.append(f"{where} {p!r} is not a permutation p at B = {B}")
    return failures


#: The allowance on an arm's carrying p against twice the smaller of its central and period p's,
#: at most 1, or the one reading's own p where the other is not run (:func:`carrying_reading_failures`),
#: derived as :data:`_PERMUTATION_P_TOLERANCE` is, from the rounding between the run's p's and the
#: record's. There is none: ``min`` returns one of its arguments, doubling a double in (0, 1] only
#: moves its exponent (the smallest p a run writes, 1/(B + 1), is far above the subnormals), and
#: ``min(1.0, ·)`` again returns an argument; a reading read alone is its own p, copied. So
#: :func:`gcpsig.supervised.period_rule.combined_p` rounds nothing, the check's own three
#: operations round nothing, and JSON writes each double by its shortest round-trip form and reads
#: it back exactly. The bound is zero and so is the allowance: a carrying p one unit in the last
#: place off is not one the run wrote.
_CARRYING_P_TOLERANCE: Final[float] = 0.0


def carrying_reading_failures(doc: Mapping[str, Any], *, config: Phase5Config) -> list[str]:
    """Return each arm whose carrying reading is not the one §6.7 makes of its two; empty passes.

    §6.7 as amended 2026-11-25: Phase 5's decision p is twice the smaller of the central joint
    test's p (its RBF headline, ``central.p``) and the period reading's (``period.p``), at most 1,
    and "the reading with the smaller p carries, the central one on a tie", its statistic "read
    against its own floor" with its own interval (:func:`gcpsig.network.period.phase5_two_rules`).
    Amendment 2026-12-07 (second entry): "With one of the two readings not run, Phase 5 is read by
    the other alone, its p not doubled", and with neither run nothing carries. So, for each arm, the
    primary and each of §8's arms run:

    - **both ran**: the carrier is the reading with the smaller p, the central one on a tie, and
      the p twice that p, at most 1;
    - **one ran**: the carrier is that reading and the p its own p, not doubled;
    - **neither ran**: the reading's five fields are each ``None``;

    and where a reading carries, the reading's **statistic** and **interval** are the carrier's own
    (``central.statistic`` and ``central.interval``, the joint-RBF MMD² and its event bootstrap;
    or ``period.statistic`` and ``period.interval``), each exactly as the record writes it, and its
    **floor** is the carrier's registered one (``config``, K's: §6.7's for the central reading, the
    period reading's §9.2 floor for the period one). The p is held within
    :data:`_CARRYING_P_TOLERANCE`. The combination is written out here from §6.7, not read through
    :func:`gcpsig.supervised.period_rule.combined_p` or the writer's own functions, which a check
    that called them would agree with in any error. Until 2026-12-07 (agent 42) only the p was
    tied, and only the primary's floor; the carrier, statistic and interval were not.

    A p that is not a finite number is refused by its own reader (the reading's by
    :func:`_phase5_arm`, the central p by :func:`_summary_tests`, the period p by
    :func:`permutation_p_failures`), so a comparison that needs one is passed over here and the
    record is refused once for it. Whether a reading is run or recorded not run is read from its
    ``not_run`` (:func:`readings_not_run_failures` holds its form). One failure an arm, naming each
    field that is off.
    """
    failures: list[str] = []
    for name, arm in _arm_blocks(doc).items():
        if not isinstance(arm, dict):
            continue
        reading, central, period = arm.get("reading"), arm.get("central"), arm.get("period")
        if not (
            isinstance(reading, dict) and isinstance(central, dict) and isinstance(period, dict)
        ):
            continue
        central_ran, period_ran = not _not_run(central), not _not_run(period)
        if not (central_ran or period_ran):
            stated = sorted(k for k in reading if reading[k] is not None)
            if stated or set(reading) != _READING_FIELDS:
                failures.append(
                    f"{name}.reading states {stated or sorted(reading)}, where neither reading ran "
                    "and nothing carries (§6.7, amendment 2026-12-07, second entry)"
                )
            continue
        c = _number(central.get("p")) if central_ran else None
        q = _number(period.get("p")) if period_ran else None
        if (central_ran and c is None) or (period_ran and q is None):
            continue  # each p's own reader refuses it
        if c is not None and q is not None:
            carrier, expected = ("central" if c <= q else "period"), min(1.0, 2.0 * min(c, q))
            how = f"twice the smaller of its central p {c!r} and its period p {q!r}, at most 1"
        elif c is not None:
            carrier, expected, how = "central", c, "the central p alone, not doubled"
        else:
            assert q is not None
            carrier, expected, how = "period", q, "the period p alone, not doubled"
        block = central if carrier == "central" else period
        floor = config.effect_floor if carrier == "central" else config.period_floor
        off: list[str] = []
        if reading.get("carrier") != carrier:
            off.append(f"its carrier {reading.get('carrier')!r} is not the {carrier} reading")
        p = reading.get("p")
        if p is None:
            off.append(f"it states no p where the {carrier} reading carries")
        elif _number(p) is not None and abs(float(p) - expected) > _CARRYING_P_TOLERANCE:
            off.append(f"its p {p!r} is not {how} ({expected!r})")
        for key in ("statistic", "interval"):
            if not _same(reading.get(key), block.get(key)):
                off.append(
                    f"its {key} {reading.get(key)!r} is not the {carrier} reading's "
                    f"{block.get(key)!r}"
                )
        if not _json_equal(reading.get("floor"), floor):
            off.append(
                f"its floor {reading.get('floor')!r} is not the {carrier} reading's registered "
                f"floor {floor!r}"
            )
        if off:
            failures.append(f"{name}.reading is not its carrying reading (§6.7): {'; '.join(off)}")
    return failures


#: What the per-summary tests decide, stated beside them in the report.
SUMMARY_TESTS_DECIDE: Final[str] = (
    "Nothing: §6.7 reports each summary statistic's p individually beside the joint test on the "
    "triple, the linear kernel's the headline (p) and the RBF's the robustness check (rbf_p). "
    "§7.4 reads Phase 5 by the joint test under the two window rules (the zone above); no "
    "per-summary p gates an outcome or enters §12.1's ledger, and the period reading has none."
)


def summary_tests_report(tests: Phase5SummaryTests) -> dict[str, Any]:
    """Return what the report states of one arm's central reading: the joint, then each summary."""
    return {
        "joint": {"p": tests.joint_p, "statistic": tests.joint_statistic},
        "per_summary": {name: asdict(tests.tests[name]) for name in PHASE5_SUMMARY_NAMES},
        "decides": SUMMARY_TESTS_DECIDE,
    }


#: The two exploratory blocks a Phase-5 central block carries, and each one's fields exactly
#: (the form the driver's owner gave, 2026-12-04; D²'s two per-window counts added 2026-12-05,
#: amendment 2026-12-04, third entry). Each count list holds one entry a window: the block's
#: ``n_events`` and ``n_baselines``.
_SECOND_MOMENT_SCALARS: Final[frozenset[str]] = frozenset(
    {"p", "statistic", "event_mean", "baseline_mean"}
)
_SECOND_MOMENT_COUNTS: Final[dict[str, str]] = {
    "event_pairs_left_out": "n_events",
    "baseline_pairs_left_out": "n_baselines",
}
#: D²'s windows with no valued pair, left out of its contrast: a count each, leaving the two a
#: side its MMD² needs (amendment 2026-12-06, sixth entry).
_SECOND_MOMENT_WINDOW_COUNTS: Final[dict[str, str]] = {
    "event_windows_left_out": "n_events",
    "baseline_windows_left_out": "n_baselines",
}
#: Why D² is not run, or ``None`` where it ran (amendment 2026-12-06, eighth entry).
_SECOND_MOMENT_NOT_RUN: Final[str] = "not_run"
_SECOND_MOMENT_FIELDS: Final[frozenset[str]] = (
    _SECOND_MOMENT_SCALARS
    | frozenset(_SECOND_MOMENT_COUNTS)
    | frozenset(_SECOND_MOMENT_WINDOW_COUNTS)
    | {_SECOND_MOMENT_NOT_RUN}
)
_DIAGNOSTICS_FIELDS: Final[frozenset[str]] = frozenset(
    {"event_inverse_participation", "baseline_inverse_participation"}
)
_EXPLORATORY_KEYS: Final[frozenset[str]] = frozenset({"second_moment", "diagnostics"})


def _keys_anywhere(doc: object, keys: frozenset[str], where: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(doc, dict):
        for key, value in doc.items():
            here = f"{where}.{key}" if where else str(key)
            if key in keys:
                found.append(here)
            found.extend(_keys_anywhere(value, keys, here))
    elif isinstance(doc, list):
        for i, value in enumerate(doc):
            found.extend(_keys_anywhere(value, keys, f"{where}[{i}]"))
    return found


def _central_blocks(doc: Mapping[str, Any]) -> dict[str, Any]:
    """Every central block of the record, by its path: the primary arm's, then each §8 arm's."""
    blocks: dict[str, Any] = {}
    primary = doc.get("primary")
    if isinstance(primary, dict):
        blocks["primary.central"] = primary.get("central")
    arms = doc.get("arms")
    if isinstance(arms, dict):
        for name, arm in arms.items():
            if isinstance(arm, dict):
                blocks[f"arms.{name}.central"] = arm.get("central")
    return blocks


def _exploratory_values(where: str, central: Mapping[str, Any], *, B: int) -> Phase5LedgerValues:
    """Read one central block's D² and 1/IPR; raise ``ValueError`` naming what is wrong.

    D²'s p, where it is run, is a permutation p at the registered ``B`` (:func:`_permutation_p`).
    """
    moment, diagnostics = central["second_moment"], central["diagnostics"]
    if not isinstance(moment, dict) or set(moment) != _SECOND_MOMENT_FIELDS:
        raise ValueError(f"{where}.second_moment is not {sorted(_SECOND_MOMENT_FIELDS)}")
    if not isinstance(diagnostics, dict) or set(diagnostics) != _DIAGNOSTICS_FIELDS:
        raise ValueError(f"{where}.diagnostics is not {sorted(_DIAGNOSTICS_FIELDS)}")
    not_run = moment[_SECOND_MOMENT_NOT_RUN]
    if not_run is not None and not (isinstance(not_run, str) and not_run.strip()):
        raise ValueError(f"{where}.second_moment.not_run {not_run!r} is not a reason")
    numbers = {f"diagnostics.{k}": _number(v) for k, v in diagnostics.items()}
    if not_run is None:
        numbers.update(
            {f"second_moment.{k}": _number(moment[k]) for k in sorted(_SECOND_MOMENT_SCALARS)}
        )
    else:
        # D² not run carries no number (amendment 2026-12-06, eighth entry).
        stated = sorted(k for k in _SECOND_MOMENT_SCALARS if moment[k] is not None)
        if stated:
            raise ValueError(f"{where}.second_moment is not run and states {stated}")
    missing = sorted(k for k, v in numbers.items() if v is None)
    if missing:
        raise ValueError(f"{where}: {missing} are not finite numbers")
    values = Phase5LedgerValues(
        d2_p=None if not_run is not None else float(moment["p"]),
        d2_statistic=None if not_run is not None else float(moment["statistic"]),
        d2_event_mean=None if not_run is not None else float(moment["event_mean"]),
        d2_baseline_mean=None if not_run is not None else float(moment["baseline_mean"]),
        event_inverse_participation=float(diagnostics["event_inverse_participation"]),
        baseline_inverse_participation=float(diagnostics["baseline_inverse_participation"]),
        d2_not_run=not_run,
    )
    if values.d2_p is not None and not _permutation_p(values.d2_p, B):
        raise ValueError(
            f"{where}.second_moment.p {values.d2_p!r} is not a permutation p at B = {B}"
        )
    if values.event_inverse_participation <= 0 or values.baseline_inverse_participation <= 0:
        raise ValueError(f"{where}.diagnostics: a mean of 1/IPR is not positive")
    for key, n_key in _SECOND_MOMENT_COUNTS.items():
        counts = moment[key]
        # bool is an int subclass and JSON has no integer-valued float: a count is an int exactly.
        if not isinstance(counts, list) or any(type(n) is not int or n < 0 for n in counts):
            raise ValueError(f"{where}.second_moment.{key} is not a list of non-negative counts")
        if len(counts) != central[n_key]:
            raise ValueError(
                f"{where}.second_moment.{key} holds {len(counts)} windows, the block's {n_key} "
                f"{central[n_key]!r}"
            )
    kept = []
    for key, n_key in _SECOND_MOMENT_WINDOW_COUNTS.items():
        n = moment[key]
        if type(n) is not int or not 0 <= n <= central[n_key]:
            raise ValueError(
                f"{where}.second_moment.{key} {n!r} is not a count of windows of {central[n_key]!r}"
            )
        kept.append(central[n_key] - n)
    # D² runs exactly where two windows a side keep a D² (amendment 2026-12-06, eighth entry).
    if (not_run is None) != (min(kept) >= 2):
        raise ValueError(
            f"{where}.second_moment keeps {kept[0]} event and {kept[1]} baseline windows with a "
            f"D², and reads {'run' if not_run is None else 'not run'}: D² runs where two a side do"
        )
    return values


def _d2_pairs_left_out(doc: Mapping[str, Any]) -> dict[str, D2PairsLeftOut]:
    """Return every central block's per-window counts by arm, from a record already audited.

    Read only after :func:`phase5_exploratory` found no failure, so each block is in its form.
    """
    out: dict[str, D2PairsLeftOut] = {}
    for where, central in _central_blocks(doc).items():
        if isinstance(central, dict) and "second_moment" in central:
            moment = central["second_moment"]
            name = (
                "primary"
                if where == "primary.central"
                else where.removeprefix("arms.").removesuffix(".central")
            )
            out[name] = D2PairsLeftOut(
                event=tuple(moment["event_pairs_left_out"]),
                baseline=tuple(moment["baseline_pairs_left_out"]),
                event_windows=moment["event_windows_left_out"],
                baseline_windows=moment["baseline_windows_left_out"],
            )
    return out


def d2_pairs_left_out_report(counts: D2PairsLeftOut) -> dict[str, Any]:
    """Return what the report states of one arm's D² pairs left out: per window, and in sum."""
    return {
        "event_windows": list(counts.event),
        "baseline_windows": list(counts.baseline),
        "event_total": sum(counts.event),
        "baseline_total": sum(counts.baseline),
        "event_windows_with_any": sum(1 for n in counts.event if n > 0),
        "baseline_windows_with_any": sum(1 for n in counts.baseline if n > 0),
        # The windows with no D², left out of its contrast (amendment 2026-12-06, sixth entry).
        "event_windows_without_d2": counts.event_windows,
        "baseline_windows_without_d2": counts.baseline_windows,
    }


def _arm_blocks(doc: Mapping[str, Any]) -> dict[str, Any]:
    """Every arm block of the Phase-5 record, by name: ``"primary"``, then each §8 arm run."""
    blocks: dict[str, Any] = {"primary": doc.get("primary")}
    arms = doc.get("arms")
    if isinstance(arms, dict):
        blocks.update({str(name): arm for name, arm in arms.items()})
    return blocks


def _counts(value: object, n: object, what: str) -> tuple[int, ...]:
    # bool is an int subclass and JSON has no integer-valued float: a count is an int exactly.
    if not isinstance(value, list) or any(type(k) is not int or k < 0 for k in value):
        raise ValueError(f"{what} is not a list of non-negative counts")
    if len(value) != n:
        raise ValueError(f"{what} holds {len(value)} windows, not the block's {n!r}")
    return tuple(value)


def _eggs_left_out(arm: Mapping[str, Any]) -> EggsLeftOut:
    """Read one arm block's eggs left out; raise ``ValueError`` naming what is wrong.

    A central reading recorded not run read no matrix, so counts no window's eggs (amendment
    2026-12-07, second entry): its ``event`` and ``baseline`` are empty and its reason is stated.
    """
    central = arm["central"]
    period = arm["period_eggs_left_out"]
    if not isinstance(period, dict) or set(period) != {"tiles", "eggs"}:
        raise ValueError(f"period_eggs_left_out is not its tiles and eggs: {period!r:.80}")
    tiles, eggs = period["tiles"], period["eggs"]
    if type(tiles) is not int or type(eggs) is not int or not 0 <= tiles <= eggs:
        raise ValueError(f"period_eggs_left_out {period!r:.80} is not tiles within the eggs")
    if (tiles == 0) != (eggs == 0):
        raise ValueError(f"period_eggs_left_out {period!r:.80} has eggs without tiles")
    if _not_run(central):
        return EggsLeftOut(
            event=(),
            baseline=(),
            period_tiles=tiles,
            period_eggs=eggs,
            central_not_run=str(central[_NOT_RUN]),
        )
    block = central["eggs_left_out"]
    if not isinstance(block, dict) or set(block) != {"event", "baseline"}:
        raise ValueError(
            f"central.eggs_left_out is not its event and baseline counts: {block!r:.80}"
        )
    event = _counts(block["event"], central["n_events"], "central.eggs_left_out.event")
    baseline = _counts(block["baseline"], central["n_baselines"], "central.eggs_left_out.baseline")
    return EggsLeftOut(event=event, baseline=baseline, period_tiles=tiles, period_eggs=eggs)


def eggs_left_out_failures(doc: Mapping[str, Any]) -> list[str]:
    """Return why the record's eggs left out, arm by arm, cannot be read; empty is a pass."""
    failures: list[str] = []
    for name, arm in _arm_blocks(doc).items():
        try:
            _eggs_left_out(arm)
        except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
            failures.append(
                f"the Phase-5 {name} arm's eggs left out cannot be read: {unreadable!r}"
            )
    return failures


def eggs_left_out_report(counts: EggsLeftOut) -> dict[str, Any]:
    """Return what the report states of one arm's eggs left out: per window, and in sum."""
    return {
        "event_windows": list(counts.event),
        "baseline_windows": list(counts.baseline),
        "event_total": sum(counts.event),
        "baseline_total": sum(counts.baseline),
        "event_windows_with_any": sum(1 for n in counts.event if n > 0),
        "baseline_windows_with_any": sum(1 for n in counts.baseline if n > 0),
        "period_tiles_with_any": counts.period_tiles,
        "period_total": counts.period_eggs,
    }


def _event_ids_in(value: object, among: Sequence[int] | None, what: str) -> tuple[int, ...]:
    ids = _ids(value, what)
    if among is None:
        return ids
    stray = sorted(set(ids) - set(among))
    if stray:
        raise ValueError(f"{what} name events the record does not read: {stray}")
    return ids


def _windows_left_out(arm: Mapping[str, Any], doc: Mapping[str, Any]) -> WindowsLeftOut:
    """Read one arm block's windows and tiles left out; raise ``ValueError`` naming what is wrong.

    The events are distinct registry ids among the record's ``events``, the two causes disjoint,
    and the central reading's events read the record's less them; the tiles count at least the
    positions they took out, and a block left out took one out at least; the blocks are distinct
    ids among ``period_events``, and the period reading read the rest. A count read here that is
    not a count is another guard's (:func:`phase5_record_failures` reads ``n_events`` and
    ``n_blocks``), and is not compared, so one fault is one failure. A record naming no
    ``events`` is read (§7.8's and §6.9's ties refuse it, not this reader), its events left out
    read as ids and compared with none.
    """
    central = arm["central"]
    block = _block(
        central["windows_left_out"],
        ("event", "baseline", "events_without_baseline"),
        "central.windows_left_out",
    )
    named = doc.get("events")
    events = None if named is None else tuple(_count(e) for e in named)
    own = _event_ids_in(block["event"], events, "central.windows_left_out.event")
    without = _event_ids_in(
        block["events_without_baseline"], events, "central.windows_left_out.events_without_baseline"
    )
    if set(own) & set(without):
        raise ValueError(f"events left out twice: {sorted(set(own) & set(without))}")
    baseline = _count(block["baseline"])
    n_events = central["n_events"]
    if (
        events is not None
        and type(n_events) is int
        and n_events != len(events) - len(own) - len(without)
    ):
        raise ValueError(
            f"the central reading read {n_events!r} events of the record's {len(events)},"
            f" {len(own)} left out by their window and {len(without)} with no baseline left"
        )
    if without and baseline == 0:
        raise ValueError("an event lost every baseline, and no baseline window is left out")
    tiles = _block(arm["period_tiles_left_out"], ("tiles", "positions", "blocks"), "period")
    n_tiles, positions = _count(tiles["tiles"]), _count(tiles["positions"])
    period_events = tuple(_count(e) for e in doc["period_events"])
    blocks = _event_ids_in(tiles["blocks"], period_events, "period_tiles_left_out.blocks")
    if not positions <= n_tiles or (n_tiles == 0) != (positions == 0) or len(blocks) > positions:
        raise ValueError(
            f"period_tiles_left_out {dict(tiles)!r:.80} is not tiles taking positions and blocks out"
        )
    n_blocks = arm["period"]["n_blocks"]
    if type(n_blocks) is int and n_blocks != len(period_events) - len(blocks):
        raise ValueError(
            f"the period reading read {arm['period']['n_blocks']!r} blocks of the record's "
            f"{len(period_events)}, {len(blocks)} left out"
        )
    return WindowsLeftOut(
        events=own,
        baseline_windows=baseline,
        events_without_baseline=without,
        period_tiles=n_tiles,
        period_positions=positions,
        period_blocks=blocks,
    )


def _among_the_primary_s(arm: WindowsLeftOut, primary: WindowsLeftOut) -> bool:
    """Whether an arm left out only windows and tiles the primary reading left out (§8).

    An arm leaves a window or tile out only where it is short in the primary reading too, and
    refuses at one its removal made short (the owner's decision of 2026-12-08, item 27 (a)). So
    the arm's event windows left out are among the primary's, and its baseline windows, tiles and
    positions no more than the primary's; an event the arm took out, by its window or for want of
    a baseline, the primary took out by one or the other; and a block the arm left out, the
    primary left out.
    """
    taken_out = set(primary.events) | set(primary.events_without_baseline)
    return (
        set(arm.events) <= set(primary.events)
        and set(arm.events) | set(arm.events_without_baseline) <= taken_out
        and arm.baseline_windows <= primary.baseline_windows
        and arm.period_tiles <= primary.period_tiles
        and arm.period_positions <= primary.period_positions
        and set(arm.period_blocks) <= set(primary.period_blocks)
    )


def windows_left_out_failures(doc: Mapping[str, Any]) -> list[str]:
    """Return why the record's windows and tiles left out, arm by arm, cannot be read; empty passes.

    Each arm's are in their form (:func:`_windows_left_out`), and an arm run leaves out only what
    the primary reading left out (:func:`_among_the_primary_s`): §8 refuses an arm's run on a
    window or tile its removal made short (amendment 2026-12-06, sixth and eighth entries), and the
    arm leaves out one already short in the primary reading, as the primary does (the owner's
    decision of 2026-12-08, item 27 (a)). Where the primary's cannot be read, that is its one
    failure, and no arm's is compared with it.
    """
    failures: list[str] = []
    try:
        for event in (*doc["period_events"], *(doc.get("events") or ())):
            _count(event)
    except (KeyError, TypeError, ValueError):
        return failures  # the record's events are other guards' to refuse
    read: dict[str, WindowsLeftOut] = {}
    for name, arm in _arm_blocks(doc).items():
        try:
            read[name] = _windows_left_out(arm, doc)
        except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
            failures.append(
                f"the Phase-5 {name} arm's windows left out cannot be read: {unreadable!r}"
            )
    primary = read.get("primary")
    for name, left in read.items():
        if name != "primary" and primary is not None and not _among_the_primary_s(left, primary):
            failures.append(
                f"the Phase-5 {name} arm left out windows or tiles the primary reading did not, "
                f"where §8 refuses the arm: {left!r} against the primary's {primary!r}"
            )
    return failures


def windows_left_out_report(counts: WindowsLeftOut) -> dict[str, Any]:
    """Return what the report states of one arm's windows and tiles left out (§6.7)."""
    return {
        "event_windows": len(counts.events),
        "events": list(counts.events),
        "baseline_windows": counts.baseline_windows,
        "events_without_baseline": list(counts.events_without_baseline),
        "period_tiles": counts.period_tiles,
        "period_positions": counts.period_positions,
        "period_blocks": list(counts.period_blocks),
    }


def _phase5_refusal(block: object) -> dict[str, Any]:
    """Parse one arm's refusal as the Phase-5 record keeps it; raise ``ValueError`` if malformed.

    A refusal is a window or tile §8 refused the arm at: one the arm's removal left with fewer
    than two eggs (amendment 2026-12-06, sixth entry), by taking eggs off it (``removed``), by
    leaving eggs with zero variance (``left_out``), or both
    (:class:`gcpsig.network.phase5_run.Phase5ArmRefusedError`). One naming neither met a window
    already short before any removal, which the arm leaves out as the primary does and does not
    refuse at (the owner's decision of 2026-12-08, item 27 (a)), and is refused here.
    """
    if not isinstance(block, dict) or set(block) != PHASE5_REFUSAL_FIELDS:
        raise ValueError(f"an arm's refusal is not {sorted(PHASE5_REFUSAL_FIELDS)}: {block!r:.80}")
    if block["unit"] not in ("window", "tile"):
        raise ValueError(f"an arm's refusal names no window or tile: {block['unit']!r}")
    if not all(isinstance(block[k], str) and block[k].strip() for k in ("reason", "start", "what")):
        raise ValueError(f"an arm's refusal is not stated: {block!r:.80}")
    for key in ("eggs", "left_out", "removed"):
        if not isinstance(block[key], list) or any(type(e) is not int for e in block[key]):
            raise ValueError(f"an arm's refusal names its {key} by no egg ids: {block[key]!r:.80}")
    if len(block["eggs"]) >= 2 or not (block["left_out"] or block["removed"]):
        raise ValueError(
            f"an arm's refusal names a window left with {len(block['eggs'])} eggs, "
            f"{len(block['left_out'])} left out and {len(block['removed'])} removed: not a window "
            "the arm's removal left with no M_b"
        )
    return dict(block)


def phase5_arms_failures(doc: Mapping[str, Any]) -> list[str]:
    """Return why the record's §8 arms are not each run, not run or refused once; empty passes.

    An arm is run (``arms``), not run for want of an archive (``not_run``), or refused at a window
    or tile (``refused``, :func:`_phase5_refusal`; amendment 2026-12-06, sixth entry), once.
    """
    try:
        refused = {str(arm): _phase5_refusal(why) for arm, why in doc["refused"].items()}
        ran, not_run = set(doc["arms"]), set(doc["not_run"])
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        return [f"the Phase-5 record's refused arms cannot be read: {unreadable!r}"]
    kinds = (ran, not_run, set(refused))
    unknown = sorted((ran | not_run | set(refused)) - set(PHASE5_ARMS))
    if unknown or any(sum(arm in kind for kind in kinds) != 1 for arm in PHASE5_ARMS):
        return [
            f"§8's arms are not each run, not run or refused once in the Phase-5 record: ran "
            f"{sorted(ran)}, not run {sorted(not_run)}, refused {sorted(refused)}"
        ]
    return []


def phase5_exploratory(
    doc: Mapping[str, Any], *, B: int
) -> tuple[Phase5LedgerValues | None, dict[str, Phase5LedgerValues], list[str]]:
    """Read the record's D² and 1/IPR: the primary arm's, each §8 arm's, and every failure.

    The blocks live in each arm's central block and nowhere else. A block carries both or
    neither; every central block that ran carries them, or none does (one function writes them
    all); and each is in its exact form, with finite numbers, D²'s p a permutation p at the
    registered ``B`` and 1/IPR's means positive. With no block anywhere the primary's values are
    ``None`` and the ledger lists the two entries not run. A central reading recorded not run
    computed neither, and has no values here (amendment 2026-12-07, second entry).
    """
    failures: list[str] = []
    blocks = _central_blocks(doc)
    allowed = {f"{where}.{key}" for where in blocks for key in _EXPLORATORY_KEYS}
    stray = [path for path in _keys_anywhere(doc, _EXPLORATORY_KEYS) if path not in allowed]
    if stray:
        failures.append(f"the Phase-5 record carries D² or 1/IPR outside a central block: {stray}")
    # A block carrying either counts as carrying; one without the other fails its read below. A
    # central reading recorded not run computed neither (amendment 2026-12-07, second entry): it is
    # not among the blocks that carry them or do not, and either key in it is the form check's.
    carrying = {
        where: isinstance(central, dict) and any(key in central for key in _EXPLORATORY_KEYS)
        for where, central in blocks.items()
        if not _not_run(central)
    }
    if len(set(carrying.values())) > 1:
        without = sorted(where for where, carries in carrying.items() if not carries)
        failures.append(f"some central blocks carry D² and 1/IPR and these do not: {without}")
        return None, {}, failures
    values: dict[str, Phase5LedgerValues] = {}
    for where, carries in carrying.items():
        if carries:
            try:
                values[where] = _exploratory_values(where, blocks[where], B=B)
            except (KeyError, TypeError, ValueError) as unreadable:
                failures.append(f"{where}'s D² and 1/IPR cannot be read: {unreadable!r}")
    arms = {
        where.removeprefix("arms.").removesuffix(".central"): v
        for where, v in values.items()
        if where != "primary.central"
    }
    return values.get("primary.central"), arms, failures


def _phase5_arm(arm: Mapping[str, Any]) -> Phase5ArmReading:
    """Return one arm's carrying reading as §8's table reads it.

    Its p and statistic are finite numbers (:func:`_number`), and the counts of the rule that
    carries are counts (:func:`_count`): ``int()`` would read ``"40"``, ``True`` and ``40.0`` as
    40, and a period count of ``"8"`` times five shadows as ``"88888"``.

    A reading with no p is the reading of an arm on which neither reading ran (amendment 2026-12-07,
    second entry): nothing carries, and every field is ``None``. Whether neither ran, and whether
    the rest of the reading says so, is :func:`carrying_reading_failures`'s, so one fault is one
    failure.

    Raises
    ------
    ValueError
        If the p or statistic is not a finite number, the carrier is neither rule, or a count it
        reads is not a count.
    """
    reading = arm["reading"]
    carrier = reading["carrier"]
    if reading["p"] is None:
        return Phase5ArmReading(None, None, None, None, None)
    p, statistic = _number(reading["p"]), _number(reading["statistic"])
    if p is None or statistic is None:
        raise ValueError("the reading's p or statistic is not a number")
    if carrier == "central":
        counts = (_count(arm["central"]["n_events"]), _count(arm["central"]["n_baselines"]))
    elif carrier == "period":
        blocks = _count(arm["period"]["n_blocks"])
        counts = (blocks, blocks * N_SHADOWS)
    else:
        raise ValueError(f"the carrier {carrier!r} is neither rule")
    return Phase5ArmReading(p, statistic, carrier, counts[0], counts[1])


#: §7.4's reading of a Phase 5 not run, as the record writes a zone: no zone, no p, no MMD², no
#: floor, and no verdict (:class:`gcpsig.supervised.outcome.Phase5Reading`; amendment 2026-12-07,
#: second entry).
_NOT_RUN_ZONE_RECORDED: Final[dict[str, Any]] = {
    "zone": None,
    "p_value": None,
    "joint_mmd2": None,
    "effect_floor": None,
    "resolution": Phase5Resolution.NO_VERDICT.value,
}


def _zone_of_arm(arm: Mapping[str, Any]) -> Phase5Reading:
    """Return the recorded zone, checked by its constructor and against §7.4's reading of the arm.

    The recorded zone's numbers, the reading's p and, where it is read, its interval are numbers
    (:func:`_recorded_number`; the floor ``None`` where §6.7's does not exist): a bare read would
    take ``"0.3"`` for 0.3 and ``True`` for 1, and a recorded ``True`` compares equal to a statistic
    of 1.0. The reading's statistic and floor are refused as numbers by
    :func:`~gcpsig.supervised.outcome.read_phase5`.

    Where the reading has no p, nothing carries (neither reading ran, amendment 2026-12-07, second
    entry), and the recorded zone is §7.4's reading of a Phase 5 not run, written out here from
    :class:`gcpsig.supervised.outcome.Phase5Reading`'s own statement of it: no zone, no p, no MMD²,
    no floor, and no verdict (:data:`_NOT_RUN_ZONE_RECORDED`).

    Raises
    ------
    ValueError
        If the recorded zone is not the one :func:`gcpsig.supervised.outcome.read_phase5` gives
        the carrying reading, its interval read only at ``p ≥ 0.20`` as the driver reads it, or a
        number it reads is not one.
    TypeError
        If the reading's statistic or floor is not a number (:func:`~gcpsig.supervised.outcome.
        read_phase5`).
    """
    zone = arm["zone"]
    if arm["reading"]["p"] is None:
        if not _json_equal(zone, _NOT_RUN_ZONE_RECORDED):
            raise ValueError(
                f"the recorded zone {zone!r:.120} is not §7.4's reading of a Phase 5 not run"
            )
        return Phase5Reading(
            zone=None,
            p_value=None,
            joint_mmd2=None,
            effect_floor=None,
            resolution=Phase5Resolution.NO_VERDICT,
        )
    floor = zone["effect_floor"]
    recorded = Phase5Reading(
        zone=None if zone["zone"] is None else Zone(zone["zone"]),
        p_value=_recorded_number(zone["p_value"], "the recorded zone's p_value"),
        joint_mmd2=_recorded_number(zone["joint_mmd2"], "the recorded zone's joint_mmd2"),
        effect_floor=(
            None if floor is None else _recorded_number(floor, "the recorded zone's effect_floor")
        ),
        resolution=Phase5Resolution(zone["resolution"]),
    )
    reading = arm["reading"]
    p = _recorded_number(reading["p"], "the reading's p")
    interval = reading["interval"]
    excludes = (
        interval_above_zero(
            (
                _recorded_number(interval[0], "the reading's interval"),
                _recorded_number(interval[1], "the reading's interval"),
            )
        )
        if p >= INTERVAL_P
        else False
    )
    again = read_phase5(
        p, reading["statistic"], effect_floor=reading["floor"], effect_ci_excludes_null=excludes
    )
    if again != recorded:
        raise ValueError(f"the recorded zone {recorded!r} is not §7.4's {again!r}")
    return recorded


def phase5_record_failures(doc: Mapping[str, Any], *, config: Phase5Config) -> list[str]:
    """Return every reason the report cannot read ``doc`` as the real Phase-5 run; empty is a pass.

    - it is a **real run**, released by a Phase-1 verdict it names by commit and sha256, and
      names the cleaning of each archive it read by its record's sha256, the error-list
      arm's exactly where that arm was given one (:func:`cleaning_named_failures`,
      :func:`error_list_read_failures`, 2026-12-06);
    - its **configuration** is ``config``, K's registered values read through
      :meth:`~gcpsig.network.phase5_run.Phase5Config.from_registered`, compared exactly, with no
      exploratory reason;
    - its **span** is the main set, and its **registry** the pinned snapshot, as Phase 3's;
    - its primary **zone** is §7.4's reading of its carrying reading, against the registered floor
      of the rule that carries, or of a Phase 5 not run where neither reading ran;
    - every arm's two readings are each **run or recorded not run** with a reason, in their form
      (:func:`readings_not_run_failures`; amendment 2026-12-07, second entry);
    - its **form** is this version's (:data:`gcpsig.network.phase5_run.RECORD_SCHEMA_VERSION`);
    - its **D² and 1/IPR**, where it carries them, are as :func:`phase5_exploratory` reads them;
    - every central block's **per-summary tests** are as :func:`summary_tests_failures` reads
      them, each p a permutation p at the registered B and each statistic within its means;
    - **every permutation p** it carries, the joint's, its linear p, D²'s, each per-summary p and
      RBF p, and the period reading's, is ``(1 + k)/(B + 1)`` at K's registered B
      (:func:`_permutation_p`, :func:`permutation_p_failures`), read at that B and never at one
      the record states, so a record computed at another B is refused;
    - each arm's **carrying reading** is §6.7's: twice the smaller of its central and period p's,
      at most 1, the smaller carrying; the one that ran alone, not doubled; or none; its carrier,
      statistic, floor (the carrier's registered one, ``config``) and interval the carrier's own
      (:func:`carrying_reading_failures`);
    - each of **§8's arms** reads as the primary does (:func:`_zone_of_arm`, :func:`_phase5_arm`),
      and its **period events** are event ids (:func:`_count`): their numbers numbers and their
      counts counts, so the report's read of them cannot refuse a record this passed.
    """
    failures = _real_run_failures(doc, "the Phase-5 record")
    if doc.get("schema_version") != PHASE5_RECORD_SCHEMA_VERSION:
        failures.append(
            f"the Phase-5 record is of form {doc.get('schema_version')!r}, not "
            f"{PHASE5_RECORD_SCHEMA_VERSION}"
        )
    failures.extend(
        error_list_read_failures(
            doc.get("phase1_cleaning"), doc.get("not_run"), "the Phase-5 record"
        )
    )
    provenance = doc.get("provenance")
    recorded = provenance.get("config") if isinstance(provenance, dict) else None
    if not _json_equal(recorded, asdict(config)):
        failures.append("the Phase-5 record's configuration is not K's registered values")
    failures.extend(_span_failures(doc, "the Phase-5 record"))
    failures.extend(_registry_failures(doc, "the Phase-5 run"))
    # Every permutation p is read at K's B, never at a B the record states (2026-12-07).
    B = config.B
    failures.extend(phase5_exploratory(doc, B=B)[2])
    failures.extend(summary_tests_failures(doc, B=B))
    failures.extend(permutation_p_failures(doc, B=B))
    failures.extend(readings_not_run_failures(doc))
    failures.extend(carrying_reading_failures(doc, config=config))
    failures.extend(eggs_left_out_failures(doc))
    failures.extend(windows_left_out_failures(doc))
    failures.extend(phase5_arms_failures(doc))
    try:
        primary = doc["primary"]
        _zone_of_arm(primary)
        _phase5_arm(primary)
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        return [*failures, f"the Phase-5 record cannot be read: {unreadable!r}"]
    # The carrying reading's floor, every arm's, is the carrier's registered one:
    # carrying_reading_failures holds it (2026-12-07; until then the primary's alone, here).
    try:
        for arm in doc["arms"].values():
            _zone_of_arm(arm)
            _phase5_arm(arm)
        for event in doc["period_events"]:
            _count(event)
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        failures.append(
            f"the Phase-5 record's arms or period events cannot be read: {unreadable!r}"
        )
    return failures


def read_phase5_record(doc: Mapping[str, Any], *, config: Phase5Config) -> Phase5RecordReading:
    """Read the real Phase-5 record, refusing it unless :func:`phase5_record_failures` is empty.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"phase5"``, listing every failure.
    """
    failures = phase5_record_failures(doc, config=config)
    if failures:
        raise OutcomeInputError("phase5", failures)
    seen = doc["phase1_verdict"]
    ledger_values, arms_exploratory, _ = phase5_exploratory(doc, B=config.B)
    try:
        arms = {str(name): _phase5_arm(arm) for name, arm in doc["arms"].items()}
        for arm in doc["arms"].values():
            _zone_of_arm(arm)
        return Phase5RecordReading(
            commit=str(seen["git_commit"]),
            phase1_verdict_sha256=str(seen["sha256"]),
            zone=_zone_of_arm(doc["primary"]),
            primary=_phase5_arm(doc["primary"]),
            arms=arms,
            arms_not_run={str(k): str(v) for k, v in doc["not_run"].items()},
            period_event_ids=tuple(_count(e) for e in doc["period_events"]),
            ledger_values=ledger_values,
            arms_exploratory=arms_exploratory,
            d2_pairs_left_out=_d2_pairs_left_out(doc),
            eggs_left_out={name: _eggs_left_out(arm) for name, arm in _arm_blocks(doc).items()},
            arms_refused={str(arm): dict(why) for arm, why in doc["refused"].items()},
            windows_left_out={
                name: _windows_left_out(arm, doc) for name, arm in _arm_blocks(doc).items()
            },
            summary_tests=_summary_tests_by_arm(doc, B=config.B),
            readings_not_run={
                name: ReadingsNotRun(
                    central=arm["central"][_NOT_RUN], period=arm["period"][_NOT_RUN]
                )
                for name, arm in _arm_blocks(doc).items()
            },
        )
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        raise OutcomeInputError(
            "phase5", [f"the Phase-5 record's arms cannot be read: {unreadable!r}"]
        ) from None


# ------------------------------------------------------------ §7.8's supplementaries' record

#: §7.8's five supplementaries by ledger key, as the ledger lists them.
SUPPLEMENTARY_KEYS: Final[tuple[str, ...]] = tuple(
    item.key for item in LEDGER_ITEMS if item.category is Category.SUPPLEMENTARY
)


@dataclass(frozen=True)
class SupplementariesReading:
    """What the report reads from the supplementaries' record, once audited."""

    commit: str
    phase1_verdict_sha256: str
    #: The Phase-3 record C1's carrying rule was read from, by sha256, and what it read there.
    phase3_record_sha256: str
    carrier: str
    carrying_half: str
    #: The carrying reading's statistic as the Phase-3 record states it, beside C1's sum.
    phase3_statistic: float
    #: A1, A2 and C1, each ``None`` where the record lists it not run.
    lagged_correlation: LaggedCorrelationResult | None
    #: The Phase-5 events A1 read, in Phase 5's order; ``None`` where A1 was not run.
    lagged_event_ids: tuple[int, ...] | None
    sub_window_scan: SubWindowScanResult | None
    per_event_distribution: PerEventContributions | None
    #: Every supplementary the record did not run, with its reason.
    not_run: dict[str, str]
    #: The Phase-5 record A1's period half read its carrier from, by sha256, and that carrier;
    #: both ``None`` where the run was given no Phase-5 record.
    phase5_record_sha256: str | None
    phase5_carrier: str | None
    #: A1's period half, or why it was not run: exactly one is set.
    lagged_correlation_period: LaggedPeriodResult | None
    lagged_period_not_run: str | None


def _block(value: object, keys: Sequence[str], where: str) -> Mapping[str, Any]:
    """Return ``value`` if it is a JSON object with exactly ``keys``; raise ``ValueError`` if not."""
    if not isinstance(value, dict) or set(value) != set(keys):
        found = sorted(value) if isinstance(value, dict) else value
        raise ValueError(f"{where} is not an object of {sorted(keys)}: {found!r}")
    return value


def _real(value: object, where: str) -> float:
    number = _number(value)
    if number is None:
        raise ValueError(f"{where} {value!r} is not a finite number")
    return number


def _real_or_none(value: object, where: str) -> float | None:
    return None if value is None else _real(value, where)


def _ints(value: object, where: str) -> tuple[int, ...]:
    if not isinstance(value, list) or any(type(v) is not int for v in value):
        raise ValueError(f"{where} {value!r} is not a list of integers")
    return tuple(value)


def _ids(value: object, where: str) -> tuple[int, ...]:
    ids = _ints(value, where)
    if len(set(ids)) != len(ids):
        raise ValueError(f"{where} name an event twice: {list(ids)!r}")
    return ids


def _names(cls: type) -> list[str]:
    return [f.name for f in fields(cls)]


def _lagged_block(value: object) -> tuple[LaggedCorrelationResult, tuple[int, ...]]:
    block = _block(value, ("result", "event_ids", "n_baselines"), "lagged_correlation")
    r = _block(block["result"], _names(LaggedCorrelationResult), "lagged_correlation.result")
    summaries = []
    for i, raw in enumerate(r["summaries"]):
        s = _block(raw, _names(SummaryComparison), f"lagged_correlation.summaries[{i}]")
        summaries.append(
            SummaryComparison(
                name=str(s["name"]),
                event_mean=_real(s["event_mean"], "a summary's event mean"),
                baseline_mean=_real(s["baseline_mean"], "a summary's baseline mean"),
                difference=_real(s["difference"], "a summary's difference"),
            )
        )
    n_event, n_baseline = _count(r["n_event_windows"]), _count(r["n_baseline_windows"])
    result = LaggedCorrelationResult(
        lags_seconds=_ints(r["lags_seconds"], "the lags"),
        summaries=tuple(summaries),
        n_event_windows=n_event,
        n_baseline_windows=n_baseline,
        null_draws=None if r["null_draws"] is None else _count(r["null_draws"]),
        maximum=str(r["maximum"]),
        event_eggs_left_out=_counts(
            r["event_eggs_left_out"], n_event, "A1's event windows' eggs left out"
        ),
        baseline_eggs_left_out=_counts(
            r["baseline_eggs_left_out"], n_baseline, "A1's baseline windows' eggs left out"
        ),
        event_windows_left_out=_ids(r["event_windows_left_out"], "A1's event windows left out"),
        baseline_windows_left_out=_ids(
            r["baseline_windows_left_out"], "A1's baseline windows left out"
        ),
        events_without_baseline=_ids(r["events_without_baseline"], "A1's events with no baseline"),
    )
    event_ids = _ids(block["event_ids"], "A1's events")
    n_baselines = _count(block["n_baselines"])
    # The windows left with fewer than two eggs (amendment 2026-12-06, eighth entry): each an index
    # into the windows given, the events' two causes disjoint, and the windows read the rest.
    own, without = result.event_windows_left_out, result.events_without_baseline
    short = result.baseline_windows_left_out
    if any(not 0 <= k < len(event_ids) for k in (*own, *without)) or set(own) & set(without):
        raise ValueError(f"A1's events left out {own!r} and {without!r} are not its events'")
    if any(not 0 <= j < n_baselines for j in short):
        raise ValueError(f"A1's baselines left out {short!r} are not among its {n_baselines}")
    if len(event_ids) != n_event + len(own) + len(without):
        raise ValueError(
            f"A1 names {len(event_ids)} events and read {n_event} event windows, "
            f"{len(own)} left out by their window and {len(without)} with no baseline left"
        )
    # A baseline whose event's own window was left out leaves uncounted, with its event.
    if not n_baseline <= n_baselines - len(short) or (
        not own and n_baseline + len(short) != n_baselines
    ):
        raise ValueError(
            f"A1 names {n_baselines} baselines, read {n_baseline} and left {len(short)} out"
        )
    if without and not short:
        raise ValueError("an A1 event lost every baseline, and no baseline window is left out")
    return result, event_ids


def _phase5_read_block(value: object) -> tuple[str | None, str | None]:
    """Return the Phase-5 record's sha256 and carrier as the run read them; ``None`` twice if none."""
    if value is None:
        return None, None
    block = _block(
        value, ("carrier", "event_ids", "period_event_ids", "path", "sha256"), "phase5_record"
    )
    sha = block["sha256"]
    if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
        raise ValueError(f"the Phase-5 record read is named by no sha256: {sha!r}")
    carrier = block["carrier"]
    if carrier not in (None, "central", "period"):
        raise ValueError(f"the Phase-5 record's carrier {carrier!r} is neither rule")
    _ids(block["event_ids"], "the Phase-5 record's events")
    _ids(block["period_event_ids"], "the Phase-5 record's period-rule events")
    return sha, carrier


def _lagged_period_block(value: object) -> tuple[LaggedPeriodResult | None, str | None]:
    """Return A1's period half or why it was not run, exactly one of the two."""
    block = _block(value, ("result", "not_run"), "lagged_correlation_period")
    raw, why = block["result"], block["not_run"]
    if (raw is None) == (why is None):
        raise ValueError(
            "A1's period half is either a result or a reason it was not run, exactly one"
        )
    if raw is None:
        if not isinstance(why, str) or not why.strip():
            raise ValueError(f"A1's period half is not run with no reason: {why!r}")
        return None, why
    r = _block(raw, _names(LaggedPeriodResult), "lagged_correlation_period.result")
    summaries = []
    for i, entry in enumerate(r["summaries"]):
        s = _block(entry, _names(ShadowComparison), f"lagged_correlation_period.summaries[{i}]")
        summaries.append(
            ShadowComparison(
                name=str(s["name"]),
                event_mean=_real(s["event_mean"], "a period summary's event mean"),
                shadow_mean=_real(s["shadow_mean"], "a period summary's shadow mean"),
                difference=_real(s["difference"], "a period summary's difference"),
            )
        )
    result = LaggedPeriodResult(
        lags_seconds=_ints(r["lags_seconds"], "the period half's lags"),
        summaries=tuple(summaries),
        event_ids=_ids(r["event_ids"], "A1's period blocks' events"),
        n_blocks=_count(r["n_blocks"]),
        n_tiles=_ints(r["n_tiles"], "the period blocks' tile counts"),
        null_draws=None if r["null_draws"] is None else _count(r["null_draws"]),
        maximum=str(r["maximum"]),
        tiles_with_eggs_left_out=_count(r["tiles_with_eggs_left_out"]),
        eggs_left_out=_count(r["eggs_left_out"]),
        tiles_left_out=_count(r["tiles_left_out"]),
        positions_left_out=_count(r["positions_left_out"]),
        blocks_left_out=_ids(r["blocks_left_out"], "A1's period blocks left out"),
    )
    if not (len(result.event_ids) == len(result.n_tiles) == result.n_blocks >= 1):
        raise ValueError(
            f"A1's period half names {len(result.event_ids)} events and {len(result.n_tiles)} tile "
            f"counts for {result.n_blocks} blocks"
        )
    if any(n < 1 for n in result.n_tiles):
        raise ValueError(f"a period block holds no tile: {list(result.n_tiles)!r}")
    # What the eggs with no correlation left out (amendment 2026-12-06, eighth entry): an egg left
    # out is a tile's, a tile left out took a position, a block left out took one at least.
    tiles, positions = result.tiles_left_out, result.positions_left_out
    if (
        result.tiles_with_eggs_left_out > result.eggs_left_out
        or (result.tiles_with_eggs_left_out == 0) != (result.eggs_left_out == 0)
        or positions > tiles
        or (tiles == 0) != (positions == 0)
        or len(result.blocks_left_out) > positions
        or set(result.blocks_left_out) & set(result.event_ids)
    ):
        raise ValueError(
            f"A1's period half's counts left out are not tiles' eggs, tiles taking positions and "
            f"blocks out: {tiles} tiles, {positions} positions, {list(result.blocks_left_out)}"
        )
    return result, None


def _scan_block(value: object) -> SubWindowScanResult:
    block = _block(value, ("result", "event_ids"), "sub_window_scan")
    r = _block(block["result"], _names(SubWindowScanResult), "sub_window_scan.result")
    events = []
    for i, raw in enumerate(r["events"]):
        e = _block(raw, _names(EventScan), f"sub_window_scan.events[{i}]")
        events.append(
            EventScan(
                event_id=_ids([e["event_id"]], "a scanned event")[0],
                maximum=_real(e["maximum"], "an event's maximum"),
                offset_seconds=_count(e["offset_seconds"]),
                baseline_maxima=tuple(
                    _real(v, "a baseline's maximum") for v in e["baseline_maxima"]
                ),
            )
        )
    given = _ids(block["event_ids"], "A2's events")
    left_out = _ids(r["events_left_out"], "the events left out")
    scanned = [e.event_id for e in events]
    if sorted([*scanned, *left_out]) != sorted(given):
        raise ValueError("A2's scanned and left-out events are not the events it was given, once")
    return SubWindowScanResult(
        events=tuple(events),
        events_left_out=left_out,
        n_baselines_left_out=_count(r["n_baselines_left_out"]),
        **{
            name: _real_or_none(r[name], f"sub_window_scan.{name}")
            for name in (
                "event_mean_maximum",
                "matched_baseline_mean_maximum",
                "difference",
                "baseline_maximum_sd",
                "standardised_difference",
            )
        },
    )


def _per_event_block(value: object) -> PerEventContributions:
    block = _block(value, ("result",), "per_event_distribution")
    r = _block(block["result"], _names(PerEventContributions), "per_event_distribution.result")
    event_ids = _ids(r["event_ids"], "C1's events")
    contributions = tuple(_real(v, "a contribution") for v in r["contributions"])
    if len(event_ids) != len(contributions) or not event_ids:
        raise ValueError(f"C1 names {len(event_ids)} events and {len(contributions)} contributions")
    return PerEventContributions(
        reading=str(r["reading"]),
        event_ids=event_ids,
        contributions=contributions,
        statistic=_real(r["statistic"], "C1's statistic"),
    )


def _parse_supplementaries(doc: Mapping[str, Any]) -> SupplementariesReading:
    """Parse the record's fields the report reads; any field missing or malformed raises."""
    not_run = doc["not_run"]
    if not isinstance(not_run, dict) or not all(
        isinstance(why, str) and why.strip() for why in not_run.values()
    ):
        raise ValueError(f"not_run is not each supplementary with its reason: {not_run!r}")
    ran = {key for key in SUPPLEMENTARY_KEYS if key in doc}
    if ran & set(not_run) or ran | set(not_run) != set(SUPPLEMENTARY_KEYS):
        raise ValueError(
            f"each of §7.8's supplementaries is run or not run, once: ran {sorted(ran)}, not run "
            f"{sorted(not_run)}"
        )
    unreadable = ran - {"lagged_correlation", "sub_window_scan", "per_event_distribution"}
    if unreadable:
        raise ValueError(f"no reader here for {sorted(unreadable)}, which the record ran")
    phase3 = _block(
        doc["phase3_record"],
        ("carrier", "carrying_half", "period_event_ids", "statistic", "path", "sha256"),
        "phase3_record",
    )
    if not isinstance(phase3["sha256"], str) or not _SHA256.fullmatch(phase3["sha256"]):
        raise ValueError(f"the Phase-3 record read is named by no sha256: {phase3['sha256']!r}")
    lagged = None if "lagged_correlation" in not_run else _lagged_block(doc["lagged_correlation"])
    phase5_sha, phase5_carrier = _phase5_read_block(doc["phase5_record"])
    period, period_not_run = _lagged_period_block(doc["lagged_correlation_period"])
    if period is not None and phase5_sha is None:
        raise ValueError("A1's period half ran, but the run read no Phase-5 record")
    seen = doc.get("phase1_verdict") or {}
    return SupplementariesReading(
        commit=str(seen.get("git_commit")),
        phase1_verdict_sha256=str(seen.get("sha256")),
        phase3_record_sha256=phase3["sha256"],
        carrier=str(phase3["carrier"]),
        carrying_half=str(phase3["carrying_half"]),
        phase3_statistic=_real(phase3["statistic"], "the Phase-3 record's statistic"),
        lagged_correlation=None if lagged is None else lagged[0],
        lagged_event_ids=None if lagged is None else lagged[1],
        sub_window_scan=(
            None if "sub_window_scan" in not_run else _scan_block(doc["sub_window_scan"])
        ),
        per_event_distribution=(
            None
            if "per_event_distribution" in not_run
            else _per_event_block(doc["per_event_distribution"])
        ),
        not_run={str(k): str(v) for k, v in not_run.items()},
        phase5_record_sha256=phase5_sha,
        phase5_carrier=phase5_carrier,
        lagged_correlation_period=period,
        lagged_period_not_run=period_not_run,
    )


def supplementaries_record_failures(
    doc: Mapping[str, Any], *, config: Phase3Config, phase5_config: Phase5Config
) -> list[str]:
    """Return every reason the report cannot read ``doc`` as the real supplementaries' run.

    - it is a **real run**, released by a Phase-1 verdict it names by commit and sha256, and
      names the cleaning of each archive it read by its record's sha256
      (:func:`cleaning_named_failures`, 2026-12-06);
    - its **provenance** is a record's, with no exploratory reason;
    - its **configurations** are ``config`` and ``phase5_config``, K's registered values read
      through each phase's ``from_registered``, compared exactly;
    - its **span** is the main set, and its **registry** the pinned snapshot, as Phase 3's;
    - its **form** is this version's: every supplementary run or listed not run with a reason,
      once, each run one's result readable;
    - A1, where run, drew **§6.7's count** of null draws a window, K's, in each half.

    Its ties to the other inputs are :func:`supplementaries_tie_failures`'.
    """
    failures = _real_run_failures(doc, "the supplementaries record")
    provenance = doc.get("provenance")
    if not isinstance(provenance, dict):
        failures.append("the supplementaries record carries no provenance")
    elif provenance.get("exploratory_reason") is not None:
        failures.append(
            f"the supplementaries run is exploratory: {provenance.get('exploratory_reason')!r}"
        )
    if not _json_equal(doc.get("config"), asdict(config)):
        failures.append("the supplementaries record's Phase-3 configuration is not K's")
    if not _json_equal(doc.get("phase5_config"), asdict(phase5_config)):
        failures.append("the supplementaries record's Phase-5 configuration is not K's")
    failures.extend(_span_failures(doc, "the supplementaries record"))
    failures.extend(_registry_failures(doc, "the supplementaries run"))
    if doc.get("schema_version") != SUPPLEMENTARIES_SCHEMA_VERSION:
        failures.append(
            f"the supplementaries record is of form {doc.get('schema_version')!r}, not "
            f"{SUPPLEMENTARIES_SCHEMA_VERSION}"
        )
    try:
        parsed = _parse_supplementaries(doc)
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        failures.append(f"the supplementaries record cannot be read: {unreadable!r}")
        return failures
    lagged = parsed.lagged_correlation
    if lagged is not None and lagged.null_draws != phase5_config.null_draws:
        failures.append(
            f"A1 drew {lagged.null_draws} null draws a window, not §6.7's {phase5_config.null_draws}"
        )
    period = parsed.lagged_correlation_period
    if period is not None and period.null_draws != phase5_config.null_draws:
        failures.append(
            f"A1's period half drew {period.null_draws} null draws a tile, not §6.7's "
            f"{phase5_config.null_draws}"
        )
    return failures


def read_supplementaries_record(
    doc: Mapping[str, Any], *, config: Phase3Config, phase5_config: Phase5Config
) -> SupplementariesReading:
    """Read the real supplementaries' record, refusing it unless its audit is empty.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"supplementaries"``, listing every failure
        (:func:`supplementaries_record_failures`).
    """
    failures = supplementaries_record_failures(doc, config=config, phase5_config=phase5_config)
    if failures:
        raise OutcomeInputError("supplementaries", failures)
    return _parse_supplementaries(doc)


def supplementaries_tie_failures(
    reading: SupplementariesReading,
    *,
    phase3_sha256: str,
    phase3_carrier: str,
    phase3_carrying_half: str | None,
    phase5_event_ids: Sequence[int],
    phase5_sha256: str,
    phase5_carrier: str | None,
    phase5_period_event_ids: Sequence[int],
) -> list[str]:
    """Return why the supplementaries' record is not tied to the Phase-3 and Phase-5 records given.

    - C1's carrying rule was read from **the Phase-3 record given here**, by its sha256, and is
      the rule and half that record states (``phase3_carrying_half`` is ``None`` where its period
      rule has no event, and is then not compared); C1 decomposes that reading;
    - A1 read **the Phase-5 record's events**, in its order: Phase 5's matches on the same span,
      registry and stream, so its windows are the ones the reported Phase 5 read;
    - A1's period half read its carrier from **the Phase-5 record given here**, by its sha256,
      and that record's carrier. A run that read no Phase-5 record is refused: the outcome reads
      one, so a period half recorded not run for want of it would skip a reading the record given
      here may carry (the review of 2026-12-05; the job requires the record, so only a hand-run
      driver reaches this);
    - A1's period half **ran only where Phase 5's period reading carried**: one run when the
      central reading carried is refused; one not run when the period reading carried is read with
      the reason the record states (the record's form requires one,
      :func:`supplementaries_record_failures`);
    - where it ran, its blocks are **the Phase-5 record's period-rule events**, in block order.

    ``phase5_carrier`` is ``None`` where neither of Phase 5's readings ran (amendment 2026-12-07,
    second entry): no reading carried, so a period half that ran is refused as above.
    """
    failures = []
    if reading.phase3_record_sha256 != phase3_sha256:
        failures.append(
            f"the supplementaries run read the Phase-3 record {reading.phase3_record_sha256}, not "
            f"the one given ({phase3_sha256})"
        )
    if reading.carrier != phase3_carrier or (
        phase3_carrying_half is not None and reading.carrying_half != phase3_carrying_half
    ):
        failures.append(
            f"the supplementaries run read the {reading.carrier} rule's {reading.carrying_half} "
            f"half as carrying; the Phase-3 record's are {phase3_carrier} and "
            f"{phase3_carrying_half}"
        )
    c1 = reading.per_event_distribution
    expected = (
        "central rule"
        if reading.carrier == "central"
        else f"period rule, {reading.carrying_half} half"
    )
    if c1 is not None and c1.reading != expected:
        failures.append(f"C1 decomposed the {c1.reading!r} reading, not the carrying {expected!r}")
    if reading.lagged_event_ids is not None and reading.lagged_event_ids != tuple(phase5_event_ids):
        failures.append(
            "A1 read other events than the Phase-5 record's: its matches on the same span, "
            "registry and stream would be Phase 5's"
        )
    if reading.phase5_record_sha256 is None:
        failures.append(
            "the supplementaries run read no Phase-5 record, so A1's period half did not follow "
            f"the carrier of the one given ({phase5_sha256}, {phase5_carrier})"
        )
    elif reading.phase5_record_sha256 != phase5_sha256 or reading.phase5_carrier != phase5_carrier:
        failures.append(
            f"A1's period half read the {reading.phase5_carrier} carrier from the Phase-5 record "
            f"{reading.phase5_record_sha256}, not the {phase5_carrier} carrier of the one given "
            f"({phase5_sha256})"
        )
    period = reading.lagged_correlation_period
    if period is not None and phase5_carrier != "period":
        failures.append(
            f"A1's period half ran, but Phase 5's {phase5_carrier} reading carried: it runs only "
            "where the period reading carries (docs/preregistration_design_notes.md 2026-12-05, "
            "item 1)"
        )
    # Its blocks are the Phase-5 record's period-rule events less those it left out, in order
    # (amendment 2026-12-06, eighth entry).
    if period is not None and (
        not set(period.blocks_left_out) <= set(phase5_period_event_ids)
        or period.event_ids
        != tuple(e for e in phase5_period_event_ids if e not in set(period.blocks_left_out))
    ):
        failures.append(
            "A1's period half read other blocks than the Phase-5 record's period-rule events"
        )
    return failures


def supplementaries_report(reading: SupplementariesReading | None) -> dict[str, Any]:
    """Return §7.8's supplementaries as the report states them, none of them deciding anything.

    C1's ranked contributions are the figure's data; the carrying reading's statistic as the
    Phase-3 record states it is stated beside their sum.
    """
    if reading is None:
        return {
            "given": False,
            "not_run": dict.fromkeys(SUPPLEMENTARY_KEYS, NOT_RUN_SUPPLEMENTARIES),
        }
    out: dict[str, Any] = {
        "given": True,
        "decides": SUPPLEMENTARIES_DECIDE_NOTHING,
        "carrying_rule": {"rule": reading.carrier, "half": reading.carrying_half},
        "not_run": dict(reading.not_run),
    }
    if reading.lagged_correlation is not None:
        out["lagged_correlation"] = _plain(asdict(reading.lagged_correlation))
    # A1's period half, beside its central half: the reading Phase 5's carrier decided, and why it
    # was not run where it was not.
    out["lagged_correlation_period"] = {
        "phase5_carrier": reading.phase5_carrier,
        "result": (
            None
            if reading.lagged_correlation_period is None
            else _plain(asdict(reading.lagged_correlation_period))
        ),
        "not_run": reading.lagged_period_not_run,
    }
    if reading.sub_window_scan is not None:
        out["sub_window_scan"] = _plain(asdict(reading.sub_window_scan))
    if reading.per_event_distribution is not None:
        out["per_event_distribution"] = {
            **_plain(asdict(reading.per_event_distribution)),
            "phase3_statistic": reading.phase3_statistic,
        }
    return out


def _supplementaries_of(
    inputs: MainSetInputs, phase3: Phase3RecordReading, phase5: Phase5RecordReading
) -> SupplementariesReading | None:
    """Read and tie the supplementaries' record given, or ``None`` where none is.

    Its ties are to the Phase-3 and Phase-5 records given, and to Phase 3's era decision
    (:func:`era_tie_failures`): its rebuilds of their §4.5 matches take the one they took.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"supplementaries"``, if the record's audit or its ties to the Phase-3 and
        Phase-5 records given find anything.
    """
    if inputs.supplementaries is None:
        return None
    reading = read_supplementaries_record(
        inputs.supplementaries.document,
        config=Phase3Config.from_registered(inputs.registered),
        phase5_config=Phase5Config.from_registered(inputs.registered),
    )
    events = inputs.phase5.document.get("events")
    try:
        phase5_events = _ints(events, "the Phase-5 record's events")
    except ValueError as unreadable:
        raise OutcomeInputError("supplementaries", [str(unreadable)]) from None
    tied = era_tie_failures(
        inputs.phase3.document.get("era_check"),
        inputs.supplementaries.document.get("era_check"),
        "the supplementaries' record",
    )
    tied += supplementaries_tie_failures(
        reading,
        phase3_sha256=inputs.phase3.sha256,
        phase3_carrier=phase3.carrier,
        phase3_carrying_half=phase3.period.carrying_half,
        phase5_event_ids=phase5_events,
        phase5_sha256=inputs.phase5.sha256,
        phase5_carrier=phase5.primary.carrier,
        phase5_period_event_ids=phase5.period_event_ids,
    )
    if tied:
        raise OutcomeInputError("supplementaries", tied)
    return reading


#: What the supplementaries decide: nothing (§7.8's heading; §12.1).
SUPPLEMENTARIES_DECIDE_NOTHING: Final[str] = (
    "Nothing: §7.8's supplementaries are 'all exploratory; descriptive; do not gate any §7.4 "
    "outcome', each a §12.1 ledger entry with no p (amendment 2026-11-28, sixth entry)."
)


# ------------------------------------------------------------------ §6.9's battery record

#: Why §7.7's overlay is not applied where it is owed and no battery record is given.
NOT_RUN_BATTERY: Final[str] = (
    "Not run: no battery record was given (scripts/study1_battery_run.py, which runs §6.9's "
    "primary tests on the main set). §7.7's attribution is owed on this base outcome and is not "
    "applied: no battery verdict is read or assumed, and the base outcome is reported unattributed."
)
#: Why §7.7's overlay is not applied to a result that is not a Phase-3 or Phase-5 rejection.
NOT_APPLICABLE_BATTERY: Final[str] = (
    "§7.7 applies the battery as a modifier only where the base outcome holds a Phase-3 or Phase-5 "
    "rejection, Outcomes 1, 4, 6, 8 and 12. This result is not one of them (a §7.5 routing, a "
    "refusal, Outcome 7 by the triggered gate, or an outcome with no rejection), so the battery "
    "attributes nothing to it."
)


@dataclass(frozen=True)
class BatteryEntry:
    """One primary test's entry as the battery record states it.

    Its verdict at each level it was read at, or why it was demoted
    (:func:`gcpsig.alternatives.battery_run.primary_entries`).
    """

    section: str
    #: The verdict at each level, by the key the record writes it under; ``None`` where demoted.
    verdicts: dict[str, Coordinate] | None
    #: Why it carries no verdict (§9.4's power, or §10's failed dataset); ``None`` where it does.
    demoted: str | None
    #: Whether a failed auxiliary dataset demoted it (§10's auxiliary-data bullet), so that it has
    #: no reading at all, whatever K did: read from the record's ``inputs.auxiliary_failures`` by
    #: :func:`gcpsig.alternatives.auxiliary.demotions`, never from the reason's words.
    no_reading: bool


@dataclass(frozen=True, eq=False)
class BatteryRecordReading:
    """What the report reads from the battery's archive run (``scripts/study1_battery_run.py``)."""

    commit: str
    phase1_verdict_sha256: str
    #: Test A's carrying reading, which §6.9.1–§6.9.4 stratified (amendment 2026-11-26, second
    #: entry), and its half.
    carrier: str
    carrying_half: str
    #: The Phase-3 record the run read that reading from, by sha256.
    phase3_record_sha256: str
    #: The Phase-5 record whose carrying reading §6.9.9 read, by sha256, and that reading:
    #: ``None`` where neither of Phase 5's readings ran, and §6.9.9 had no reading
    #: (:data:`gcpsig.alternatives.battery_run.NO_PHASE5_READING`, amendment 2026-12-10, second
    #: entry).
    phase5_record_sha256: str
    phase5_carrier: str | None
    #: §6.9.1–§6.9.4's entries, by the name :class:`~gcpsig.alternatives.attribution.
    #: BatteryVerdicts` reads each under.
    primary: dict[str, BatteryEntry]
    #: §6.9.9's verdict, ``demoted`` with its reason where it carries none.
    mask_family: MaskFamily
    mask_family_demoted: str | None
    #: The record's own entries, as written, which the report states beside the attribution.
    primary_entries: Mapping[str, Any]
    mask_family_entry: Mapping[str, Any]
    #: The locked auxiliary datasets the run records failed, each with its failure, by manifest key
    #: (``inputs.auxiliary_failures``, §10).
    auxiliary_failures: dict[str, str]
    #: §6.9.5's results by scheme, both of
    #: :data:`~gcpsig.alternatives.battery_run.DAY_OF_WEEK_SCHEMES`; ``None`` where the run
    #: refused it, with the reason it states.
    day_of_week: dict[str, DayOfWeekResult] | None
    day_of_week_refused: str | None
    #: §6.9.6's result; ``None`` where the run refused it, with the reason it states.
    spectral_band: SpectralBandResult | None
    spectral_band_refused: str | None

    @property
    def left_out(self) -> dict[str, str]:
        """Each primary test the run left out, by section, with the reason its record states.

        §6.9.1–§6.9.4 left without a verdict (K's demotion, a failed auxiliary dataset, both) and
        §6.9.9 read demoted (those and "not evaluable"), in section order: each a §12.1 entry, as a
        demoted test is (the owner's decision of 2026-12-06).
        """
        out = {e.section: e.demoted for e in self.primary.values() if e.demoted is not None}
        if self.mask_family_demoted is not None:
            out[br.MASK_SECTION] = self.mask_family_demoted
        return dict(sorted(out.items()))


def _reason(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where} is demoted with no reason: {value!r}")
    return value


def _battery_entry(test: str, raw: object, *, no_reading: bool) -> BatteryEntry:
    """Parse one of §6.9.1–§6.9.4's entries: exactly one of its verdicts and its demotion.

    ``no_reading`` is whether a dataset the record records failed demotes it (§10); a record that
    gives such a test a verdict anyway is refused by :func:`_demotion_failures`.
    """
    section = br.SECTIONS[test]
    if not isinstance(raw, dict) or raw.get("section") != section:
        raise ValueError(f"the record's {test} entry is not {section}'s: {raw!r}")
    verdicts, demoted = raw.get("verdicts"), raw.get("demoted")
    if (verdicts is None) is (demoted is None):
        raise ValueError(f"{section} carries a verdict or the reason it has none, exactly one")
    if verdicts is None:
        return BatteryEntry(section, None, _reason(demoted, section), no_reading)
    if not isinstance(verdicts, dict) or not verdicts:
        raise ValueError(f"{section}'s verdicts {verdicts!r} are not an object by level")
    read = {str(level): Coordinate(value) for level, value in verdicts.items()}
    if {Coordinate.DEMOTED, Coordinate.NO_READING} & set(read.values()):
        raise ValueError(f"{section} reads demoted beside a verdict and no reason")
    return BatteryEntry(section, read, None, no_reading)


def _auxiliary_failures(doc: Mapping[str, Any]) -> dict[str, str]:
    """Return the datasets the record records failed, each with its failure (§10).

    A dataset that is not one of the battery's locked datasets is refused where the failures are
    read (:func:`gcpsig.alternatives.auxiliary.demotions`, in :func:`_parse_battery`).

    Raises
    ------
    ValueError
        If they are not a failure by dataset.
    """
    failed = doc["inputs"]["auxiliary_failures"]
    if not isinstance(failed, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in failed.items()
    ):
        raise ValueError(f"the battery record's auxiliary failures {failed!r} are not by dataset")
    return dict(failed)


def _exploratory(
    doc: Mapping[str, Any], section: str, result_keys: tuple[str, ...]
) -> tuple[Mapping[str, Any] | None, str | None]:
    """Return §6.9.5's or §6.9.6's entry: its result's fields, or the reason the run refused it."""
    raw = doc["exploratory"][section]
    if not isinstance(raw, dict) or raw.get("reading") != br.EXPLORATORY_READING:
        raise ValueError(f"the record's {section} is not read on {br.EXPLORATORY_READING!r}")
    refused = raw["refused"]
    if refused is not None:
        if set(raw) != {"reading", "refused"}:
            raise ValueError(f"{section} is refused and carries a result: {sorted(raw)}")
        return None, _reason(refused, section)
    if not set(result_keys) <= set(raw):
        raise ValueError(f"{section} carries neither its result nor why it has none")
    return raw, None


def _figure(value: object, where: str) -> float | None:
    """Return a statistic the record states: a finite number, or ``None`` where it was undefined."""
    if value is None:
        return None
    number = _number(value)
    if number is None:
        raise ValueError(f"{where} is {value!r}: not a finite number")
    return number


def _day_of_week_result(scheme: str, raw: object) -> DayOfWeekResult:
    """One scheme's §6.9.5 result, as the record wrote it (``dataclasses.asdict``)."""
    if not isinstance(raw, dict) or raw.get("scheme") != scheme:
        raise ValueError(f"§6.9.5's {scheme} entry is not that scheme's: {raw!r}")
    strata = raw["strata"]
    if not isinstance(strata, list):
        raise ValueError(f"§6.9.5's {scheme} strata are not a list: {strata!r}")
    effects = tuple(StratumEffect(**s) for s in strata)
    for effect in effects:
        # Each stratum's MMD² is a §12.1 statistic (the owner's decision of 2026-12-06).
        _figure(effect.mmd_squared, f"§6.9.5 {scheme} {effect.name} stratum")
    return DayOfWeekResult(
        scheme=scheme,
        strata=effects,
        weekday_mmd_squared=_figure(raw["weekday_mmd_squared"], f"§6.9.5 {scheme} weekday"),
        weekend_mmd_squared=_figure(raw["weekend_mmd_squared"], f"§6.9.5 {scheme} weekend"),
        weekday_weekend_difference=_figure(
            raw["weekday_weekend_difference"], f"§6.9.5 {scheme} contrast"
        ),
        n_baseline_windows=int(raw["n_baseline_windows"]),
        config_echo=dict(raw["config_echo"]),
    )


def _spectral_band_result(raw: object) -> SpectralBandResult:
    """§6.9.6's result, as the record wrote it (``dataclasses.asdict``)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("bands"), list):
        raise ValueError(f"§6.9.6's result carries no bands: {raw!r}")
    bands = tuple(BandComparison(**b) for b in raw["bands"])
    for band in bands:
        _figure(band.share_difference, f"§6.9.6's {band.name} band share difference")
    return SpectralBandResult(
        bands=bands,
        n_event_windows=int(raw["n_event_windows"]),
        n_baseline_windows=int(raw["n_baseline_windows"]),
        config_echo=dict(raw["config_echo"]),
    )


def _parse_battery(doc: Mapping[str, Any]) -> BatteryRecordReading:
    """Parse the record's fields the report reads; any field missing or malformed raises."""
    reading = _block(doc["reading"], ("carrier", "carrying_half"), "reading")
    carrier, half = reading["carrier"], reading["carrying_half"]
    if carrier not in ("central", "period") or half not in ("keep", "flip"):
        raise ValueError(f"the battery read the {carrier!r} rule's {half!r} half: not a reading")
    phase3 = _block(doc["phase3_record"], ("carrier", "carrying_half", "path", "sha256"), "phase3")
    if (phase3["carrier"], phase3["carrying_half"]) != (carrier, half):
        raise ValueError(
            f"the battery stratified the {carrier} rule's {half} half, and states it read the "
            f"{phase3['carrier']} rule's {phase3['carrying_half']} half from the Phase-3 record"
        )
    phase5 = _block(doc["phase5_record"], ("carrier", "path", "sha256"), "phase5_record")
    for name, sha in (("Phase-3", phase3["sha256"]), ("Phase-5", phase5["sha256"])):
        if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
            raise ValueError(f"the {name} record read is named by no sha256: {sha!r}")
    # None where neither of Phase 5's readings ran: §6.9.9 has no reading, and §6.9.1–§6.9.4 are
    # read as usual (the owner's decision of 2026-12-10 on round 3's I1, amendment 2026-12-10,
    # second entry). Its entry is held to it by _demotion_failures, and the carrier to Phase 5's own
    # record by battery_tie_failures.
    if phase5["carrier"] not in (None, "central", "period"):
        raise ValueError(
            f"the Phase-5 record's carrier {phase5['carrier']!r} is neither rule nor none"
        )
    primary = doc["primary"]
    if not isinstance(primary, dict) or set(primary) != set(br.SECTIONS):
        raise ValueError(f"the primary entries are not §6.9.1 to §6.9.4's, once each: {primary!r}")
    # §10's two bullets read apart (the owner's decision of 2026-12-08, round 2's K1): which tests
    # a failed dataset left with no reading, from the record's own inputs.
    failed = _auxiliary_failures(doc)
    without_reading = aux.demotions(failed)
    mask = doc["mask_family"]
    if not isinstance(mask, dict) or mask.get("section") != br.MASK_SECTION:
        raise ValueError(f"the mask-family entry is not {br.MASK_SECTION}'s: {mask!r}")
    verdict = MaskFamily(mask["verdict"])
    mask_demoted = mask.get("demoted")
    if (verdict is MaskFamily.DEMOTED) is (mask_demoted is None):
        raise ValueError(f"{br.MASK_SECTION} reads demoted exactly when it gives the reason")
    # The pairs §6.9.9's windows left out for an egg of zero variance, a count wherever a window
    # was read and None where the egg-host file failed and none was (amendment 2026-12-06, eighth
    # entry).
    read_windows = "result" in mask or mask.get("n_events") is not None
    pairs_left_out = mask["pairs_left_out"]
    if (pairs_left_out is None) is read_windows or (
        pairs_left_out is not None and _count(pairs_left_out) != pairs_left_out
    ):
        raise ValueError(
            f"{br.MASK_SECTION}'s pairs left out {pairs_left_out!r} are not a count of the windows "
            "it read"
        )
    exploratory = doc["exploratory"]
    if not isinstance(exploratory, dict) or set(exploratory) != {"§6.9.5", "§6.9.6"}:
        raise ValueError(f"the exploratory entries are not §6.9.5's and §6.9.6's: {exploratory!r}")
    dow_raw, dow_refused = _exploratory(doc, "§6.9.5", ("schemes",))
    day_of_week: dict[str, DayOfWeekResult] | None = None
    if dow_raw is not None:
        schemes = dow_raw["schemes"]
        # The record is written with its keys sorted (battery_run.write_battery_record), so the
        # schemes are matched as a set and read in §6.9.5's order.
        if not isinstance(schemes, dict) or set(schemes) != set(br.DAY_OF_WEEK_SCHEMES):
            raise ValueError(
                f"§6.9.5's schemes are not {br.DAY_OF_WEEK_SCHEMES}, once each: {schemes!r}"
            )
        day_of_week = {
            name: _day_of_week_result(name, schemes[name]) for name in br.DAY_OF_WEEK_SCHEMES
        }
    band_raw, band_refused = _exploratory(doc, "§6.9.6", ("result",))
    # Audited by _released_on, which owns the refusal of a record naming none.
    seen = doc.get("phase1_verdict") or {}
    return BatteryRecordReading(
        commit=str(seen.get("git_commit")),
        phase1_verdict_sha256=str(seen.get("sha256")),
        carrier=str(carrier),
        carrying_half=str(half),
        phase3_record_sha256=phase3["sha256"],
        phase5_record_sha256=phase5["sha256"],
        phase5_carrier=None if phase5["carrier"] is None else str(phase5["carrier"]),
        primary={
            test: _battery_entry(
                test, primary[test], no_reading=br.SECTIONS[test] in without_reading
            )
            for test in br.SECTIONS
        },
        mask_family=verdict,
        mask_family_demoted=None if mask_demoted is None else _reason(mask_demoted, "§6.9.9"),
        primary_entries=primary,
        mask_family_entry=mask,
        auxiliary_failures=failed,
        day_of_week=day_of_week,
        day_of_week_refused=dow_refused,
        spectral_band=None if band_raw is None else _spectral_band_result(band_raw["result"]),
        spectral_band_refused=band_refused,
    )


def battery_verdicts(reading: BatteryRecordReading, level: float) -> BatteryVerdicts:
    """Return the record's verdicts as §7.7's rules read them at ``level``.

    Each of §6.9.1–§6.9.4 its verdict at ``level``, or where it carries none, ``no_reading`` if a
    failed auxiliary dataset demoted it and ``demoted`` otherwise (K's demotion on power): §10's
    two bullets, which §7.7's rules read apart (:class:`~gcpsig.alternatives.attribution.
    Coordinate`; the owner's decision of 2026-12-08 on round 2's K1). §6.9.9's as the record states
    it, at α, the one level a base Outcome 8 reads it at.

    Raises
    ------
    KeyError
        If an entry carries no verdict at ``level``.
    ValueError
        If §6.9.4 reads underpowered (:class:`~gcpsig.alternatives.attribution.BatteryVerdicts`).
    """
    key = str(level)

    def coordinate(entry: BatteryEntry) -> Coordinate:
        if entry.verdicts is not None:
            return entry.verdicts[key]
        return Coordinate.NO_READING if entry.no_reading else Coordinate.DEMOTED

    return BatteryVerdicts(
        device_family=coordinate(reading.primary["device_family"]),
        population_density=coordinate(reading.primary["population_density"]),
        event_category=coordinate(reading.primary["event_category"]),
        timing_archive=coordinate(reading.primary["timing_archive"]),
        mask_family=reading.mask_family,
    )


def battery_record_failures(doc: Mapping[str, Any], *, registered: RegisteredValues) -> list[str]:
    """Return every reason the report cannot read ``doc`` as the real battery run; empty is a pass.

    - it is a **real run**, released by a Phase-1 verdict it names by commit and sha256, and
      names the cleaning of each archive it read by its record's sha256
      (:func:`cleaning_named_failures`, 2026-12-06);
    - its **provenance** is a record's, with no exploratory reason;
    - its **form** is this version's (:data:`gcpsig.alternatives.battery_run.SCHEMA_VERSION`, its
      control id), and its entries parse: each of §6.9.1–§6.9.4 a verdict by level or the reason
      it has none, §6.9.9 a verdict, ``demoted`` with its reason; §6.9.5 and §6.9.6 each its
      result (§6.9.5's under both schemes, each a finite statistic or none, each stratum's MMD²
      too) or the reason the run refused it, which §12.1's ledger reads; §6.9.5's as the ledger
      reads it, each scheme with its own strata and one contrast
      (:func:`gcpsig.supervised.ledger.day_of_week_failures`), so a record the ledger would refuse
      is refused here as the battery's;
    - its **span** is the main set, and its **registry** the pinned snapshot, as Phase 3's;
    - it read **K's values**: its echo is K's c and §9.4's four battery keys
      (:func:`gcpsig.alternatives.battery_run.registered_echo`), compared exactly;
    - each verdict is carried at **K's levels**, α and α/4 where K adopted the fallback
      (:func:`~gcpsig.alternatives.battery_run.entry_levels`), is the record's own evaluation's
      verdict there, and reads as §7.7's rules take it
      (:class:`~gcpsig.alternatives.attribution.BatteryVerdicts`: §6.9.4 never underpowered);
    - a test carries **no verdict exactly where it was demoted**, with the reason the record's
      writer gives (:func:`~gcpsig.alternatives.battery_run.demotion_reason`,
      :func:`~gcpsig.alternatives.battery_run.mask_demotion_reason`) re-derived from what the
      record holds: K's surviving tests (§9.4) and the auxiliary datasets it records failed (§10),
      and for §6.9.9 its Phase-5 carrier, none where neither of Phase 5's readings ran
      (amendment 2026-12-10, second entry). Rule 4 leaves a demoted test out, so a demotion with no
      recorded cause could steer the attribution;
    - §6.9.2's **residual block**, where §6.9.2 carries a verdict, is its evaluation's, its β̂ the
      slope its entry states, and its numbers finite where its reading is estimable
      (:func:`residual_record_failures`): a substantial residual routes an Outcome-9 attribution to
      §7.5 (§7.7, amendment 2026-12-06, ninth entry).

    Its ties to the Phase-3 and Phase-5 records are :func:`battery_tie_failures`', and its commit
    and import tie :func:`commit_failures`'.
    """
    failures = _real_run_failures(doc, "the battery record")
    provenance = doc.get("provenance")
    if not isinstance(provenance, dict):
        failures.append("the battery record carries no provenance")
    elif provenance.get("exploratory_reason") is not None:
        failures.append(f"the battery run is exploratory: {provenance.get('exploratory_reason')!r}")
    form = (doc.get("schema_version"), doc.get("control_id"))
    if form != (br.SCHEMA_VERSION, br.CONTROL_ID):
        failures.append(
            f"the battery record is of form {form!r}, not ({br.SCHEMA_VERSION}, {br.CONTROL_ID!r})"
        )
    failures.extend(_span_failures(doc, "the battery record"))
    failures.extend(_registry_failures(doc, "the battery run"))
    if not _json_equal(doc.get("registered"), br.registered_echo(registered)):
        failures.append("the battery record's echo of K is not K's registered values")
    try:
        reading = _parse_battery(doc)
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        return [*failures, f"the battery record cannot be read: {unreadable!r}"]
    if reading.day_of_week is not None:
        failures.extend(day_of_week_failures(reading.day_of_week))
    battery = registered.battery
    levels = br.entry_levels(fallback_adopted=battery.fallback_adopted)
    off_levels = sorted(
        e.section
        for e in reading.primary.values()
        if e.verdicts is not None and sorted(e.verdicts) != sorted(levels)
    )
    if off_levels:
        failures.append(f"{off_levels} are not read at K's levels {list(levels)}")
    else:
        for level in levels:
            try:
                battery_verdicts(reading, float(level))
            except ValueError as refused:
                failures.append(f"the battery's verdicts at {level} cannot be read: {refused}")
    evaluation = doc.get("evaluation")
    evaluated = evaluation.get("levels") if isinstance(evaluation, dict) else None
    for test, entry in reading.primary.items():
        for level, coordinate in (entry.verdicts or {}).items():
            at = evaluated.get(level) if isinstance(evaluated, dict) else None
            if not isinstance(at, dict) or at.get(test) != coordinate.value:
                failures.append(
                    f"{entry.section} reads {coordinate.value} at {level}; the record's evaluation "
                    f"{'reads ' + repr(at.get(test)) if isinstance(at, dict) else 'reads none'}"
                )
    failures.extend(_demotion_failures(reading, battery.surviving_tests))
    failures.extend(residual_record_failures(doc, reading))
    return failures


def _demotion_failures(reading: BatteryRecordReading, surviving_tests: Sequence[str]) -> list[str]:
    """Return where a test's demotion is not the one the record's own inputs give.

    The record's failed datasets are read, and refused where they cannot be, by
    :func:`_parse_battery` (:func:`_auxiliary_failures`). §6.9.9's reasons are re-derived from
    them and from the record's Phase-5 carrier too: a record that ran §6.9.9 beside a Phase 5 with
    no carrier, or wrote "no reading" beside one that carried, is refused (amendment 2026-12-10,
    second entry).
    """
    failed = reading.auxiliary_failures
    demoted = aux.demotions(failed)
    failures = []
    for entry in reading.primary.values():
        owed = br.demotion_reason(entry.section, surviving_tests=surviving_tests, auxiliary=demoted)
        if entry.demoted != owed:
            failures.append(
                f"{entry.section} reads demoted {entry.demoted!r}; K's surviving tests and the "
                f"record's failed datasets give {owed!r}"
            )
    undefined = reading.mask_family_entry.get("undefined")
    owed = br.mask_demotion_reason(
        surviving_tests=surviving_tests,
        auxiliary=br.mask_auxiliary(failed),
        undefined=undefined is not None,
        phase5_carrier=reading.phase5_carrier,
    )
    if reading.mask_family_demoted != owed:
        failures.append(
            f"{br.MASK_SECTION} reads demoted {reading.mask_family_demoted!r}; K's surviving tests, "
            f"the record's failed datasets, its Phase-5 carrier and its statistic give {owed!r}"
        )
    return failures


#: The numbers §7.7's residual block states where its reading is estimable, each a finite number
#: (:func:`gcpsig.alternatives.population_density.residual_entry`); the fraction's are finite where
#: the fraction is defined.
_RESIDUAL_NUMBERS: Final[tuple[str, ...]] = (
    "x_min",
    "x_bar",
    "delta_bar",
    "beta",
    "intercept",
    "residual",
    "residual_se",
)
_FRACTION_NUMBERS: Final[tuple[str, ...]] = ("fraction", "fraction_se")
#: The residual's readings that rest on a fit: every one of §7.7's but ``not_estimable``.
_ESTIMABLE_READINGS: Final[frozenset[str]] = frozenset(
    r.value for r in at.Residual if r is not at.Residual.NOT_ESTIMABLE
)


def _canonical(value: object) -> str:
    """``value`` as canonical JSON: two are equal exactly where type and value are, NaN with NaN."""
    return json.dumps(value, sort_keys=True)


def _residual_number_failures(block: Mapping[str, Any]) -> list[str]:
    """Return where an estimable residual block states a number that is not a finite one.

    The residual's numbers, its interval's two ends and its unit count always; the fraction's,
    with its interval, where it is defined; and the fraction is undefined exactly where Δ̄ is
    zero, the one case §7.7 leaves it undefined.
    """
    bad = [name for name in _RESIDUAL_NUMBERS if _number(block.get(name)) is None]
    if type(block.get("n")) is not int:
        bad.append("n")
    if _interval(block.get("residual_interval")) is None:
        bad.append("residual_interval")
    defined = block.get("fraction_undefined") is None
    if defined:
        bad.extend(name for name in _FRACTION_NUMBERS if _number(block.get(name)) is None)
        if _interval(block.get("fraction_interval")) is None:
            bad.append("fraction_interval")
    failures = []
    if bad:
        failures.append(
            f"§6.9.2's residual reads {block.get('reading')!r} and states {bad} as no finite number"
        )
    delta_bar = _number(block.get("delta_bar"))
    if delta_bar is not None and defined is (delta_bar == 0.0):
        failures.append(
            f"§6.9.2's residual states the fraction {'defined' if defined else 'undefined'} where "
            f"Δ̄ = {delta_bar!r}: it is undefined exactly where Δ̄ is zero (§7.7)"
        )
    return failures


def residual_record_failures(doc: Mapping[str, Any], reading: BatteryRecordReading) -> list[str]:
    """Return why §6.9.2's residual block cannot be read as the record's own; empty is a pass.

    §7.7's residual and fraction (amendment 2026-12-06, fifth entry) are written beside §6.9.2's
    verdict (``primary.population_density.residual``,
    :func:`gcpsig.alternatives.battery_run.primary_entries`) from the record's own evaluation
    (``evaluation.population_residual``, :func:`gcpsig.alternatives.battery_eval.evaluate_central`).
    For an Outcome-9 attribution the residual's reading decides where the result is reported: a
    substantial residual makes it a §7.5 mixed pattern (§7.7, ninth entry). So, where §6.9.2
    carries a verdict (a demoted entry carries no block, and no Outcome-9 attribution reads one):

    - the entry's block is the **evaluation's**, compared exactly (as canonical JSON, so a NaN is
      compared as written);
    - it is a **block** (the record's form since its version 2);
    - its β̂ is **the slope §6.9.2's entry states** (``statistic``, the evaluation's
      ``population_slope``), compared exactly on either carrying reading: the two read one fit, so
      both are ``None`` exactly where the fit has no interval. Until the record's version 4
      (2026-12-07) a period-carried evaluation stated no slope
      (:func:`gcpsig.alternatives.battery_eval.evaluate_period`), its entry's ``statistic`` was
      ``None``, and this check was skipped there;
    - where its reading is **estimable**, its numbers are finite
      (:func:`_residual_number_failures`).

    Whether the reading is the one its interval and Δ̄ give is
    :func:`gcpsig.alternatives.attribution.attributable_fraction`'s check, made where the reading
    is read: for an Outcome-9 attribution (:func:`residual_fraction_report`).

    References
    ----------
    - ``docs/pre_registration.md`` §7.7, "Estimability, the residual and the fraction"; §6.9.2,
      Reporting.
    - ``docs/amendments.md`` 2026-12-06, fifth, seventh and ninth entries.
    """
    if reading.primary["population_density"].verdicts is None:
        return []
    written = reading.primary_entries["population_density"]
    block = written.get("residual")
    evaluation = doc.get("evaluation")
    evaluated = evaluation.get("population_residual") if isinstance(evaluation, dict) else None
    failures = []
    if _canonical(block) != _canonical(evaluated):
        failures.append(
            "§6.9.2's entry states a residual block other than its evaluation's population_residual"
        )
    if not isinstance(block, dict):
        return [*failures, f"§6.9.2's entry carries no residual block: {block!r}"]
    statistic = written.get("statistic")
    if _canonical(block.get("beta")) != _canonical(statistic):
        failures.append(
            f"§6.9.2's residual reads β̂ = {block.get('beta')!r}; its entry states the slope "
            f"{statistic!r}, and the two read one fit"
        )
    if block.get("reading") in _ESTIMABLE_READINGS:
        failures.extend(_residual_number_failures(block))
    return failures


def read_battery_record(
    doc: Mapping[str, Any], *, registered: RegisteredValues
) -> BatteryRecordReading:
    """Read the real battery record, refusing it unless :func:`battery_record_failures` is empty.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"battery"``, listing every failure.
    """
    failures = battery_record_failures(doc, registered=registered)
    if failures:
        raise OutcomeInputError("battery", failures)
    return _parse_battery(doc)


def battery_tie_failures(
    reading: BatteryRecordReading,
    *,
    phase3_sha256: str,
    phase3_carrier: str,
    phase3_carrying_half: str | None,
    phase5_sha256: str,
    phase5_carrier: str | None,
) -> list[str]:
    """Return why the battery record is not tied to the Phase-3 and Phase-5 records given.

    - the run read **the Phase-3 record given here**, by its sha256, and stratified its carrying
      rule and half (``phase3_carrying_half`` is ``None`` where its period rule has no event, and
      is then not compared): §6.9.1–§6.9.4 stratify Test A's carrying reading (amendment
      2026-11-26, second entry);
    - §6.9.9 read **the Phase-5 record given here**, by its sha256, on its carrying reading
      (§6.9.9, "The magnitude statistic"), the record's carrier being that record's. Where neither
      of Phase 5's readings ran nothing carries (``phase5_carrier`` ``None``; amendment
      2026-12-07, second entry): the battery record then names no carrier either, its §6.9.9
      having no reading (amendment 2026-12-10, second entry; its entry is held to that by
      :func:`battery_record_failures`), and §6.9.1–§6.9.4 are read as usual. A record that names
      a carrier beside a Phase 5 not run is refused, and so is one that names none beside a Phase
      5 that carried. Until 2026-12-10 the record's reader refused a carrier ``None`` before this
      tie was reached, so this case was described here and unreachable (round 3, I1).
    """
    failures = []
    if reading.phase3_record_sha256 != phase3_sha256:
        failures.append(
            f"the battery run read the Phase-3 record {reading.phase3_record_sha256}, not the one "
            f"given ({phase3_sha256})"
        )
    if reading.carrier != phase3_carrier or (
        phase3_carrying_half is not None and reading.carrying_half != phase3_carrying_half
    ):
        failures.append(
            f"the battery stratified the {reading.carrier} rule's {reading.carrying_half} half; "
            f"the Phase-3 record's carrying reading is {phase3_carrier}, {phase3_carrying_half}"
        )
    if reading.phase5_record_sha256 != phase5_sha256:
        failures.append(
            f"§6.9.9 read the Phase-5 record {reading.phase5_record_sha256}, not the one given "
            f"({phase5_sha256})"
        )
    if reading.phase5_carrier != phase5_carrier:
        failures.append(
            f"§6.9.9 read Phase 5's {reading.phase5_carrier} reading; the Phase-5 record's "
            f"{phase5_carrier} reading carried"
        )
    return failures


def auxiliary_manifest_at_r(blobs_at_r: Mapping[str, str]) -> dict[str, str | None]:
    """Return R's auxiliary manifest, read only where this checkout's file is R's blob.

    The file is ``configs/auxiliary_manifest.yaml``, and R's blob is ``blobs_at_r``'s. The manifest is "committed at R … never after" (:mod:`gcpsig.alternatives.auxiliary`); a run
    may be handed any manifest (``--auxiliary-manifest``), so the frozen hashes it checked against
    are R's only where they are this file's at R.

    Raises
    ------
    ValueError
        If the file cannot be read, is not R's blob, or is not a manifest
        (:func:`gcpsig.alternatives.auxiliary.read_manifest`).
    """
    rel = aux.MANIFEST_REL.as_posix()
    path = aux.DEFAULT_MANIFEST_PATH
    try:
        data = path.read_bytes()
    except OSError as unread:
        raise ValueError(f"R's auxiliary manifest {rel} cannot be read: {unread!r}") from unread
    if blobs_at_r.get(rel) != git_blob_sha(data):
        raise ValueError(f"{path} is not {rel} at R")
    return aux.read_manifest(path)


def battery_manifest_failures(
    doc: Mapping[str, Any],
    manifest: Mapping[str, str | None],
    *,
    surviving_tests: Sequence[str],
) -> list[str]:
    """Return why the battery record's §10 integrity checks were not R's; empty when they were.

    Round 8, S4. The run checks each locked dataset against the manifest it is handed and records
    each check (``inputs.auxiliary``: the file, its SHA-256, the SHA-256 frozen, how it failed);
    the demotions :func:`battery_record_failures` re-derives follow from those checks, so they are
    §10's only where the checks were against R's manifest (``manifest``,
    :func:`auxiliary_manifest_at_r`). Each held to the run's own rule
    (``scripts/study1_battery_run.py``):

    - the egg-host file and the raster are always checked, and the three coding files all or none
      (:func:`gcpsig.alternatives.battery_run.coding_refusal`, at R's frozen coding);
    - each check's frozen SHA-256 is R's, and a check that passed read R's bytes
      (:func:`gcpsig.alternatives.auxiliary.check`);
    - a check that failed is among the record's ``auxiliary_failures``, and a coding left out where
      R froze none is too ("is not frozen at R, and none was given").
    """
    inputs = doc.get("inputs")
    checked = inputs.get("auxiliary") if isinstance(inputs, dict) else None
    failed = inputs.get("auxiliary_failures") if isinstance(inputs, dict) else None
    if not isinstance(checked, dict) or not isinstance(failed, dict):
        return ["the battery record's integrity checks cannot be read"]
    failures = []
    strangers = sorted(str(name) for name in set(checked) - set(aux.DATASETS))
    if strangers:
        failures.append(f"the battery record checks {strangers}, which are not §11's datasets")
    unchecked = [name for name in ("egghosts", "raster") if name not in checked]
    if unchecked:
        failures.append(f"the battery record does not check {unchecked}")
    coding = ("event_category", "event_category_first", "event_category_second")
    refusal = br.coding_refusal(
        [name in checked for name in coding],
        frozen=manifest["event_category"] is not None,
        surviving_tests=surviving_tests,
    )
    if refusal is not None:
        failures.append(f"against R's manifest the battery run is refused: {refusal}")
    if not any(name in checked for name in coding) and manifest["event_category"] is None:
        if "event_category" not in failed:
            failures.append("R froze no coding and none was read, and §6.9.3 is not demoted for it")
    for name in sorted(set(checked) & set(aux.DATASETS)):
        entry = checked[name]
        if not isinstance(entry, dict):
            failures.append(f"the battery record's check of {name} cannot be read")
        elif entry.get("frozen") != manifest[name]:
            failures.append(
                f"the battery run checked {name} against {entry.get('frozen')!r}; R's manifest "
                f"freezes {manifest[name]!r}"
            )
        elif entry.get("failure") is None and (
            manifest[name] is None or entry.get("sha256") != manifest[name]
        ):
            failures.append(f"the battery record passes {name}, whose SHA-256 is not R's")
        elif entry.get("failure") is not None and name not in failed:
            failures.append(f"{name} failed its check, and the record's failures leave it out")
    return failures


def _battery_of(
    inputs: MainSetInputs, phase3: Phase3RecordReading, phase5: Phase5RecordReading
) -> BatteryRecordReading | None:
    """Read and tie the battery record given, or ``None`` where none is.

    Its ties are to the Phase-3 and Phase-5 records given, to Phase 3's era decision
    (:func:`era_tie_failures`): its rebuilds of their §4.5 matches take the one they took, and to
    R's auxiliary manifest (:func:`battery_manifest_failures`): its §10 checks were R's.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"battery"``, if the record's audit or its ties find anything.
    """
    if inputs.battery is None:
        return None
    reading = read_battery_record(inputs.battery.document, registered=inputs.registered)
    tied = era_tie_failures(
        inputs.phase3.document.get("era_check"),
        inputs.battery.document.get("era_check"),
        "the battery record",
    )
    tied += battery_tie_failures(
        reading,
        phase3_sha256=inputs.phase3.sha256,
        phase3_carrier=phase3.carrier,
        phase3_carrying_half=phase3.period.carrying_half,
        phase5_sha256=inputs.phase5.sha256,
        phase5_carrier=phase5.primary.carrier,
    )
    try:
        manifest = auxiliary_manifest_at_r(inputs.blobs_at_r)
    except ValueError as unread:
        tied.append(f"the battery record's integrity checks cannot be held to R's: {unread}")
    else:
        tied += battery_manifest_failures(
            inputs.battery.document,
            manifest,
            surviving_tests=inputs.registered.battery.surviving_tests,
        )
    if tied:
        raise OutcomeInputError("battery", tied)
    return reading


def attributed_outcome_standing(
    reported: ReportedOutcome,
    battery: BatteryRecordReading | None,
    registered: RegisteredValues,
    lock_in: LockInDemotions,
) -> AttributedStanding | None:
    """Return the standing of the outcome §7.7's rules 1 to 3 attribute, or ``None`` if none does.

    The attribution is :func:`battery_attribution_report`'s: §7.7's rules applied to the base
    outcome and the battery record's verdicts at the base outcome's level, where the overlay is
    owed and a record is given. Where rule 1, 2 or 3 names Outcome 10, 9 or 7, its standing is the
    lock-in gate's for that number joined with every demotion of the base outcome
    (:func:`gcpsig.supervised.outcome.attributed_standing`, fork B). ``None`` where no overlay is
    owed or no record given, and where rule 4 retains the base outcome, or rule 5 or §6.9.9's
    routing names none. The report states it (``battery_attribution.attributed_standing``) and the
    §12.1 ledger reads it (:func:`gcpsig.supervised.ledger.assemble_ledger`'s ``attributed``), so
    the two read one standing.
    """
    base = reported.base
    if battery is None or not base.battery_overlay_applies or base.outcome is None:
        return None
    level = per_test_alpha(base.outcome, fallback_adopted=registered.battery.fallback_adopted)
    attribution = attribute(base.outcome, battery_verdicts(battery, level))
    if attribution.rule in (1, 2, 3) and attribution.outcome is not None:
        return attributed_standing(int(attribution.outcome), reported, lock_in)
    return None


#: The §7.5 label of the result a substantial residual makes (§7.7, amendment 2026-12-06, ninth
#: entry: "The result is then a §7.5 mixed pattern and not Outcome 9").
RESIDUAL_SECTION_7_5_LABEL: Final[str] = "mixed patterns"
#: What the basis of an Outcome-9 attribution a substantial residual routes to §7.5 adds.
RESIDUAL_ROUTING_BASIS: Final[str] = (
    "; a substantial residual: a §7.5 mixed pattern, not Outcome 9 (§7.7, amendment 2026-12-06, "
    "ninth entry)"
)
#: How Outcome 9 is stated beside the §7.5 result a substantial residual makes.
OUTCOME_BESIDE_SECTION_7_5: Final[str] = (
    "Outcome 9's reading, stated beside the §7.5 result with its own standing, as §7.5 states a "
    "demoted reading: §7.7 rule 2 matched (§6.9.2 and §6.9.3 consistent), and the substantial "
    "residual makes the result a §7.5 mixed pattern, so Outcome 9 is not the reported outcome "
    "(§7.7, amendment 2026-12-06, ninth entry). Its standing is the attributed standing: the "
    "lock-in gate's standing for Outcome 9 joined with the base outcome's demotions "
    "(attributed_standing; the owner's decision of 2026-12-06, fork B)."
)
#: Stated beside an estimable residual and fraction (§7.7).
FRACTION_DECIDES_NOTHING: Final[str] = (
    "The attributable fraction is reported in either case and decides nothing; only the "
    "residual's reading routes, and only a substantial residual does (§7.7, amendment 2026-12-06, "
    "fifth entry)."
)


def _sign(value: float) -> str:
    return "positive" if value > 0.0 else "negative" if value < 0.0 else "zero"


def residual_fraction_report(
    attribution: Attribution, block: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Return §7.7's residual and attributable fraction as the report states them for ``attribution``.

    ``block`` is §6.9.2's residual as the battery record's §6.9.2 entry writes it
    (``primary.population_density.residual``), audited by :func:`residual_record_failures`. It is
    read by :func:`gcpsig.alternatives.attribution.attributable_fraction`, the one reader: for an
    attribution other than Outcome 9, not estimable with its reason
    (:data:`~gcpsig.alternatives.attribution.FRACTION_NOT_ESTIMABLE`), whatever the block holds; for
    Outcome 9, the block's reading re-derived from its interval and Δ̄, with the residual r, its
    standard error and interval, its sign, and the fraction with its standard error and interval,
    or undefined with the reason where Δ̄ is zero. ``report`` is what §7.7 has the report state:
    :data:`~gcpsig.alternatives.attribution.REPORT_NO_RESIDUAL_SHOWN`,
    :data:`~gcpsig.alternatives.attribution.REPORT_OPPOSITE_SIGN` (r stated with its sign), or,
    for a substantial residual, :data:`~gcpsig.alternatives.attribution.SECTION_7_5_RESIDUAL`,
    which ``section_7_5`` carries too and :func:`residual_routing` routes. The fraction decides
    nothing (:data:`FRACTION_DECIDES_NOTHING`).

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"battery"``, for an Outcome-9 attribution, if the record gives no
        estimable residual (rule 2 reads §6.9.2 consistent, so its fit has one), or its reading is
        not the one its interval and Δ̄ give.

    References
    ----------
    - ``docs/pre_registration.md`` §7.7, "Estimability, the residual and the fraction"; §6.9.2,
      Reporting.
    - ``docs/amendments.md`` 2026-12-06, fifth, seventh and ninth entries.
    """
    try:
        read = at.attributable_fraction(attribution, block)
    except ValueError as refused:
        raise OutcomeInputError("battery", [f"§7.7's residual cannot be read: {refused}"]) from None
    if not read["estimable"]:
        return {
            "estimable": False,
            "reading": read["reading"],
            "why": read["why"],
            "section_7_5": None,
            "report": None,
            "decides": None,
            "residual": None,
            "fraction": None,
        }
    numbers = read["residual"]
    r = float(numbers["residual"])
    undefined = numbers["fraction_undefined"]
    return {
        "estimable": True,
        "reading": read["reading"],
        "why": None,
        "section_7_5": read["section_7_5"],
        "report": read["report"],
        "decides": FRACTION_DECIDES_NOTHING,
        "radius_km": numbers["radius_km"],
        "confidence": numbers["confidence"],
        "n": numbers["n"],
        "delta_bar": numbers["delta_bar"],
        "residual": {
            "estimate": r,
            "se": numbers["residual_se"],
            "interval": list(numbers["residual_interval"]),
            "sign": _sign(r),
        },
        "fraction": {
            "estimate": None if undefined is not None else numbers["fraction"],
            "se": None if undefined is not None else numbers["fraction_se"],
            "interval": None if undefined is not None else list(numbers["fraction_interval"]),
            "undefined": undefined,
        },
    }


def residual_routing(attribution: Attribution, fraction: Mapping[str, Any]) -> Attribution:
    """Return the attribution as §7.7 reports it once its residual is read.

    A substantial residual (``fraction["section_7_5"]`` set by :func:`residual_fraction_report`,
    which only an Outcome-9 attribution's can be) makes the result a §7.5 mixed pattern and not
    Outcome 9 (§7.7, amendment 2026-12-06, ninth entry). It is routed as every other §7.5 result
    of the attribution is (rule 5, §6.9.9's magnitude tier, a battery that engaged nothing): the
    attribution names no outcome and carries what the §7.5 report states
    (:data:`~gcpsig.alternatives.attribution.SECTION_7_5_RESIDUAL`). Its rule and mechanism stay:
    the mechanism is present, but partial. Outcome 9's reading is stated beside it by
    :func:`battery_attribution_report`. Any other reading leaves the attribution as it is.
    """
    if fraction["section_7_5"] is None:
        return attribution
    return replace(
        attribution,
        outcome=None,
        section_7_5=fraction["section_7_5"],
        basis=attribution.basis + RESIDUAL_ROUTING_BASIS,
    )


def battery_attribution_report(
    reported: ReportedOutcome,
    battery: BatteryRecordReading | None,
    registered: RegisteredValues,
    lock_in: LockInDemotions,
) -> dict[str, Any]:
    """Return §7.7's mechanism attribution as the report states it, with what it was read from.

    The overlay is owed exactly where the assembly says it is
    (:attr:`~gcpsig.supervised.outcome.BaseOutcomeResult.battery_overlay_applies`: a base Outcome
    1, 4, 6, 8 or 12). Where it is, and a battery record is given, §7.7's rules are applied by
    :func:`gcpsig.alternatives.attribution.attribute` to the base outcome and the record's
    verdicts at the base outcome's level (:func:`~gcpsig.alternatives.attribution.per_test_alpha`,
    with K's fallback): §6.9.1–§6.9.4 for a base Outcome 1, 4, 6 or 12, §6.9.9 alone for a base
    Outcome 8, the four then stated descriptively at α. A test the record demotes is read
    ``demoted`` where K demoted it on power and ``no_reading`` where a failed auxiliary dataset did
    (:func:`battery_verdicts`), and an underpowered one ``underpowered``: rule 4 leaves each out
    and names it (§7.7 rule 4, "Underpowered coordinates"; §10), and a signature that names a test
    with no reading is not asserted (§10's auxiliary-data bullet, "no outcome requiring it can be
    asserted"; the owner's decision of 2026-12-08 on round 2's K1). K's joint false-positive rate
    is stated beside the attribution (§7.7, "Calibration and fallback").

    Where the overlay is owed and no record is given, the attribution is reported not run, with
    :data:`NOT_RUN_BATTERY`; where it is not owed, not applicable, with
    :data:`NOT_APPLICABLE_BATTERY`. Neither guesses a verdict.

    The base outcome's §10 standing is the report's outcome's. Rule 4 retains the base outcome, so
    its standing is the outcome's standing. An outcome rules 1 to 3 attribute (10, 9 or 7) takes
    the lock-in gate's standing for its own number, read from ``lock_in`` (K's demotions file) as
    the base outcome's is, joined with every demotion of the base outcome
    (:func:`gcpsig.supervised.outcome.attributed_standing`, the owner's decision of 2026-12-06,
    fork B): ``attributed_standing`` states both components and the join, and the join is the
    outcome's standing. Rule 5, and §6.9.9's own routing of a base Outcome 8, name no outcome and
    give none.

    §7.7's residual at the least-exposed unit and attributable fraction are read from §6.9.2's
    entry under the attribution (:func:`residual_fraction_report`, ``residual_fraction``): not
    estimable for any attribution but Outcome 9. For Outcome 9, a **substantial** residual makes
    the result a §7.5 mixed pattern and not Outcome 9 (amendment 2026-12-06, ninth entry), routed
    as the attribution's other §7.5 results are (:func:`residual_routing`): ``attribution`` names
    no outcome and carries :data:`~gcpsig.alternatives.attribution.SECTION_7_5_RESIDUAL`,
    ``section_7_5_label`` is :data:`RESIDUAL_SECTION_7_5_LABEL`, and ``outcome_standing`` is
    ``None``, as for every result naming no outcome. Outcome 9's reading is stated beside it with
    its own standing, "as §7.5 states a demoted reading": ``outcome_beside`` names it, its rule and
    mechanism, its standing and the controls that demoted it, which are the attributed standing's
    (fork B), stated in full under ``attributed_standing``. A residual reading "no residual shown"
    or "opposite sign" leaves Outcome 9 the reported outcome, with the residual and fraction stated
    beside it. The fraction decides nothing.
    """
    base = reported.base
    given = battery is not None
    # The ledger reads the same predicate (battery_run_owed), so it lists the run unread exactly
    # where this states the attribution not run.
    if not battery_run_owed(reported) or base.outcome is None:
        return {
            "status": "not_applicable",
            "why": NOT_APPLICABLE_BATTERY,
            "record_given": given,
            "attribution": None,
        }
    if battery is None:
        return {
            "status": "not_run",
            "why": NOT_RUN_BATTERY,
            "record_given": False,
            "base_outcome": int(base.outcome),
            "attribution": None,
        }
    fallback = registered.battery.fallback_adopted
    level = per_test_alpha(base.outcome, fallback_adopted=fallback)
    verdicts = battery_verdicts(battery, level)
    attribution: Attribution = attribute(base.outcome, verdicts)
    # §7.7's residual and fraction, under the attribution applied (amendment 2026-12-06, fifth
    # entry); a substantial one makes an Outcome-9 attribution a §7.5 mixed pattern (ninth entry).
    fraction = residual_fraction_report(
        attribution, battery.primary_entries["population_density"].get("residual")
    )
    routed = residual_routing(attribution, fraction)
    four = {br.SECTIONS[test]: getattr(verdicts, test).value for test in br.SECTIONS}
    attributed = attributed_outcome_standing(reported, battery, registered, lock_in)
    if base.outcome is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE:
        engaged = {br.MASK_SECTION: verdicts.mask_family.value}
        at_alpha = battery_verdicts(battery, BATTERY_ALPHA)
        descriptive = {br.SECTIONS[t]: getattr(at_alpha, t).value for t in br.SECTIONS}
    else:
        engaged, descriptive = four, {}
    return {
        "status": "applied",
        "why": None,
        "record_given": True,
        "base_outcome": int(base.outcome),
        "base_standing": reported.standing.value,
        "level": level,
        "fallback_adopted": fallback,
        "joint_false_positive_rate": registered.battery.joint_false_positive_rate,
        "reading": {
            "test_a": {"carrier": battery.carrier, "carrying_half": battery.carrying_half},
            "phase5": battery.phase5_carrier,
        },
        "engaged": engaged,
        "descriptive": descriptive,
        "attribution": _plain(asdict(routed)),
        "section_7_5_label": (
            None if fraction["section_7_5"] is None else RESIDUAL_SECTION_7_5_LABEL
        ),
        "outcome_standing": (
            None
            if routed.outcome is None
            else reported.standing.value
            if routed.rule == 4
            else None
            if attributed is None
            else attributed.standing.value
        ),
        # The ninth entry: beside the §7.5 result a substantial residual makes, Outcome 9's reading
        # with its own standing, the attributed standing stated in full below.
        "outcome_beside": (
            None
            if fraction["section_7_5"] is None or attributed is None
            else {
                "outcome": attributed.outcome,
                "rule": attribution.rule,
                "mechanism": attribution.mechanism,
                "standing": attributed.standing.value,
                "demoted_by": list(attributed.demoted_by),
                "stated": OUTCOME_BESIDE_SECTION_7_5,
            }
        ),
        "attributed_standing": (
            None
            if attributed is None
            else {
                "outcome": attributed.outcome,
                "standing": attributed.standing.value,
                "demoted_by": list(attributed.demoted_by),
                "gate": _plain(asdict(attributed.gate)),
                "base": _plain(asdict(attributed.base)),
                "rule": ATTRIBUTED_STANDING_RULE,
            }
        ),
        "residual_fraction": fraction,
        "entries": {
            "primary": _plain(dict(battery.primary_entries)),
            "mask_family": _plain(dict(battery.mask_family_entry)),
        },
    }


# ------------------------------------------------------------- §6.6's day-of-year diagnostic

#: The calendar profile's row, as Phase 1's day-of-year step writes it.
_PROFILE_FIELDS: Final[frozenset[str]] = frozenset(
    {"month", "day", "mean_sq", "n_seconds", "n_days"}
)
#: How far the departure's variance ratio may sit from the one its calendar profile gives. A date's
#: mean times its seconds is that date's sum up to rounding, so the two differ by rounding alone.
_PROFILE_RATIO_TOLERANCE: Final[float] = 1e-9
#: A leap year, so that every calendar date of the profile, 29 February among them, is a date.
_A_LEAP_YEAR: Final[int] = 2000


def _whole(value: object, least: int) -> bool:
    return type(value) is int and value >= least


def _departure_failures(departure: object, unit: float, what: str) -> list[str]:
    """Why the record's departure is not its own: its figures, its intervals and its readings."""
    if not isinstance(departure, dict):
        return [f"{what} holds no departure: {departure!r:.80}"]
    failures = [
        f"{what}'s {key} is not a finite number: {departure.get(key)!r}"
        for key in ("ratio_departure", "estimate", "standard_error")
        if _number(departure.get(key)) is None
    ]
    ratio_interval = _interval(departure.get("ratio_interval"))
    interval = _interval(departure.get("interval"))
    if ratio_interval is None or interval is None:
        failures.append(f"{what}'s two intervals are not two finite numbers each")
    failures.extend(
        f"{what}'s {key} is not a count of at least {least}: {departure.get(key)!r}"
        for key, least in (
            ("window_days", 2),
            ("baseline_days", 2),
            ("window_seconds", 1),
            ("baseline_seconds", 1),
        )
        if not _whole(departure.get(key), least)
    )
    by_season = departure.get("by_season")
    if not isinstance(by_season, dict) or not all(
        season.isdigit() and _number(value) is not None for season, value in by_season.items()
    ):
        failures.append(f"{what}'s seasons are not a finite figure a year: {by_season!r:.80}")
    if failures or ratio_interval is None or interval is None:
        return failures
    r = float(departure["ratio_departure"])
    if departure["estimate"] != r / unit:
        failures.append(f"{what}'s estimate is not its ratio's departure {r} in K's unit {unit}")
    if interval != (ratio_interval[0] / unit, ratio_interval[1] / unit):
        failures.append(f"{what}'s interval is not its ratio's interval in K's unit {unit}")
    if not ratio_interval[0] <= r <= ratio_interval[1]:
        failures.append(f"{what}'s ratio interval {ratio_interval} does not hold its departure {r}")
    expected = {name: read_against(interval, tolerance) for name, tolerance in TOLERANCES.items()}
    if not _json_equal(departure.get("readings"), expected):
        failures.append(
            f"{what} reads {departure.get('readings')!r}; its interval reads {expected} at the "
            "design tolerances"
        )
    return failures


def _profile_failures(result: Mapping[str, Any], what: str) -> list[str]:
    """Why the calendar profile and the days left unreported do not account for the departure.

    The step reads every day of the main set; a day with a reported second enters both the profile
    and one side of the departure, and one without is listed unreported. So the profile's days are
    the departure's two sides', its seconds theirs, those days and the unreported ones the main
    set's, and the profile's window dates give the departure's variance ratio. Whether a day is in
    the window is fixed by its calendar date alone (29 December – 4 January in every year), so the
    profile's dates are read in a leap year.
    """
    rows, unreported = result.get("calendar_profile"), result.get("days_unreported")
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and set(row) == _PROFILE_FIELDS for row in rows
    ):
        return [f"{what}'s calendar profile is not a row a date of {sorted(_PROFILE_FIELDS)}"]
    dates: list[date] = []
    for row in rows:
        try:
            dates.append(date(_A_LEAP_YEAR, row["month"], row["day"]))
        except (TypeError, ValueError):
            return [f"{what}'s calendar profile has a row of no date: {row!r:.80}"]
        if not (
            _number(row["mean_sq"]) is not None
            and _whole(row["n_seconds"], 1)
            and _whole(row["n_days"], 1)
        ):
            return [f"{what}'s calendar profile has a row it cannot count: {row!r:.80}"]
    failures = []
    if dates != sorted(set(dates)):
        failures.append(f"{what}'s calendar profile does not hold each date once, in order")
    first, last = MAIN_SET
    try:
        if not isinstance(unreported, list):
            raise TypeError(unreported)
        days = [date.fromisoformat(day) for day in unreported]
    except (TypeError, ValueError):
        return [*failures, f"{what}'s days left unreported are not dates: {unreported!r:.80}"]
    if days != sorted(set(days)) or not all(first <= day <= last for day in days):
        failures.append(f"{what}'s days left unreported are not main-set days, each once, in order")
    held = sum(row["n_days"] for row in rows)
    if held + len(days) != (last - first).days + 1:
        failures.append(
            f"{what} accounts for {held} days held and {len(days)} unreported, not the main set's "
            f"{(last - first).days + 1}"
        )
    departure = result["departure"]
    sides = {
        side: [
            row for row, day in zip(rows, dates, strict=True) if in_new_year_window(day) is inside
        ]
        for side, inside in (("window", True), ("baseline", False))
    }
    for side, side_rows in sides.items():
        for unit in ("days", "seconds"):
            counted = sum(row[f"n_{unit}"] for row in side_rows)
            if counted != departure[f"{side}_{unit}"]:
                failures.append(
                    f"{what}'s profile holds {counted} {unit} on the {side} side, and its "
                    f"departure {departure[f'{side}_{unit}']}"
                )
    if failures:
        return failures
    variance = {
        side: sum(row["mean_sq"] * row["n_seconds"] for row in side_rows)
        / sum(row["n_seconds"] for row in side_rows)
        for side, side_rows in sides.items()
    }
    ratio = variance["window"] / variance["baseline"]
    if not abs(ratio - (1.0 + departure["ratio_departure"])) <= _PROFILE_RATIO_TOLERANCE:
        failures.append(
            f"{what}'s profile gives the variance ratio {ratio}, and its departure "
            f"{1.0 + departure['ratio_departure']}"
        )
    return failures


def day_of_year_record_failures(
    doc: Mapping[str, Any], *, registered: RegisteredValues
) -> list[str]:
    """Return why ``doc`` is not Phase 1's day-of-year record at K's unit; empty when it is.

    The record :func:`gcpsig.acquisition.phase1_run.day_of_year_diagnostic` writes: §6.6, "a
    label-free Phase-1 profile" reported beside the headline and deciding nothing (amendment
    2026-10-21, second entry), Phase 1's own step since the owner's decision of 2026-12-06
    (``docs/preregistration_design_notes.md`` fourth entry, item 1). It is read as a real run's:

    - **its own**: the step's control id, and released on a Phase-1 verdict written at the
      record's own commit, as the hold releases a run
      (:func:`gcpsig.acquisition.failure_disclosed.require_disclosed_release`);
    - **the cleaning it read**: the primary analysis's alone, named by its record's sha256
      (:func:`cleaning_named_failures`); that it is the one the Phase-1 verdict given here names is
      :func:`cleaning_release_failures`';
    - **K's unit**: its span the main set, its A_W exactly K's ``day_of_year.fixed_date_unit``, its
      construction the module's (:func:`gcpsig.acquisition.phase1_run.day_of_year_construction`),
      and what it decides, in §6.6's words;
    - **its numbers its own**: every figure finite, each side of the departure at least two days,
      its estimate and interval the variance ratio's in K's unit, its readings
      :func:`~gcpsig.acquisition.day_of_year.read_against`'s at the design tolerances; and its
      calendar profile, with the days it lists unreported, accounts for every day of the main set,
      for each side's days and seconds, and for the departure's variance ratio
      (:func:`_profile_failures`).

    Its commit, its release on the Phase-1 verdict given here and its import tie to R are
    :func:`commit_failures`', as for every run, and the composer reads those first: so a record
    naming no Phase-1 verdict, or one other than the verdict given here, is refused there, and
    this audit does not read the verdict's sha256 again (:func:`_released_on`, which the
    battery's and the supplementaries' audits call, could not fire after it).
    """
    what = "the day-of-year record"
    failures: list[str] = []
    if doc.get("control_id") != DAY_OF_YEAR_CONTROL_ID:
        failures.append(
            f"{what} is the control {doc.get('control_id')!r}'s, not {DAY_OF_YEAR_CONTROL_ID!r}"
        )
    seen = doc.get("phase1_verdict")
    if isinstance(seen, dict) and seen.get("git_commit") != doc.get("git_commit"):
        failures.append(
            f"{what} was written at {doc.get('git_commit')!r} and released on a Phase-1 verdict "
            f"written at {seen.get('git_commit')!r}; the hold releases a run at its own commit"
        )
    named = doc.get("phase1_cleaning")
    failures.extend(cleaning_named_failures(named, what))
    if isinstance(named, dict) and set(named) != {"primary"}:
        failures.append(f"{what} names the cleanings {sorted(named)}; the step reads the primary")
    result = doc.get("result")
    if not isinstance(result, dict):
        return [*failures, f"{what} holds no result"]
    failures.extend(_span_failures(result, what))
    unit = registered.day_of_year.fixed_date_unit
    if not _json_equal(result.get("fixed_date_unit"), unit):
        failures.append(
            f"{what} is in the unit {result.get('fixed_date_unit')!r}, not K's "
            f"day_of_year.fixed_date_unit {unit!r}"
        )
    if not _json_equal(result.get("construction"), day_of_year_construction()):
        failures.append(
            f"{what}'s construction is not the module's: {result.get('construction')!r}"
        )
    if result.get("decides") != DAY_OF_YEAR_DECIDES:
        failures.append(f"{what} does not state that it decides nothing, in §6.6's words")
    departure = _departure_failures(result.get("departure"), unit, what)
    failures.extend(departure or _profile_failures(result, what))
    return failures


def read_day_of_year_record(
    doc: Mapping[str, Any], *, registered: RegisteredValues
) -> dict[str, Any]:
    """Read the day-of-year record's result, refusing it unless its audit finds nothing.

    The audit is :func:`day_of_year_record_failures`.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"day_of_year"``, listing every failure.
    """
    failures = day_of_year_record_failures(doc, registered=registered)
    if failures:
        raise OutcomeInputError("day_of_year", failures)
    return dict(doc["result"])


def day_of_year_report(result: Mapping[str, Any] | None) -> dict[str, Any]:
    """§6.6's day-of-year diagnostic as the report states it beside §6.6, or why it is not run.

    The record's result without its inputs' paths (the report's ``inputs`` names the record).
    It decides nothing and enters no ledger: §6.6 reports it alongside the headline, whose
    exclusion of 29 December – 4 January is unconditional, and it is no test.
    """
    if result is None:
        return {
            "given": False,
            "status": "not_run",
            "why": NOT_RUN_DAY_OF_YEAR,
            "decides": DAY_OF_YEAR_DECIDES,
        }
    return {
        "given": True,
        "status": "reported",
        **{key: value for key, value in result.items() if key != "inputs"},
    }


# ---------------------------------------------------------------------- across the inputs


@dataclass(frozen=True)
class MainSetInputs:
    """The five run inputs, each read from its file, and what ties them to the lock."""

    phase1: InputDocument
    phase3: InputDocument
    phase4: InputDocument
    phase4_clone: InputDocument
    phase5: InputDocument
    #: The lock-in gate's demotions, read at K
    #: (:func:`gcpsig.supervised.lock_in_demotions.read_lock_in_demotions`): the outcomes it
    #: demoted, which the join reads, and the primary battery tests it demoted
    #: (:func:`lock_in_test_failures`).
    lock_in: LockInRecord
    #: K's ``configs/registered.yaml``, loaded.
    registered: RegisteredValues
    #: R in full, from the pre-registration's header.
    registration: str
    #: K, the calibration commit, or ``None`` before it is committed.
    calibration: str | None
    #: Every file's blob at R (``ls-tree -r R``), for the import tie.
    blobs_at_r: Mapping[str, str] = field(repr=False, default_factory=dict)
    #: §7.8's supplementaries' record (``scripts/study1_supplementaries_run.py``), or ``None``,
    #: when all five are listed not run with :data:`NOT_RUN_SUPPLEMENTARIES`.
    supplementaries: InputDocument | None = None
    #: §8's Phase-4 arms' verdicts (``scripts/study1_phase4_arms.py``), at most one an arm; an arm
    #: with none is listed not run with :data:`NOT_RUN_PHASE4_ARM`.
    phase4_arms: tuple[InputDocument, ...] = ()
    #: §8's refusal records of Phase-4 arms (the same script), at most one an arm and none for an arm
    #: whose verdict is given; each such arm is listed refused, with its window and reason.
    phase4_arm_refusals: tuple[InputDocument, ...] = ()
    #: §6.9's battery record (``scripts/study1_battery_run.py``), or ``None``, when §7.7's
    #: attribution is reported not run where it is owed (:data:`NOT_RUN_BATTERY`).
    battery: InputDocument | None = None
    #: §6.6's day-of-year diagnostic's record (Phase 1's day-of-year step,
    #: ``scripts/study1_phase1_run.py day-of-year``), or ``None``, when it is reported not run
    #: (:data:`NOT_RUN_DAY_OF_YEAR`).
    day_of_year: InputDocument | None = None
    #: The repository R, K and the freeze commit F are commits of, which git reads F's difference
    #: from K in (:func:`run_commit_failures`); ``None``, this one, as
    #: :func:`gcpsig.audit.post_lock_freeze.commit_chain_failures` reads it by default.
    repo: Path | None = None


def run_commit_failures(
    commit: object, *, registration: str, calibration: str | None, repo: Path | None = None
) -> list[str]:
    """Return why ``commit`` is not one the main set's runs may name; empty when it is.

    The runs name R, or K where K exists, or the **freeze commit F**: a full commit hash whose only
    difference from K is §7.8-D2's era freeze (:data:`~gcpsig.audit.post_lock_freeze.
    ERA_FREEZE_REL`, added or modified). D2 commits the freeze as a file "before Phase 1 computes
    any statistic of a trial value", and amendment 2026-12-05 (second entry) keeps it in the
    repository, so the headline runs at F; by the owner's decision of 2026-12-06 (seventh entry,
    ``docs/preregistration_design_notes.md``) F is read through the era check's own chain rule,
    :func:`~gcpsig.audit.post_lock_freeze.commit_chain_failures` with K as the earlier commit, and
    everything else stays strict. So a commit that is not a full hash (a prefix, a branch or
    ``HEAD``, which git would resolve) is refused before git reads it, as is F where no K exists:
    F is read against K.

    ``repo`` is where git reads F against K (by default this repository).
    """
    if commit == registration or (calibration is not None and commit == calibration):
        return []
    named = f"the inputs ran at {commit!r}, which is neither R {registration} nor K {calibration}"
    if calibration is None:
        return [f"{named}, and no K exists to read a freeze commit against"]
    if not isinstance(commit, str) or _COMMIT.fullmatch(commit) is None:
        return [f"{named}, nor a full commit hash"]
    chain = commit_chain_failures(calibration, commit, repo)
    if chain:
        return [
            f"{named}, nor the freeze commit F on K, differing from it by {ERA_FREEZE_REL} "
            f"alone: {'; '.join(chain)}"
        ]
    return []


def _released_runs(inputs: MainSetInputs) -> tuple[str, ...]:
    """Return the inputs a Phase-1 hold released, by name.

    Phases 3, 4 and 5, and the supplementaries', the battery's and §6.6's day-of-year diagnostic's
    records where given (Phase 1's day-of-year step is held as Phases 3–5 are, 2026-12-06). Phase 4's
    verdict has named the Phase-1 verdict its fit was released on since 2026-12-06
    (:func:`gcpsig.controls.phase4_run.write_run_verdict`); until then its release was held only
    at the fit, and the composer could not tie it to the Phase-1 verdict given here. Its clone's
    run and §8's arms are not released by a hold: the clone's run takes no Phase-1 verdict, and an
    arm's fit is held to the primary fit's, whose verdict the arm is tied to by sha256.
    """
    return (
        "phase3",
        "phase4",
        "phase5",
        *(("supplementaries",) if inputs.supplementaries else ()),
        *(("battery",) if inputs.battery else ()),
        *(("day_of_year",) if inputs.day_of_year else ()),
    )


def _commits(inputs: MainSetInputs) -> dict[str, object]:
    """Each input's commit: as its verdict names it, or as its hold was released at."""

    def released(doc: Mapping[str, Any]) -> object:
        seen = doc.get("phase1_verdict")
        return seen.get("git_commit") if isinstance(seen, dict) else None

    commits = {
        "phase1": inputs.phase1.document.get("git_commit"),
        "phase3": released(inputs.phase3.document),
        "phase4": inputs.phase4.document.get("git_commit"),
        "phase4_clone": inputs.phase4_clone.document.get("git_commit"),
        "phase5": released(inputs.phase5.document),
    }
    if inputs.supplementaries is not None:
        commits["supplementaries"] = released(inputs.supplementaries.document)
    if inputs.battery is not None:
        commits["battery"] = released(inputs.battery.document)
    if inputs.day_of_year is not None:
        # Its own commit, which its reader holds to the commit its hold was released at.
        commits["day_of_year"] = inputs.day_of_year.document.get("git_commit")
    for name, doc in _phase4_arm_documents(inputs):
        commits[name] = doc.document.get("git_commit")
    return commits


def _phase4_arm_key(doc: InputDocument, index: int, *, kind: str = "phase4_arm") -> str:
    """Return an arm verdict's or refusal record's input name: by its arm, or its place."""
    result = doc.document.get("result")
    arm = result.get("arm") if isinstance(result, dict) else None
    return f"{kind}:{arm}" if isinstance(arm, str) else f"{kind}:#{index}"


def _phase4_arm_documents(inputs: MainSetInputs) -> list[tuple[str, InputDocument]]:
    """§8's Phase-4 arms' verdicts and refusal records, each by its name among the inputs."""
    return [
        *((_phase4_arm_key(doc, i), doc) for i, doc in enumerate(inputs.phase4_arms)),
        *(
            (_phase4_arm_key(doc, i, kind="phase4_arm_refusal"), doc)
            for i, doc in enumerate(inputs.phase4_arm_refusals)
        ),
    ]


def commit_failures(inputs: MainSetInputs) -> list[str]:
    """Return why the inputs are not one run's at R, K or F, tied to R; empty when they are.

    - every input names **one commit**, and it is R, or K where K exists (K differs from R in its
      two files alone, which the freeze check holds), or the freeze commit F, which differs from K
      by §7.8-D2's era freeze alone (:func:`run_commit_failures`; the owner's decision of
      2026-12-06, seventh entry); §8's Phase-4 arms' verdicts and refusal records name it as Phase
      4's does;
    - Phases 3, 4 and 5, and the supplementaries, the battery and the day-of-year diagnostic where
      given, were released on **the Phase-1 verdict given here**, by its sha256 (:func:`_released_runs`), and read **the
      cleanings it names**, by arm (:func:`cleaning_release_failures`, 2026-12-06);
    - every input's **import manifest** is clean and R's (:func:`import_tie_failures`).
    """
    failures: list[str] = []
    commits = _commits(inputs)
    if len(set(map(str, commits.values()))) != 1:
        failures.append(f"the inputs do not name one commit: {commits}")
    else:
        failures.extend(
            run_commit_failures(
                next(iter(commits.values())),
                registration=inputs.registration,
                calibration=inputs.calibration,
                repo=inputs.repo,
            )
        )
    for name in _released_runs(inputs):
        doc = getattr(inputs, name).document
        seen = doc.get("phase1_verdict")
        sha = seen.get("sha256") if isinstance(seen, dict) else None
        if sha != inputs.phase1.sha256:
            failures.append(
                f"{name} was released on the Phase-1 verdict {sha!r}, not the one given "
                f"({inputs.phase1.sha256})"
            )
    failures.extend(cleaning_release_failures(inputs))
    manifests = {
        "phase1": _manifest_of(inputs.phase1.document, in_provenance=False),
        "phase3": _manifest_of(inputs.phase3.document, in_provenance=True),
        "phase4": _manifest_of(inputs.phase4.document, in_provenance=False),
        "phase4_clone": _manifest_of(inputs.phase4_clone.document, in_provenance=False),
        "phase5": _manifest_of(inputs.phase5.document, in_provenance=True),
    }
    if inputs.supplementaries is not None:
        manifests["supplementaries"] = _manifest_of(
            inputs.supplementaries.document, in_provenance=True
        )
    if inputs.battery is not None:
        manifests["battery"] = _manifest_of(inputs.battery.document, in_provenance=True)
    if inputs.day_of_year is not None:
        manifests["day_of_year"] = _manifest_of(inputs.day_of_year.document, in_provenance=False)
    for name, doc in _phase4_arm_documents(inputs):
        manifests[name] = _manifest_of(doc.document, in_provenance=False)
    for name, manifest in manifests.items():
        failures.extend(import_tie_failures(name, manifest, inputs.blobs_at_r))
    return failures


def cleaning_release_failures(inputs: MainSetInputs) -> list[str]:
    """Return why the released runs did not read the cleanings the Phase-1 verdict names.

    Empty when they did. Each run a hold released (:func:`_released_runs`) records the cleanings it
    read, by arm and by each record's sha256 (``phase1_cleaning``, 2026-12-06), and each must be
    the one the Phase-1 verdict given here names for that arm
    (:data:`gcpsig.acquisition.phase1_run.RELEASED_CLEANING_KEYS`): the primary analysis's, the
    cleaning §11's checks read, and §8's error-list arm's where a run read one. So Phases 3, 4 and
    5, and the supplementaries and the battery where given, read one cleaning a list, the one Phase
    1 named, and not merely each a valid one: two runs naming different cleanings cannot both name
    the verdict's. Each driver checks the same before its first read
    (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`); this holds the records to it.
    A record naming no cleaning is refused by its own reader (:func:`cleaning_named_failures`).
    """
    result = inputs.phase1.document.get("result")
    given = result.get("inputs") if isinstance(result, dict) else None
    names = given if isinstance(given, dict) else {}
    failures: list[str] = []
    for name in _released_runs(inputs):
        named = getattr(inputs, name).document.get("phase1_cleaning")
        if not isinstance(named, dict):
            continue  # its reader refuses it
        for arm, seen in sorted(named.items()):
            if arm not in RELEASED_CLEANING_KEYS or not isinstance(seen, dict):
                continue  # its reader refuses the first; the second is an arm not read
            expected = names.get(RELEASED_CLEANING_KEYS[arm])
            if seen.get("record_sha256") != expected:
                failures.append(
                    f"{name} read the {arm} cleaning {seen.get('record_sha256')!r}, and the "
                    f"Phase-1 verdict given names {expected!r}"
                )
    return failures


def lock_in_test_failures(lock_in: LockInRecord, *, surviving_tests: Sequence[str]) -> list[str]:
    """Return why K's demotions file and K's registered values disagree on a battery test.

    Empty when they agree. K holds §10's battery-test demotions twice: the lock-in gate's typed
    record in K's demotions file (``LockInVerdict.demoted_tests``, with the gate keys and one reason
    a key, :mod:`gcpsig.supervised.lock_in_demotions`), and ``battery.surviving_tests`` in
    ``configs/registered.yaml``, from §9.4's battery verdict. The gate refuses lock-in unless the
    two are complements over the five primary tests (the aggregator's survivors check), so a test
    one of them demotes and the other keeps says the two files given are not one K's:

    - the file's demotions are of the gate's form
      (:func:`~gcpsig.supervised.lock_in_demotions.battery_demotions_problem`);
    - a test the file demotes is not among K's surviving tests;
    - a test K's surviving tests leave out is one the file demotes.

    The battery record's demotions by K (``battery_run.K_DEMOTED``) are held to the same surviving
    tests by its own audit (:func:`battery_record_failures`), so a record whose demotions by K are
    not the file's is refused through one of the two: a test the file demotes that the record reads
    engaged, or one the record reads demoted by K that the file does not demote.
    """
    problem = battery_demotions_problem(lock_in.demoted_tests, lock_in.demoted_test_reasons)
    if problem is not None:
        return [f"K's demotions file's battery-test demotions are not the gate's form: {problem}"]
    failures: list[str] = []
    for section in BATTERY_PRIMARY_TESTS:
        keys = lock_in.demoted_tests.get(section)
        kept = section in surviving_tests
        if keys is not None and kept:
            failures.append(
                f"K's demotions file demotes {section} by {list(keys)} "
                f"({list(lock_in.demoted_test_reasons[section])}), while K's registered.yaml keeps "
                "it among the battery's surviving tests"
            )
        elif keys is None and not kept:
            failures.append(
                f"K's registered.yaml leaves {section} out of the battery's surviving tests, and K's "
                "demotions file demotes it by nothing"
            )
    return failures


def battery_test_demotions_report(lock_in: LockInRecord) -> dict[str, Any]:
    """Return the primary battery tests the lock-in gate demoted at K, as K's demotions file has them.

    Each by section, with the gate keys that demoted it and the gate's reason for each (§10: "naming
    the failed control"). §10 reports a demoted test descriptively and leaves it out of §7.7's rules,
    which ``battery_attribution`` applies where a battery record is given (a demoted §6.9.9 leaves a
    base Outcome 8 no engaged test, so rule 4 reports it under §7.5); each is also a §12.1 ledger
    entry (:func:`gcpsig.supervised.ledger.assemble_ledger`).
    """
    return {
        section: {
            "demoted_by": list(lock_in.demoted_tests[section]),
            "reasons": list(lock_in.demoted_test_reasons[section]),
        }
        for section in BATTERY_PRIMARY_TESTS
        if section in lock_in.demoted_tests
    }


#: What §10 reports of a phase the lock-in gate demoted, in its words: its first bullet for both,
#: and for Phase 4 its bullet "Phase 4's null fails calibration" too (amendment 2026-11-28, seventh
#: entry).
PHASE_DEMOTION_REPORTING: Final[str] = (
    "exploratory supplementary analysis: reported descriptively rather than inferentially, in its "
    "own tables, with the failure stated beside it; its tests are not ledger entries (§10)"
)
PHASE_4_DEMOTION_REPORTING: Final[str] = (
    "Phase 4's p-values are reported with an explicit calibration caveat and are descriptive only, "
    "Outcome 5 is reported descriptively, and lock-in proceeds for Phases 3 and 5 (§10, 'Phase 4's "
    "null fails calibration')"
)


def phase_demotions_report(lock_in: LockInRecord) -> dict[str, Any]:
    """Return the phases the lock-in gate demoted at K, as K's demotions file has them.

    Each by name (``"Phase 4"``, ``"Phase 5"``), with the gate keys that demoted it, the gate's
    reason for each (§10: "with the failure stated beside it"), and what §10 then reports of it
    (:data:`PHASE_DEMOTION_REPORTING`; for Phase 4, :data:`PHASE_4_DEMOTION_REPORTING` too). A
    phase is demoted where its own Type-I calibration failed: Phase 5 by §6.8.1's or §6.8.2's
    Phase-5 arm, Phase 4 by §6.8.5(a) (§10's first bullet). Each key demotes its row's outcomes
    as well, which the outcome's standing reads; the phase's tests are not ledger entries, so it
    adds none (:func:`gcpsig.supervised.ledger.assemble_ledger`). Empty where none is demoted.
    """
    return {
        phase: {
            "demoted_by": list(lock_in.demoted_phases[phase]),
            "reasons": list(lock_in.demoted_phase_reasons[phase]),
            "reported_as": PHASE_DEMOTION_REPORTING,
            **({"caveat": PHASE_4_DEMOTION_REPORTING} if phase == PHASE_4 else {}),
        }
        for phase in DEMOTABLE_PHASES
        if phase in lock_in.demoted_phases
    }


# --------------------------------------------------------------------- the readings reported


def phase4_carrying_rule(phase4: Phase4Reading) -> str:
    """Which of §6.6's two rules carried the enrichment: the one with the smaller own p.

    §6.6's min-p reads, at the calendar, the smaller of the two rules' p, so the rule giving it
    carries. Where the two are equal neither carries alone, and this says so.
    """
    return section_6_6_carrier(phase4.full_p_value, phase4.central_p_value)


def section_6_6_carrier(full_p: float, central_p: float) -> str:
    """§6.6's carrying rule from its two rules' own p (:func:`phase4_carrying_rule`'s rule)."""
    if full_p < central_p:
        return "full"
    if central_p < full_p:
        return "central"
    return "both: the two rules' p are equal"


#: Outcome 13's two causes and the third reading (amendment 2026-11-28, third entry).
OUTCOME_13_ARCHIVE_STRUCTURE: Final[str] = (
    "(a) archive structure the matching removes and the §6.6 null does not: roster composition or "
    "seasonal period"
)
OUTCOME_13_SPREAD_EFFECT: Final[str] = (
    "(b) an event-linked effect spread over the registered period, which §6.6's full rule sums "
    "while Phase 3's central window holds a fraction of it"
)
OUTCOME_13_CANNOT_TELL: Final[str] = "the design cannot tell (a) from (b)"
#: Outcome 13's reported anomaly, stated in every reading (§7.4 Outcome 13, *No further diagnostic*,
#: amendment 2026-10-10): "The result is a reported anomaly: the disagreement stated explicitly,
#: roster composition and seasonal period named as the unmatched covariates". The sentence follows
#: the three readings and carries no condition (review round 3, K1).
OUTCOME_13_DISAGREEMENT: Final[str] = (
    "Phase 4 and Phase 3 disagree: Phase 4's anomaly scores meet §6.6's enrichment criterion, "
    "while Phase 3's network-path test (Test A) does not reject, in the null or indeterminate zone "
    "(§7.1)"
)
#: The covariates §4.5's matching holds and Phase 4's unmatched ranking does not, named in every
#: reading (§7.4 Outcome 13); the §6.6 null already keeps day of week and time of day.
OUTCOME_13_UNMATCHED_COVARIATES: Final[tuple[str, str]] = ("roster composition", "seasonal period")


def outcome_13_reading(period: PeriodReadingAlone, phase4: Phase4Reading) -> dict[str, Any]:
    """Return Outcome 13's pre-committed reading: which cause, and the Phase-4 rule that carried.

    Amendment 2026-11-28 (third entry): Phase 3's period reading, read alone at §7.1's zones
    against its own floor, decides: marginal reads (b), clean null reads (a), and indeterminate,
    the tension cell or no period reading reads that the design cannot tell. The report states in
    every case which Phase-4 rule carried the enrichment. And in every case it states the result
    as §7.4 does, a reported anomaly (``reported_anomaly``): the disagreement stated explicitly
    (:data:`OUTCOME_13_DISAGREEMENT`), and roster composition and seasonal period named as the
    unmatched covariates (:data:`OUTCOME_13_UNMATCHED_COVARIATES`), whichever reading the period
    reading gives. §7.4's §7.8-D4 caveat, in the same sentence, is a write-up obligation
    (``s1-go-scope-reporting``), not stated here.

    Raises
    ------
    ValueError
        If the period reading alone is a clean rejection, which Outcome 13's Test A cannot sit
        beside: with Test A's p at least 0.05, the period reading's is at least 0.025.
    """
    if period.zone is Zone.CLEAN_REJECTION:
        raise ValueError(
            "the period reading alone is a clean rejection, which Outcome 13's conditions exclude"
        )
    if period.zone is Zone.MARGINAL:
        cause = OUTCOME_13_SPREAD_EFFECT
    elif period.zone is Zone.CLEAN_NULL:
        cause = OUTCOME_13_ARCHIVE_STRUCTURE
    else:
        cause = OUTCOME_13_CANNOT_TELL
    return {
        "reported": True,
        "reading": cause,
        "reported_anomaly": {
            "disagreement": OUTCOME_13_DISAGREEMENT,
            "unmatched_covariates": list(OUTCOME_13_UNMATCHED_COVARIATES),
        },
        "period_reading": {
            "zone": None if period.zone is None else period.zone.value,
            "events": period.events,
            "p": period.p,
            "statistic": period.statistic,
            "floor": period.floor,
            "carrying_half": period.carrying_half,
            "interval": None if period.interval is None else list(period.interval),
        },
        "phase4_carrying_rule": phase4_carrying_rule(phase4),
        "phase4_rule_p": {"full": phase4.full_p_value, "central": phase4.central_p_value},
    }


def lag_reading(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §7.8-C2's lag reading on the carrying rule's Test B, read after a Test-A rejection.

    The reading (:func:`gcpsig.supervised.lag_structure.classify_lag_readout`) with what §7.8-C2
    reports beside it: the lag-0 excess, γ̂₁ with its z (a γ̂₁ resolved below zero reads
    UNRESOLVED and is reported with its z), and the contrast d with its SE.
    """
    if phase3.test_a_zone not in TEST_A_REJECTING_ZONES:
        return {
            "read": False,
            "why": (
                f"Test A is in the {phase3.test_a_zone.value} zone: the lag reading, like §7.6's "
                "locus, is read only after a Test-A rejection"
            ),
        }
    structure: LagStructure = classify_lag_readout(phase3.lag_excess, phase3.lag_covariance)
    contrast, contrast_se = lag_readout_contrast(phase3.lag_excess, phase3.lag_covariance)
    gamma1 = phase3.lag_excess[1]
    se1 = math.sqrt(max(float(phase3.lag_covariance[1, 1]), 0.0))
    return {
        "read": True,
        "rule": phase3.lag_rule,
        "reading": structure.value,
        "lag_excess": {str(k): v for k, v in sorted(phase3.lag_excess.items())},
        "gamma1_se": se1,
        "gamma1_z": gamma1 / se1 if se1 > 0.0 else None,
        "contrast": contrast,
        "contrast_threshold": LAG_DECAY_THRESHOLD,
        "contrast_se": contrast_se,
        "contrast_z": contrast / contrast_se if contrast_se > 0.0 else None,
    }


def gate_axes(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §6.8.6's per-axis report as the record carries it, each axis's reading stated.

    An axis with no admissible subset is named non-triggering by construction, not survived; a
    gate with no admissible subset on any axis has no verdict (§6.8.6, "Reporting. Per axis").

    Raises
    ------
    ValueError
        If the record's gate block carries no per-axis report, or an axis's status is not one of
        §6.8.6's.
    """
    axes = phase3.gate.get("axes")
    if not isinstance(axes, list) or not axes:
        raise ValueError("the Phase-3 record's gate carries no per-axis report")
    reported = []
    for axis in axes:
        status = AxisStatus(axis["status"])
        reads = (
            "non-triggering by construction: no subset of this axis is admissible, so it is not "
            "reported as having survived"
            if status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
            else status.value
        )
        reported.append({**axis, "reads": reads})
    none_admissible = all(
        AxisStatus(a["status"]) is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION for a in axes
    )
    return {
        "verdict": phase3.gate["verdict"],
        "rule": phase3.gate.get("rule"),
        "es_full": phase3.gate.get("es_full"),
        "es_floor": phase3.gate.get("es_floor"),
        "axes": reported,
        "no_admissible_subset_on_any_axis": none_admissible,
    }


#: §7.6's "neither dominant" reading, as the report states it beside the quantities.
LOCUS_NEITHER_DISCLOSURE: Final[str] = (
    '§7.6: neither dominant. Reported as "total MMD elevated, no single mechanism localised"; no '
    "mechanistic claim. A profile both regions claim reads neither (amendment 2026-09-18), and "
    'structure the persistence conjunct removes from the correlation region reads "neither '
    'dominant" with its persistence share reported (amendment 2026-09-18, second entry).'
)


def _by_level(values: Mapping[int, float]) -> dict[str, float]:
    return {str(n): values[n] for n in sorted(values)}


def locus_reading(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §7.6's reading with the quantities it was read from, after a Test-A rejection.

    §7.6: a borderline directional read "is reported with the full level profile, not forced", and
    structure the persistence conjunct removes reads "neither dominant" with π reported. Every
    reading carries all of them, which discharges both without a threshold for "borderline"
    (registry ``s1-level-locus-reporting``): the level profile at c = 0.5, where §7.6 reads it,
    and at c = 1; the sign-breaking (odd) share; the persistence share; the total they divide; and
    §7.6's cuts. Under the period rule the half that carried the rejection is reported beside them
    (§7.6, amendment 2026-11-25). A "neither" reading carries §7.6's disclosure.
    """
    if phase3.locus is None:
        return {
            "read": False,
            "why": (
                f"Test A is in the {phase3.test_a_zone.value} zone: §7.6's locus is read only "
                "after a Test-A rejection"
            ),
        }
    profile = phase3.locus_profile
    reading: dict[str, Any] = {
        "read": True,
        "locus": phase3.locus.value,
        "rule": phase3.carrier,
        "c_phi": profile.c_phi,
        "tau": profile.tau,
        "total_mmd_squared": profile.total_mmd_squared,
        "level_share": _by_level(profile.level_share),
        "level_share_c1": _by_level(profile.level_share_unscaled),
        "odd_share": profile.odd_share,
        "persistence_share": profile.persistence_share,
        "cuts": {
            "correlation_level2_share_at_least": CORRELATION_LEVEL2_MIN,
            "correlation_level5_share_at_most": CORRELATION_LEVEL5_MAX,
            "correlation_persistence_share_below": PERSISTENCE_SHARE_MAX,
            "directional_odd_share_at_least": DIRECTIONAL_ODD_SHARE_MIN,
        },
    }
    if phase3.carrier == "period":
        reading["carrying_half"] = phase3.period.carrying_half
    if phase3.locus is LevelLocus.NEITHER:
        reading["disclosure"] = LOCUS_NEITHER_DISCLOSURE
    return reading


#: §7.4 Outcome 8's detection-margin caveat, which the effect-size block discharges.
OUTCOME_8_MARGIN_CAVEAT: Final[str] = (
    "§7.4 Outcome 8, its detection-margin caveat: an Outcome-8 call near the §9.2 clean-rejection "
    "boundary is reported with the effect-size proximity to rho* noted, distinguishing genuine "
    "aggregate-invisible structure from a marginally-powered aggregate-visible effect."
)


#: §7.4 Outcome 8's binding consequence (i), quoted.
OUTCOME_8_BAND_CONSEQUENCE: Final[str] = (
    "an Outcome-8 call is confined to a narrow, impure band and is reported with that scope"
)
#: The band as §7.4 records it from the 2026-07-18 set-scale measurement, quoted.
OUTCOME_8_BAND_AS_MEASURED: Final[str] = (
    "The O8 pattern peaks near 9ρ_w (79/100, with 21/100 routing to both); from ≈ 27ρ_w true-(v) "  # noqa: RUF001 (§7.4's rho, verbatim)
    "routes 93–100% to both"  # noqa: RUF001 (§7.4's dash, verbatim)
)
#: Where and how the band was measured.
OUTCOME_8_BAND_MEASURED_AT: Final[str] = (
    "docs/phase6_diagnostics.md 2026-07-10, its subsection on the §6.8(v) Outcome-8 control at "
    "set scale, on the live verdicts (dated 2026-07-18): at the §6.8.7 bracket, the live "
    "set-level verdicts at "
    "the selected c, B = 10,000; its routings count a rejection at alpha = 0.05 on each test "
    "(amendment 2026-11-10, sixth entry)"
)
#: The band at the zones this outcome is read on, which is owed and not a composer input.
OUTCOME_8_BAND_AT_THE_ZONES: Final[str] = (
    "Not measured: at the zones this outcome is read on, a clean-null Test A beside a clean Phase "
    "5, the routings are measured before lock (amendment 2026-11-12; the generator-routing run, "
    "registry s1-generator-routing-at-zones) and reported beside the alpha = 0.05 routings"
)


def _satisfies(reported: ReportedOutcome, outcome: BaseOutcome) -> bool:
    base = reported.base
    return base.outcome is outcome or outcome in base.satisfied_outcomes


def outcome_8_reading(
    reported: ReportedOutcome, phase3: Phase3RecordReading, registered: RegisteredValues
) -> dict[str, Any]:
    """Return Test A's effect size against §9.2's clean-rejection boundary on an Outcome-8 call.

    §7.4 Outcome 8's detection-margin caveat (:data:`OUTCOME_8_MARGIN_CAVEAT`). Test A's decision is
    stated as §7.1 compared it, the carrying reading's statistic against its own floor (amendment
    2026-11-25), and the central reading beside it against the ρ*-derived threshold, since ρ* is
    defined on the central rule (§9.2), with ρ* itself. Every number is the record's or K's.
    Stated when Outcome 8 is called or satisfied with another outcome under §7.5 (Outcomes 8 and
    13 together, "with both readings stated").

    Binding consequence (i)'s scope, "confined to a narrow, impure band", is stated as §7.4 records
    the band, with the scope it was measured at (the owner's decision of 2026-12-04): the
    2026-07-18 routings at alpha = 0.05. The routings at the decision zones are owed before lock
    and are not read here.
    """
    if not _satisfies(reported, BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE):
        return {"reported": False, "why": "Outcome 8's pattern is not satisfied"}
    decision = phase3.decision
    central = phase3.grid[(HEADLINE_T, HEADLINE_DEPTH, HEADLINE_KERNEL)]
    return {
        "reported": True,
        "caveat": OUTCOME_8_MARGIN_CAVEAT,
        "test_a_zone": phase3.test_a_zone.value,
        "decision": {
            "carrier": decision.carrier,
            "p": decision.p,
            "statistic": decision.statistic,
            "floor": decision.floor,
        },
        "central": {
            "p": central.p_value,
            "statistic": central.mmd_squared,
            "floor": registered.effect_threshold,
        },
        "rho_star": registered.rho_star,
        "band": {
            "binding_consequence_i": OUTCOME_8_BAND_CONSEQUENCE,
            "as_measured": OUTCOME_8_BAND_AS_MEASURED,
            "measured_at": OUTCOME_8_BAND_MEASURED_AT,
            "at_the_zones": OUTCOME_8_BAND_AT_THE_ZONES,
        },
    }


#: §7.4's reading of each direction S takes, quoted from Outcome 8's binding consequence (iii),
#: emphasis removed.
SIGNED_SHIFT_READINGS: Final[dict[str, str]] = {
    "deficit": (
        "A deficit-direction rejection (S < 0, one-sided p < α) is not claimed as confirmation of "  # noqa: RUF001 (§7.4's alpha, verbatim)
        "the (ii)-shaped effect and is discussed under the Outcome-8 family (cancellation-"
        "structured correlation)"
    ),
    "excess": "an excess direction is consistent with Outcomes 1/6/7 as routed",
    "indeterminate": "neither one-sided test small → direction indeterminate, reported as such",
}
#: §7.4's statement that S moves no outcome, quoted from the same consequence.
SIGNED_SHIFT_STAMP: Final[str] = (
    "A reporting-and-interpretation obligation only — the outcome stamp remains as the sign-blind "
    "rules produce it"
)
#: Why S is not stated where Test A did not reject.
SIGNED_SHIFT_NOT_REPORTED: Final[str] = (
    "§7.4 reports S whenever the set-level Test A rejects (Outcome 8, binding consequence (iii)), "
    "and an Outcome-1 call needs the §7.6 locus, read only on Test A's rejection; Test A did not "
    "reject, and the run computed no S"
)


def signed_shift_reading(reported: ReportedOutcome, phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §7.4's signed aggregate shift S beside the verdict, or that it is not stated and why.

    §7.4 Outcome 8, binding consequence (iii): "whenever the set-level Test A rejects, the signed
    aggregate-shift statistic is reported alongside the verdict", with its two one-sided
    permutation p-values; and Outcome 1's direction disclosure: "an Outcome-1 call additionally
    reports the signed aggregate-shift statistic and its one-sided permutation p-values". An
    Outcome-1 call needs the §7.6 correlation locus, which the record holds only on Test A's
    rejection, so the first case holds the second; ``outcome_1`` says whether Outcome 1 is called,
    or satisfied with another outcome under §7.5. Every number is the record's, which holds S
    exactly where Test A rejects (:func:`signed_shift_failures`), and the direction's reading is
    §7.4's sentence for it (:data:`SIGNED_SHIFT_READINGS`).

    It decides nothing: "the outcome stamp remains as the sign-blind rules produce it"
    (:data:`SIGNED_SHIFT_STAMP`). The assembly reads no field of S.
    """
    shift = phase3.signed_shift
    if shift is None:
        return {
            "reported": False,
            "test_a_zone": phase3.test_a_zone.value,
            "why": SIGNED_SHIFT_NOT_REPORTED,
        }
    return {
        "reported": True,
        "test_a_zone": phase3.test_a_zone.value,
        **asdict(shift),
        "alpha": ARMS_ALPHA,
        "reading": SIGNED_SHIFT_READINGS[shift.direction],
        "outcome_1": _satisfies(reported, BaseOutcome.STRONG_CONFIRMATION),
        "stamp": SIGNED_SHIFT_STAMP,
    }


#: The rate at which a true null reads Outcome 11, as §7.4 Outcome 11's note states it: "about 36%
#: since amendment 2026-11-19 left it empty" (amendment 2026-11-06: "the report reads it with this
#: rate beside it").
OUTCOME_11_TRUE_NULL_RATE: Final[str] = "about 36%"
#: The same rate's count: Outcome 11's replicates, of the recorded null run's replicates 0–479
#: less its 2 rejections and 3 Outcome-8 replicates, with Test C's tension cell empty
#: (``docs/phase6_diagnostics.md`` 2026-11-09, its row "for comparison, the interval ignored",
#: whose percentages are of those 475).
OUTCOME_11_TRUE_NULL_COUNT: Final[tuple[int, int]] = (172, 475)
#: Where the rate comes from, stated with it.
OUTCOME_11_RATE_SOURCE: Final[str] = (
    "§7.4 Outcome 11's note (amendment 2026-11-06, as re-measured by amendments 2026-11-09 and "
    "2026-11-19): docs/phase6_diagnostics.md 2026-11-09, the row 'for comparison, the interval "
    "ignored', which Test C's empty tension cell reads; counted over the recorded null run's "
    "replicates 0-479 less its 2 rejections and 3 Outcome-8 replicates"
)


#: §10's §7.8-D2 bullet (amendment 2026-12-06, fourth entry): where the era check adopts the
#: era-augmented match, "The §6.8.1 and §6.8.2 controls are not re-run under it: they run on the
#: tuning span, which the main set's epochs do not cover, and they finish before K, while the check
#: runs after it. The report states that they calibrated the unrestricted match." Neither control
#: takes an epoch: their replicates match by §4.5 alone
#: (:func:`gcpsig.controls.runners.pseudorandom_substrate.pseudorandom_replicate`,
#: :func:`gcpsig.controls.runners.shuffled_event.draw_placement`), which a test pins.
NULL_CONTROLS_UNRESTRICTED_MATCH: Final[str] = (
    "§7.8-D2's era-augmented match was adopted, and the §6.8.1 and §6.8.2 null controls were not "
    "re-run under it: they run on the tuning span, which the main set's epochs do not cover, and "
    "finish before K, while the era check runs after it. They calibrated the unrestricted §4.5 "
    "match (§10)."
)
#: §7.8-D2's disclosure (amendment 2026-12-08, seventh entry): "The write-up states that the
#: check's power against an era imbalance that does inflate Test A is unmeasured." The check's
#: sensitivity is not calibrated: §9.5's plant, a linear drift in trial scale, could not inflate
#: Test A, which §4.5's match cancels to first order (``docs/phase6_diagnostics.md`` 2026-12-07,
#: second entry). Stated in every report's ``era_check``, adopted or not (review round 7, K1); it
#: decides nothing.
ERA_CHECK_POWER_UNMEASURED: Final[str] = (
    "§7.8-D2: the check's power against an era imbalance that does inflate Test A is unmeasured."
)


def era_check_report(era_check: Mapping[str, Any]) -> dict[str, Any]:
    """Return what the report states of the era decision the runs were released on.

    ``era_check`` is Phase 3's record's (``era_check``), which every record that makes a §4.5 match
    shares (:func:`gcpsig.controls.era_freeze.era_record_failures`, :func:`era_tie_failures`) and
    whose form :func:`era_named_failures` holds. ``adopted`` and ``failing_epochs`` are its; where
    the match was adopted, ``null_controls`` states that the §6.8.1 and §6.8.2 controls calibrated
    the unrestricted match (:data:`NULL_CONTROLS_UNRESTRICTED_MATCH`; §10, amendment 2026-12-06,
    fourth entry), and it is ``None`` where it was not, every §4.5 match then being the controls'.
    Until 2026-12-08 the report stated neither (review round 5, K3).

    ``merged_epoch_count`` is E′, the number of the record's ``merged_epochs``, the epochs the
    check tested, and ``clean_adoption_rate`` a clean archive's probability of adopting the match
    at E′, 1 − (1 − 0.0924)^E′ (:func:`gcpsig.controls.runners.era_check.clean_adoption_rate`):
    the pair §7.8-D2 reports since E became ten by rule (amendment 2026-12-08, seventh entry). The
    rate is computed here from E′, not read, and it is reported only: ``adopted`` and
    ``null_controls`` are the record's decision whatever it is. ``disclosure`` states that the
    check's power against an era imbalance that does inflate Test A is unmeasured
    (:data:`ERA_CHECK_POWER_UNMEASURED`; §7.8-D2, review round 7, K1), whatever the decision, and
    decides nothing.
    """
    adopted = bool(era_check["adopted"])
    merged_epoch_count = len(era_check["merged_epochs"])
    return {
        "adopted": adopted,
        "failing_epochs": list(era_check["failing_epochs"]),
        "null_controls": NULL_CONTROLS_UNRESTRICTED_MATCH if adopted else None,
        "merged_epoch_count": merged_epoch_count,
        "clean_adoption_rate": clean_adoption_rate(merged_epoch_count),
        "disclosure": ERA_CHECK_POWER_UNMEASURED,
    }


def outcome_11_reading(reported: ReportedOutcome) -> dict[str, Any]:
    """Return the rate at which a true null reads Outcome 11, beside an Outcome-11 call.

    Amendment 2026-11-06, its cost: Outcome 11's sentence that the tests "do not have enough
    resolution" is stated on many true nulls, "and the report reads it with this rate beside it".
    """
    if reported.base.outcome is not BaseOutcome.INSUFFICIENT_RESOLUTION:
        return {"reported": False, "why": "Outcome 11 is not called"}
    count, of = OUTCOME_11_TRUE_NULL_COUNT
    return {
        "reported": True,
        "true_null_rate": OUTCOME_11_TRUE_NULL_RATE,
        "true_null_replicates": count,
        "of": of,
        "source": OUTCOME_11_RATE_SOURCE,
    }


@dataclass(frozen=True)
class GridRateRow:
    """One row of §6.1's rates: what the synthetic sets hold, and in how many each reading rejects."""

    holds: str
    #: Sets of :data:`GRID_RATES_SETS` in which each window's reading rejects, by T.
    by_window: dict[int, int]
    #: Sets in which all four windows' readings reject.
    all_four: int


#: The sets each of §6.1's rates is counted over.
GRID_RATES_SETS: Final[int] = 400
#: The c and N_cal §6.1's rates were measured at (§6.1: "§9's provisional c = 0.5 and N = 30").
GRID_RATES_C: Final[float] = 0.5
GRID_RATES_N_CAL: Final[int] = 30
#: The event count §6.1's rates were drawn at, against ten baselines an event, 4,500
#: (``docs/phase3_diagnostics.md`` 2026-11-17, both entries, and 2026-11-19): §6.8.7's nominal M
#: when they were drawn. They stand at it, the report stating it beside K's M, and a change of M
#: alone does not measure them again; another c or N_cal does, at §9.2's geometry as it then stands
#: (the owner's decision of 2026-12-10 on round 3's K2, amendment 2026-12-10, first entry).
GRID_RATES_M_EVENTS: Final[int] = 450
#: §6.1's table of rates (amendment 2026-11-19, third entry; ``docs/phase3_diagnostics.md``
#: 2026-11-17, and 2026-11-19 for the counts by window), printed with the table.
GRID_RATES: Final[tuple[GridRateRow, ...]] = (
    GridRateRow("no effect", {60: 22, 300: 25, 900: 24, 3600: 36}, 1),
    GridRateRow(
        "rho_w in the analysed 900 s and nowhere else", {60: 44, 300: 213, 900: 395, 3600: 149}, 13
    ),
    GridRateRow("rho_w at every second", {60: 43, 300: 218, 900: 396, 3600: 400}, 35),
    GridRateRow(
        "the claimed per-event total over the registered seconds",
        {60: 23, 300: 30, 900: 36, 3600: 102},
        0,
    ),
)
#: §6.1's sentences under its table of rates, printed with it.
GRID_RATES_NOTES: Final[tuple[str, ...]] = (
    "With no effect the test is exact, and 800 further sets read 45 at 900 s and 46 at 3,600 s.",
    "At least one of the four readings rejects in 90 sets of 400, and at least one of the 24 "
    "combinations in 112.",
    "Where the headline is silent, another window's reading rejects in 66 of 376 sets.",
    "A window's six combinations agree in 82% to 100% of sets, with an effect or without one.",
    "With no effect, a headline that rejects by chance has the other five at 900 s rejecting with "
    "it in 21 to 23 of 24 sets.",
    "The six at 900 s split beside a rejecting headline in 1 of 395 sets with the claimed effect "
    "and in 3 of 24 chance rejections.",
)
#: How the table is read, stated with it (§6.1, "How the 24 are read"; §8).
GRID_READING_RULE: Final[str] = (
    "§6.1's table of 24, read one window at a time (amendment 2026-11-19, third entry). A window's "
    "reading is its linear, L = 5 combination, which rejects at p < 0.05; the other five at that "
    "window are reported beside it and not counted. The table states how many results it holds "
    "and no count of how many reject, and agreement among a window's six is not offered as "
    "support for the headline. The combinations beside the headline are arms in §8's sense: none "
    "changes a §7.1 zone, a §7.2 verdict or a §7.4 outcome. The headline is the 900-s window's "
    "reading, the central rule's (amendment 2026-11-25: §6.1's table reads the central rule)."
)
#: Each window's reading beside the headline's (§6.1, rules 2 and 3).
GRID_REJECTS_BESIDE_A_REJECTING_HEADLINE: Final[str] = (
    "rejects beside a rejecting headline: not called replication (§6.1, rule 2), and read against "
    "the rates printed with the table"
)
GRID_SILENT_BESIDE_A_REJECTING_HEADLINE: Final[str] = (
    "does not reject beside a rejecting headline: not called fragility, which is Test D's to read "
    "(§6.1, rule 2; §6.4), and read against the rates printed with the table"
)
GRID_REJECTS_BESIDE_A_SILENT_HEADLINE: Final[str] = (
    "rejects beside a headline that does not: not a rejection (§6.1, rule 3; §8), and it founds no "
    "claim of an effect at another time scale. §6.1 reports it with the §7.8 limitation it bears "
    "on, naming A1, A2 or A4"
)
GRID_SILENT_BESIDE_A_SILENT_HEADLINE: Final[str] = "does not reject, nor does the headline"
#: The split rule at the headline's window (§6.1, rule 1).
GRID_SPLIT_AT_THE_HEADLINE: Final[str] = (
    "the six at 900 s split beside a rejecting headline: stated, deciding nothing (§6.1, rule 1)"
)
#: The §7.8 limitation each window bears on when it rejects beside a silent headline (§6.1, rule 3,
#: which names A1, A2 or A4), as §7.8's own mitigation sentences tie each to a window: the owner's
#: decision of 2026-12-04. 300 s goes with 60 s, the other window shorter than the headline's.
GRID_SECTION_7_8_LIMITATIONS: Final[dict[int, tuple[str, ...]]] = {
    60: ("A2",),
    300: ("A2",),
    3600: ("A1", "A4"),
}
#: Each named limitation's mitigation sentence in §7.8, quoted, stated beside it.
GRID_SECTION_7_8_LIMITATION_BASIS: Final[dict[str, str]] = {
    "A1": "catches slower coupling in the larger windows",
    "A2": "the 60 s windows catch short bursts",
    "A4": "the 3600 s window captures 4× more of the registered period than the headline 900 s",  # noqa: RUF001 (§7.8's multiplication sign, verbatim)
}
#: Disclosed beside the RBF cells of §6.1's table (amendment 2026-11-28, "What it costs";
#: ``docs/phase3_diagnostics.md`` 2026-11-18).
GRID_RBF_DISCLOSURE: Final[str] = (
    "The RBF report at τ_s = 3 can run at 0.09–0.10 under a total imbalance of 3/60."  # noqa: RUF001 (the amendment's dash, verbatim)
)
#: The p below which a window's reading rejects (§6.1, rule 1: "rejects at p < 0.05").
GRID_READING_ALPHA: Final[float] = 0.05


def _grid_cell(t: int, depth: int, kernel: str, cell: GridCell) -> dict[str, Any]:
    return {
        "T_seconds": t,
        "depth": depth,
        "kernel": kernel,
        "mmd_squared": cell.mmd_squared,
        "p_value": cell.p_value,
    }


def grid_reading(phase3: Phase3RecordReading, registered: RegisteredValues) -> dict[str, Any]:
    """Return §6.1's table of 24 as §6.1 reads it: by window, each window's reading marked.

    Amendment 2026-11-19 (third entry), decided by the owner:

    1. **One reading a window**, its linear L = 5 combination at p < 0.05; the other five are
       reported and not counted. The table states how many results it holds and **no count of how
       many reject**, so this block holds none. A split among the six at 900 s beside a rejecting
       headline is stated.
    2. **The other windows are read against measured rates**, printed with the table: beside a
       rejecting headline a silent window is not called fragility and a rejecting one not
       replication.
    3. **A window that rejects beside a silent headline is not a rejection**, and is reported with
       the §7.8 limitation it bears on: §6.1 names A1, A2 or A4, and the owner tied each window to
       its own (2026-12-04, :data:`GRID_SECTION_7_8_LIMITATIONS`), each stated with the §7.8
       sentence that ties it (:data:`GRID_SECTION_7_8_LIMITATION_BASIS`).

    The headline is the 900-s window's reading, the central rule's (amendment 2026-11-25, its
    scope: "§6.1's table of 24 ... read the central rule"), as the rates' own "headline" is. The
    rates are §6.1's, at its provisional c and N_cal and at M = 450 events
    (:data:`GRID_RATES_M_EVENTS`), the three stated beside K's values. §6.1 has them measured again
    when §9 locks another c or an amendment changes N_cal, and ``at_the_locked_c_and_n_cal``
    compares those two alone: a change of M alone measures nothing again, and K's M is stated
    beside 450 and not compared (the owner's decision of 2026-12-10 on round 3's K2, amendment
    2026-12-10, first entry). Until then the report stated no M, and the flag was
    ``at_the_locked_values``, a name that claimed more than it compared once M is stated beside it
    (the code note of draft [E-1], amendment 2026-12-10, first entry).
    """
    headline_cell = phase3.grid[(HEADLINE_T, HEADLINE_DEPTH, HEADLINE_KERNEL)]
    headline_rejects = headline_cell.p_value < GRID_READING_ALPHA
    windows = []
    split: bool | None = None
    for t in LOCKED_DURATIONS:
        reading = phase3.grid[(t, HEADLINE_DEPTH, HEADLINE_KERNEL)]
        rejects = reading.p_value < GRID_READING_ALPHA
        others = [
            _grid_cell(t, depth, kernel, phase3.grid[(t, depth, kernel)])
            for depth in sorted(LOCKED_DEPTHS)
            for kernel in KERNELS
            if (depth, kernel) != (HEADLINE_DEPTH, HEADLINE_KERNEL)
        ]
        window: dict[str, Any] = {
            "T_seconds": t,
            "reading": {
                **_grid_cell(t, HEADLINE_DEPTH, HEADLINE_KERNEL, reading),
                "rejects": rejects,
            },
            "others_reported_not_counted": others,
        }
        if t == HEADLINE_T:
            window["beside_the_headline"] = "the headline"
            if headline_rejects:
                split = any(cell["p_value"] >= GRID_READING_ALPHA for cell in others)
                if split:
                    window["split"] = GRID_SPLIT_AT_THE_HEADLINE
        elif headline_rejects:
            window["beside_the_headline"] = (
                GRID_REJECTS_BESIDE_A_REJECTING_HEADLINE
                if rejects
                else GRID_SILENT_BESIDE_A_REJECTING_HEADLINE
            )
        elif rejects:
            window["beside_the_headline"] = GRID_REJECTS_BESIDE_A_SILENT_HEADLINE
            named = GRID_SECTION_7_8_LIMITATIONS[t]
            window["section_7_8_limitations_named"] = list(named)
            window["section_7_8_limitations_basis"] = {
                limitation: GRID_SECTION_7_8_LIMITATION_BASIS[limitation] for limitation in named
            }
        else:
            window["beside_the_headline"] = GRID_SILENT_BESIDE_A_SILENT_HEADLINE
        windows.append(window)
    locked = {
        "c_phi": registered.c_phi,
        "n_cal": registered.geometry.n_cal,
        "m_events": registered.geometry.m_events,
    }
    return {
        "rule": GRID_READING_RULE,
        "results": len(phase3.grid),
        "headline_rejects": headline_rejects,
        "split_at_the_headline": split,
        "windows": windows,
        "rbf_cells_disclosure": GRID_RBF_DISCLOSURE,
        "rates": {
            "sets": GRID_RATES_SETS,
            "measured_at": {
                "c_phi": GRID_RATES_C,
                "n_cal": GRID_RATES_N_CAL,
                "m_events": GRID_RATES_M_EVENTS,
            },
            "locked": locked,
            # §6.1's trigger reads c and N_cal; M is stated beside them and not compared (amendment
            # 2026-12-10, first entry).
            "at_the_locked_c_and_n_cal": (locked["c_phi"], locked["n_cal"])
            == (GRID_RATES_C, GRID_RATES_N_CAL),
            "rows": [asdict(row) for row in GRID_RATES],
            "notes": list(GRID_RATES_NOTES),
        },
    }


#: §7.8-A6's measured power at ρ_w, stated beside the rung (``docs/phase6_diagnostics.md``, the
#: amendment-design τ-sweep at full production geometry, B = 2,000).
TAU_RUNG_MEASURED_POWER: Final[dict[str, float]] = {
    "pooled_test_a_c1": 0.08,
    "pooled_test_a_c05": 0.14,
    "level_2": 0.52,
    "level_4": 0.58,
}
#: How §7.8-A6 reads the rung.
TAU_RUNG_READ_AT: Final[str] = (
    "§7.8-A6: the τ_s = 15 s robustness is read at Test B's level decomposition, per level, as "
    "power; it is not read as a §7.6 locus, which is read at τ_s = 3 s only (§7.6; amendment "
    "2026-10-01, second entry), and no lag readout exists at τ_s = 15 (§6.2)."
)
#: §7.8-A6's disclosure of the pooled statistic at the rung.
TAU_RUNG_DISCLOSURE: Final[str] = (
    "§7.8-A6: at rho_w the pooled Test-A statistic at τ_s = 15 has near-null power, 0.08 (c = 1) / "
    "0.14 (c = 0.5), while the level-2 and level-4 coordinates individually retain 0.52 / 0.58. "
    "A pooled near-null at this rung is the predicted, understood consequence of the coarser "
    "sub-window scale (√(T/2τ_s) dilution), not unexplained τ-fragility."
)


def tau_rung_reading(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §5.1's τ_s = 15 rung as §7.8-A6 reads it: per level, beside the pooled Test A.

    Each level's MMD², its three recorded p-values (single-step max-statistic, unadjusted and
    Bonferroni) and its shares at the selected c and at c = 1, then the pooled Test A, with
    §7.8-A6's measured powers and its disclosure that a pooled near-null here is predicted
    dilution. It carries no §7.6 locus and no lag readout. Whether a level is read against a
    cut, and on which of its p-values, is with the owner (2026-12-04): no level is labelled.
    """
    rung = phase3.tau_rung
    return {
        "tau": rung.tau,
        "read_at": TAU_RUNG_READ_AT,
        "levels": [
            {
                "level": n,
                "mmd_squared": rung.level_mmd_squared[n],
                "p_max_statistic": rung.level_p_max_statistic[n],
                "p_unadjusted": rung.level_p_unadjusted[n],
                "p_bonferroni": rung.level_p_bonferroni[n],
                "share": rung.level_share[n],
                "share_c1": rung.level_share_unscaled[n],
            }
            for n in sorted(rung.level_mmd_squared)
        ],
        "c_phi": rung.c_phi,
        "total_mmd_squared": rung.total_mmd_squared,
        "max_statistic_p_value": rung.max_statistic_p_value,
        "bonferroni_p_value": rung.bonferroni_p_value,
        "pooled_test_a": {"mmd_squared": rung.test_a_mmd_squared, "p_value": rung.test_a_p_value},
        "measured_power_at_rho_w": dict(TAU_RUNG_MEASURED_POWER),
        "disclosure": TAU_RUNG_DISCLOSURE,
    }


#: §8's arms among §6.1's 23 combinations beside the headline, named as §8 names them. At the
#: headline's 900 s a combination moves the depth ("Depth robustness: Test A results at
#: L ∈ {4, 5, 6}"), the kernel ("Kernel robustness: Test A under linear and RBF kernels"), or both;
#: at the other three windows it is one of "§6.1's combinations at the other three windows", which
#: §8 names arms too (amendment 2026-11-19, third entry, decision 4). Each combination is one row.
ARM_DEPTH: Final[str] = "depth robustness"
ARM_KERNEL: Final[str] = "kernel robustness"
ARM_DEPTH_AND_KERNEL: Final[str] = "depth and kernel robustness"
ARM_OTHER_WINDOWS: Final[str] = "§6.1's other windows"
#: §8's "Window robustness: Test D, full curve": each of §6.4's twelve perturbations, a row under
#: each window rule that has a reading.
ARM_WINDOW: Final[str] = "window robustness"
#: Which p a Test D row is read beside by §8's rule. A fork, decided below; recommended ``"own_rule"``: the
#: unperturbed p of the rule the perturbation moves, the central rule's ``central_p`` or the period
#: rule's pair p. §6.4 reads a perturbation on its own rule ("The criterion reads the carrying
#: rule's own p under the four smallest perturbations"), and §6.1's combinations and §8's strata
#: are read beside the central rule's p, not Test A's two-rule decision, so a row is read beside
#: the p of the contrast it perturbs. Alternative: ``"decision"``, Test A's two-rule decision p
#: (twice the smaller, §5.3), which the out-of-bound and error-list arms' rows are read beside
#: because they re-run the decision (``reports.arm_rows_two_rules``). §8 says an arm is read
#: against "the headline" and does not say which p that is for a perturbation of one rule. The
#: carrying rule's four smallest are §6.4's criterion's either way. DECIDED 2026-12-05 by the
#: owner: ``"own_rule"``, as recommended (``docs/preregistration_design_notes.md`` 2026-12-05,
#: item 8).
TEST_D_ROWS_BESIDE: Final[str] = "own_rule"
#: The reading of each of the carrying rule's four smallest perturbations, the rows of the one arm
#: that gates (§8: "Window robustness is the one exception: Test D gates the verdict through §7.2,
#: by §6.4's rule"; §6.4 as amended 2026-11-18 and 2026-11-25).
TEST_D_DECIDES: Final[str] = (
    "one of the four smallest perturbations on the carrying rule, which §6.4's criterion reads: "
    "the result is window-robust if the p under each of the four is under 0.05, and §7.2 reads "
    "that where Test A rejects"
)
#: What the table states of its rows from §6.1's table of 24.
ARMS_GRID_ROWS: Final[str] = (
    "The 23 combinations of §6.1's table beside its headline are arms in §8's sense (§6.1, 'How "
    "the 24 are read'): at 900 s the depth and kernel arms, at 60, 300 and 3,600 s §6.1's other "
    "windows, each a row here once, on the central rule (§5.3). Each is read by §8's rule beside "
    "the central rule's p, as every row is; what they are taken to show is §6.1's (this report's "
    "test_a_grid): one reading a window, the other five reported and not counted, no count of how "
    "many reject, and agreement among a window's six not offered as support."
)
#: What the table states of its rows from Test D.
ARMS_TEST_D_ROWS: Final[str] = (
    "Test D's twelve perturbations under each window rule are §8's window-robustness arm, each "
    "read beside its rule's unperturbed p. Only the carrying rule's four smallest decide (§6.4), "
    "and their rows say so; every other perturbation, under either rule, gates nothing and is "
    "read by §8's rule."
)
#: What the Phase-3 record does not carry for some of the table's rows, stated with the table: each
#: such row states ``None`` there. §8 asks for each result's statistic and permutation p.
ARMS_NOT_RECORDED: Final[dict[str, str]] = {
    "grid_counts": (
        "§6.1's combinations in the Phase-3 record (test_a_grid) carry no event or baseline count, "
        "so their rows state none."
    ),
    "test_d_central_counts": (
        "Test D's curve in the Phase-3 record (test_d.curve) carries, for each perturbation, the "
        "events it excluded and each perturbed window's matched-baseline count, by registry id, "
        "and no event or baseline total; this report does not sum them, so the central rule's "
        "Test D rows state none."
    ),
    "test_d_period_statistic": (
        "The period rule's Test D in the Phase-3 record (period_rule.test_d) carries each "
        "perturbation's pair p and the blocks it kept, and no statistic, so its rows state none."
    ),
}


@dataclass(frozen=True)
class ArmsTableRow:
    """One row of §8's table as the report states it.

    The fields of :class:`~gcpsig.supervised.phase3.reports.ArmRow`, the form the Phase-3 record's
    rows take, and which of §6.1's combinations (``grid_cell``) or §6.4's perturbations
    (``perturbation``) the row is, where it is one. A statistic or count the record does not carry
    is ``None`` (:data:`ARMS_NOT_RECORDED`). Phase 4's Q rows carry no p: Q is read against its band
    (``band``) beside the headline's Q (``headline_statistic``; :data:`ARMS_PHASE4_ROWS`).
    """

    arm: str
    test: str
    statistic: float | None
    #: The arm's permutation p; ``None`` on a Q row, which is read against its band.
    p_value: float | None
    n_events: int | None
    n_baselines: int | None
    #: The headline's p on the same test; ``None`` on a Q row.
    headline_p: float | None
    reading: str
    carrier: str
    grid_cell: dict[str, Any] | None = None
    perturbation: str | None = None
    #: A Q row's band, 18.42, which the arm's Q and the headline's are each read against.
    band: float | None = None
    #: A Q row's headline Q, the primary Phase-4 verdict's.
    headline_statistic: float | None = None


def grid_arm(t: int, depth: int, kernel: str) -> str:
    """Return the §8 arm §6.1's combination ``(t, depth, kernel)`` is (:data:`ARM_DEPTH` …).

    Raises
    ------
    ValueError
        If it is the headline combination, which is no arm.
    """
    if t != HEADLINE_T:
        return ARM_OTHER_WINDOWS
    depth_moved, kernel_moved = depth != HEADLINE_DEPTH, kernel != HEADLINE_KERNEL
    if depth_moved and kernel_moved:
        return ARM_DEPTH_AND_KERNEL
    if depth_moved:
        return ARM_DEPTH
    if kernel_moved:
        return ARM_KERNEL
    raise ValueError("the headline combination is no arm")


def grid_arm_rows(phase3: Phase3RecordReading) -> list[ArmsTableRow]:
    """Return §6.1's 23 combinations beside the headline as rows of §8's table, each once.

    §6.1: "The 23 combinations beside the headline are arms in §8's sense and are read by its
    rule"; §8: "Every arm result is reported with its statistic and its permutation p, whatever
    they are, in one table". They read the central rule (§5.3), and each is read beside the central
    rule's p, Test A's decision's ``central_p``, which :func:`arms_record_failures` holds to the
    headline cell's.
    """
    central_p = phase3.decision.central_p
    rows = []
    for t in LOCKED_DURATIONS:
        for depth in sorted(LOCKED_DEPTHS):
            for kernel in KERNELS:
                if (t, depth, kernel) == (HEADLINE_T, HEADLINE_DEPTH, HEADLINE_KERNEL):
                    continue
                cell = phase3.grid[(t, depth, kernel)]
                rows.append(
                    ArmsTableRow(
                        arm=grid_arm(t, depth, kernel),
                        test="A",
                        statistic=cell.mmd_squared,
                        p_value=cell.p_value,
                        n_events=None,
                        n_baselines=None,
                        headline_p=central_p,
                        reading=arms_reading(cell.p_value, central_p),
                        carrier="central",
                        grid_cell={"T_seconds": t, "depth": depth, "kernel": kernel},
                    )
                )
    return rows


def window_robustness_rows(phase3: Phase3RecordReading) -> list[ArmsTableRow]:
    """Return §6.4's twelve perturbations under each window rule as rows of §8's table.

    §8 lists "Window robustness: Test D, full curve" among its arms, and "Each arm's results enter
    the arms table with the rest" (amendment 2026-11-12); §6.4 runs the twelve "for both rules"
    (amendment 2026-11-25). Each row is read beside its rule's unperturbed p: the central rule's
    ``central_p``, or the period rule's pair (:data:`TEST_D_ROWS_BESIDE`, an open fork). The
    carrying rule's four smallest are the criterion's (:data:`TEST_D_DECIDES`); every other
    perturbation is read by §8's rule (:func:`~gcpsig.supervised.phase3.reports.arms_reading`).
    The unperturbed run is the headline, and no row. A rule with no reading has no rows.

    Raises
    ------
    ValueError
        If :data:`TEST_D_ROWS_BESIDE` is not ``"own_rule"``, the only reading built.
    """
    if TEST_D_ROWS_BESIDE != "own_rule":
        raise ValueError(
            f"TEST_D_ROWS_BESIDE is {TEST_D_ROWS_BESIDE!r}; only Test D rows read beside their own "
            "rule's unperturbed p are built"
        )
    rules: list[tuple[str, float]] = [("central", phase3.decision.central_p)]
    if phase3.period.p is not None:
        rules.append(("period", phase3.period.p))
    rows = []
    for rule, headline_p in rules:
        points = phase3.test_d[rule]
        for label in PERTURBATION_LABELS:
            point = points[label]
            decides = rule == phase3.carrier and label in ROBUSTNESS_LABELS
            blocks = point.n_blocks
            rows.append(
                ArmsTableRow(
                    arm=ARM_WINDOW,
                    test="D",
                    statistic=point.statistic,
                    p_value=point.p_value,
                    n_events=blocks,
                    n_baselines=None if blocks is None else blocks * N_SHADOWS,
                    headline_p=headline_p,
                    reading=TEST_D_DECIDES if decides else arms_reading(point.p_value, headline_p),
                    carrier=rule,
                    perturbation=label,
                )
            )
    return rows


#: The test names of Phase 4's rows.
PHASE4_ENRICHMENT_TEST: Final[str] = "Phase 4 §6.6"
PHASE4_Q_TEST: Final[str] = "Phase 4 Outcome 5 Q"
#: The carrier a Q row states: Q reads the de-seasonalised daily means of the whole field.
PHASE4_Q_CARRIER: Final[str] = "the whole field's daily means"
#: What the table states of Phase 4's rows (amendment 2026-11-12, decision 3).
ARMS_PHASE4_ROWS: Final[str] = (
    "Each of §8's out-of-bound and error-list arms re-runs Phase 4's §6.6 test and Outcome 5's Q "
    "on its own trials, from its own scan, and each enters as two rows. The §6.6 row's statistic is "
    "the min-p's own, the smaller of the two rules' p at the calendar, and its p the min-p over the "
    "whole-week shifts; it is read beside the primary verdict's min-p at §6.6's own decision level, "
    "p < 0.01, since §8 reads an arm as the headline reads its test (amendment 2026-11-26, second "
    "entry). Its carrier is the rule with the smaller own p; each rule's statistic, p and event "
    "count are stated beside the table (phase4_rules). The §6.6 null is the calendar shifted by "
    "whole weeks, so the row has no baselines, and with two rules no one event count. The Q row "
    "carries no p: Q is reported against its band, 18.42, beside the primary verdict's Q, and an arm "
    "or the headline is read as rejecting when its Q is above the band. Neither row decides "
    "anything."
)


def phase4_arm_rows(
    phase4: Phase4Reading, arms: Mapping[str, Phase4ArmReading]
) -> list[ArmsTableRow]:
    """Return Phase 4's rows of §8's table: §6.6's test and Q on each arm given, in §8's order.

    §8 (amendment 2026-11-12, decision 3): the two arms re-run "Phase 4's §6.6 enrichment test, with
    Outcome 5's Box–Pierce Q from the same scan, reported against its band", and "Each arm's results
    enter the arms table with the rest". How each row is read is :data:`ARMS_PHASE4_ROWS`: §6.6's at
    its own 0.01 beside the primary's min-p, and Q against its band beside the primary's Q, by §8's
    one reading (:func:`~gcpsig.supervised.phase3.reports.arms_reading_of`).
    """
    rows = []
    for name in SECTION_8_ARMS:
        if name not in arms:
            continue
        arm = arms[name]
        rows.append(
            ArmsTableRow(
                arm=name,
                test=PHASE4_ENRICHMENT_TEST,
                statistic=min(arm.full_p_value, arm.central_p_value),
                p_value=arm.p_value,
                n_events=None,
                n_baselines=None,
                headline_p=phase4.p_value,
                reading=arms_reading_of(
                    arm.p_value < AGGREGATE_P_THRESHOLD, phase4.p_value < AGGREGATE_P_THRESHOLD
                ),
                carrier=section_6_6_carrier(arm.full_p_value, arm.central_p_value),
            )
        )
        rows.append(
            ArmsTableRow(
                arm=name,
                test=PHASE4_Q_TEST,
                statistic=arm.structure_q,
                p_value=None,
                n_events=None,
                n_baselines=None,
                headline_p=None,
                reading=arms_reading_of(
                    arm.structure_q > arm.structure_q_band,
                    phase4.structure_q > arm.structure_q_band,
                ),
                carrier=PHASE4_Q_CARRIER,
                band=arm.structure_q_band,
                headline_statistic=phase4.structure_q,
            )
        )
    return rows


def _phase4_rules(arms: Mapping[str, Phase4ArmReading]) -> dict[str, Any]:
    """Each Phase-4 arm's two rules, its Q's empty days and its counts, stated beside the table."""
    return {
        name: {
            "full": {
                "statistic": arm.full_statistic,
                "p_value": arm.full_p_value,
                "n_events": arm.full_n_events,
            },
            "central": {
                "statistic": arm.central_statistic,
                "p_value": arm.central_p_value,
                "n_events": arm.central_n_events,
            },
            "structure_empty_days": arm.structure_empty_days,
            "counts": {
                "holdout_size": arm.holdout_size,
                "n_scored": arm.n_scored,
                "n_skipped": arm.n_skipped,
                "n_partial": arm.n_partial,
            },
        }
        for name, arm in sorted(arms.items())
    }


#: Why one of §8's Phase-5 arms on which neither reading ran has no row; its readings' reasons
#: follow (amendment 2026-12-07, second entry).
ARMS_PHASE5_NEITHER_RUN: Final[str] = (
    "Not run: neither of Phase 5's readings has a contrast on this arm, so it has no Phase-5 result "
    "and no row (§6.7, amendment 2026-12-07, second entry). The readings' reasons: "
)
#: The reading of a Phase-5 arm's row beside a headline Phase 5 not run: §8 reads an arm beside
#: the headline, and there is none to read it beside.
ARMS_BESIDE_PHASE5_NOT_RUN: Final[str] = (
    "stated beside no headline: the primary Phase 5 is not run (§6.7, amendment 2026-12-07, second "
    "entry), so §8's reading of an arm beside it does not apply; reported, deciding nothing"
)


def arms_table(
    phase3: Phase3RecordReading,
    phase5: Phase5RecordReading,
    phase4: Phase4Reading,
    phase4_arms: Mapping[str, Phase4ArmReading],
    phase4_arm_refusals: Mapping[str, Phase4ArmRefusalReading] | None = None,
) -> dict[str, Any]:
    """Return §8's arms in one counted table: every arm result, each once.

    Appendix A's "§8 arms" row: "every arm result in one counted table, outside the §12.1 ledger";
    §8: "Every arm result is reported with its statistic and its permutation p, whatever they are,
    in one table that states how many results it holds". The rows, in order:

    1. the Phase-3 record's own: the out-of-bound and error-list arms' Tests A, B and C and the
       active-egg strata run (amendment 2026-11-12, decision 3; §8's strata);
    2. §6.1's 23 combinations beside the headline (:func:`grid_arm_rows`): §8's depth and kernel arms
       at 900 s, and the other three windows, which §8 names arms too (amendment 2026-11-19, third
       entry);
    3. §8's window robustness, Test D's twelve perturbations under each rule
       (:func:`window_robustness_rows`);
    4. Phase 5's joint test on the two arms, read as Phase 3's rows are
       (:func:`gcpsig.supervised.phase3.reports.arms_reading`), beside the primary's decision p;
    5. Phase 4's §6.6 test and Q on each arm whose verdict is given (:func:`phase4_arm_rows`), beside
       the primary Phase-4 verdict's.

    The count is the rows'. An arm §8 refused in Phase 4 is listed refused, with the window, the
    step that met it, its complete sub-paths and the rule (``refused``); it has no row. An arm §8
    refused in Phase 3 is listed refused too, with the window or tile its removal left with no
    complete sub-path, as the Phase-3 record keeps it, and an arm the Phase-3 run was given no
    archive for is listed not run (2026-12-06). An arm with neither a Phase-4 verdict nor a refusal
    is listed not run (:data:`NOT_RUN_PHASE4_ARM`), and what the record does not carry for a row is
    stated (:data:`ARMS_NOT_RECORDED`).
    """
    refusals = dict(phase4_arm_refusals or {})
    rows = [ArmsTableRow(**asdict(row)) for row in phase3.arms]
    rows += grid_arm_rows(phase3)
    rows += window_robustness_rows(phase3)
    headline_p = phase5.primary.p
    # §6.7 (amendment 2026-12-07, second entry): an arm with neither reading run is not run, with
    # its readings' reasons, and has no row; one read alone has its row, its p its reading's own.
    phase5_not_run = dict(phase5.arms_not_run)
    for name, arm in sorted(phase5.arms.items()):
        if arm.p is None or arm.statistic is None or arm.carrier is None:
            why = phase5.readings_not_run[name]
            phase5_not_run[name] = (
                f"{ARMS_PHASE5_NEITHER_RUN}central: {why.central} period: {why.period}"
            )
            continue
        rows.append(
            ArmsTableRow(
                arm=name,
                test="Phase 5 joint",
                statistic=arm.statistic,
                p_value=arm.p,
                n_events=arm.n_events,
                n_baselines=arm.n_baselines,
                headline_p=headline_p,
                reading=(
                    ARMS_BESIDE_PHASE5_NOT_RUN
                    if headline_p is None
                    else arms_reading(arm.p, headline_p)
                ),
                carrier=arm.carrier,
            )
        )
    rows += phase4_arm_rows(phase4, phase4_arms)
    return {
        "count": len(rows),
        "rows": [asdict(row) for row in rows],
        "not_run": {
            "phase3": dict(sorted(phase3.arms_not_run.items())),
            "phase5": dict(sorted(phase5_not_run.items())),
            "phase4": {
                arm: NOT_RUN_PHASE4_ARM
                for arm in SECTION_8_ARMS
                if arm not in phase4_arms and arm not in refusals
            },
        },
        "refused": {
            # §8's refusals in Phase 3: the window or tile each arm's removal left with no complete
            # sub-path, as the record keeps it (2026-12-06).
            "phase3": {arm: dict(why) for arm, why in sorted(phase3.arms_refused.items())},
            # §8's refusals in Phase 5: the window or tile each arm left with fewer than two eggs
            # (amendment 2026-12-06, sixth entry).
            "phase5": {arm: dict(why) for arm, why in sorted(phase5.arms_refused.items())},
            "phase4": {
                arm: {
                    "reason": refusal.reason,
                    "step": refusal.step,
                    "block": refusal.block,
                    "window_start": refusal.window_start,
                    "n_complete": refusal.n_complete,
                    "n_subpaths": refusal.n_subpaths,
                    "rule": refusal.rule,
                }
                for arm, refusal in sorted(refusals.items())
            },
        },
        "not_recorded": dict(ARMS_NOT_RECORDED),
        "grid_rows": ARMS_GRID_ROWS,
        "test_d_rows": ARMS_TEST_D_ROWS,
        "test_d_rows_beside": TEST_D_ROWS_BESIDE,
        "phase4_rows": ARMS_PHASE4_ROWS,
        "phase4_rules": _phase4_rules(phase4_arms),
        "outside_the_ledger": True,
    }


#: What the report states with §8's active-egg strata.
STRATA_DECIDE_NOTHING: Final[str] = (
    "§8's active-egg strata are reported beside its arms and decide nothing: no stratum changes a "
    "§7.1 zone, a §7.2 verdict or a §7.4 outcome (§8, amendment 2026-11-10, sixth entry). Each "
    "event is read against its own matched baselines; events with fewer than 4 active eggs enter "
    "no stratum, and their count is stated (amendment 2026-10-08, fourth entry)."
)


def active_egg_strata_reading(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §8's active-egg strata as the report states them, beside §8's arms.

    The cell they re-read, the run's event count, the events under 4 active eggs with their
    count, and each stratum's counts, statistic, permutation p and §8's reading beside the central
    rule's p, or why it was not run. Every number is the record's, audited by
    :func:`strata_failures`, which holds the p the strata are read beside to the central rule's.
    """
    strata = phase3.strata
    central_p = phase3.decision.central_p
    return {
        "rule": strata.rule,
        "cell": {
            "T_seconds": strata.T_seconds,
            "depth": strata.depth,
            "kernel": strata.kernel,
            "tau": strata.tau,
        },
        "n_events": strata.n_events,
        "below_4": {"n_events": strata.n_below_4, "event_ids": list(strata.below_4)},
        "headline_p": central_p,
        "strata": [
            {
                "label": s.label,
                "lower": s.lower,
                "upper": s.upper,
                "n_events": s.n_events,
                "n_baselines": s.n_baselines,
                "statistic": s.statistic,
                "p_value": s.p_value,
                "reading": None if s.p_value is None else arms_reading(s.p_value, central_p),
                "not_run": s.not_run,
            }
            for s in strata.strata
        ],
        "decides": STRATA_DECIDE_NOTHING,
    }


#: Why each ledger entry the composer leaves unrun was not run.
_NOT_RUN_REASONS: Final[dict[str, str]] = {
    "d2": NOT_RUN_PHASE5_LEDGER,
    "inverse_ipr": NOT_RUN_PHASE5_LEDGER,
    "day_of_week": NOT_RUN_BATTERY_LEDGER,
    "spectral_band": NOT_RUN_BATTERY_LEDGER,
    "lagged_correlation": NOT_RUN_SUPPLEMENTARIES,
    "sub_window_scan": NOT_RUN_SUPPLEMENTARIES,
    "per_category_level1": NOT_RUN_SUPPLEMENTARIES,
    "per_event_distribution": NOT_RUN_SUPPLEMENTARIES,
    "origin_type_stratification": NOT_RUN_SUPPLEMENTARIES,
}


#: Why §12.1's D² entry is not run where the Phase-5 record states D² not run.
NOT_RUN_PHASE5_D2: Final[str] = (
    "Not run: the Phase-5 record states D² not run (§6.7, amendment 2026-12-06, eighth entry: "
    "fewer than two windows on a side of its contrast have a D²; it decides nothing). The record's "
    "reason: "
)


def _phase5_d2_not_run(phase5: Phase5RecordReading) -> dict[str, str]:
    """Why D²'s ledger entry is not run where the primary arm's record states it not run.

    Where the primary's central reading is recorded not run, D² and 1/IPR are not run with it, on
    its reason (amendment 2026-12-07, second entry).
    """
    primary = phase5.readings_not_run.get("primary")
    if primary is not None and primary.central is not None:
        why = NOT_RUN_PHASE5_CENTRAL + primary.central
        return {"d2": why, "inverse_ipr": why}
    values = phase5.ledger_values
    if values is None or values.d2_not_run is None:
        return {}
    return {"d2": NOT_RUN_PHASE5_D2 + values.d2_not_run}


#: §6.7's nonlinear reading, in §6.7's words (amendment 2026-11-28, fifth entry, item 2).
SECTION_6_7_NONLINEAR_RULE: Final[str] = (
    "A present D² beside a null off-diagonal mean therefore indicates coupling in the squared "
    "increments with no linear correlation, whether or not the joint rejects, and a null joint "
    "beside it places that coupling at small magnitude."
)
#: Why the reading is not read where D² is recorded not run; the record's reason follows.
NONLINEAR_NOT_READ_D2: Final[str] = (
    "D² is recorded not run, so there is no D² to read as present (§6.7, amendment 2026-12-06, "
    "eighth entry). The record's reason: "
)
#: Why it is not read where the record states no per-summary test for the central reading: no
#: p for the off-diagonal mean, and none for the joint beside it. A record of the Phase-5 driver's
#: version 2 always states them, so the composer refuses a record without them before this reads.
NONLINEAR_NOT_READ_NO_P: Final[str] = (
    "The record states no per-summary test for this central reading, so the off-diagonal mean's p "
    "and the joint's are absent and neither half can be read (§6.7, amendment 2026-12-07, fourth "
    "entry)."
)
#: §6.7's reading level, α (amendment 2026-12-07, fourth entry; Appendix A, "§6.7 nonlinear
#: reading level"): D² is present at p below it, and the off-diagonal mean and the joint are null
#: at p at or above it, each on the central reading, the joint's own p not doubled. A reading
#: level, not a decision zone: unadjusted for the ledger, and deciding nothing. It is the level the
#: settling run read (docs/phase6_diagnostics.md 2026-11-28).
NONLINEAR_READING_LEVEL: Final[float] = 0.05
#: The reading where its condition holds: §6.7's first clause.
NONLINEAR_COUPLING: Final[str] = (
    "Coupling in the squared increments with no linear correlation: D² is present beside a null "
    "off-diagonal mean, whether or not the joint rejects (§6.7)."
)
#: Added where the joint is null too: §6.7's second clause.
NONLINEAR_SMALL_MAGNITUDE: Final[str] = (
    "The joint is null beside it, which places that coupling at small magnitude (§6.7)."
)
#: The reading where its condition does not hold: D² not present, or the off-diagonal mean not
#: null, or both (``halves`` says which).
NONLINEAR_CONDITION_NOT_HELD: Final[str] = (
    "§6.7's condition does not hold: D² is not present beside a null off-diagonal mean, so the "
    "reading indicates nothing about the kind of coupling."
)
#: What the reading decides.
NONLINEAR_DECIDES: Final[str] = (
    "Nothing: the reading is exploratory, as D² is (§6.7; amendment 2026-11-28, fifth entry, item "
    "2), read at a reading level unadjusted for the ledger's other entries (amendment 2026-12-07, "
    "fourth entry), and gates no §7.4 outcome (§12.1)."
)


def nonlinear_reading(
    values: Phase5LedgerValues | None,
    tests: Phase5SummaryTests | None,
    *,
    central_not_run: str | None = None,
) -> dict[str, Any]:
    """Return §6.7's nonlinear reading of one arm's central reading, or why it is not stated.

    §6.7 (amendment 2026-11-28, fifth entry): "A present D² beside a null off-diagonal mean
    therefore indicates coupling in the squared increments with no linear correlation, whether or
    not the joint rejects, and a null joint beside it places that coupling at small magnitude."

    Its level (amendment 2026-12-07, fourth entry; Appendix A, "§6.7 nonlinear reading level"),
    :data:`NONLINEAR_READING_LEVEL`, on the central reading, where D²'s contrast is read:

    - **D² present** where its event-versus-baseline p is below the level;
    - **the off-diagonal mean null** where its own p, §6.7's per-summary test on the same windows
      (``tests``), is at or above it;
    - **the joint null** where the central reading's own joint p (``tests.joint_p``, the RBF
      headline), not doubled, is at or above it. Phase 5's carrying reading (twice the smaller of
      the central and period p's) is not this p: the qualifier describes the size of the coupling
      on the readings D² shares.

    Where D² is present and the off-diagonal mean null, the reading is
    :data:`NONLINEAR_COUPLING`, whether or not the joint rejects, followed by
    :data:`NONLINEAR_SMALL_MAGNITUDE` where the joint is null too; otherwise it is
    :data:`NONLINEAR_CONDITION_NOT_HELD`. It is a reading level, not a decision zone: unadjusted
    for the ledger, and the reading, like D², decides nothing (:data:`NONLINEAR_DECIDES`).

    It is not stated (``read`` false, ``reading`` ``None``) where D² is recorded not run, with the
    record's reason (:data:`NONLINEAR_NOT_READ_D2`), or where the record states no per-summary
    test for the central reading (:data:`NONLINEAR_NOT_READ_NO_P`), both in that order where both
    hold; or where the central reading itself is recorded not run (``central_not_run``, its
    reason), which reads neither D² nor a per-summary test (:data:`NOT_RUN_PHASE5_CENTRAL`;
    amendment 2026-12-07, second entry).

    Parameters
    ----------
    values
        One arm's D² and 1/IPR as the composer read them from its central block
        (:func:`phase5_exploratory`); ``None`` exactly where the central reading is not run.
    tests
        The same central block's per-summary tests and joint p (:func:`_summary_tests`), or
        ``None`` where the record states none.
    central_not_run
        The record's reason the central reading is not run, or ``None`` where it ran.

    Returns
    -------
    dict
        ``read``; ``reading`` (the sentence stated, or ``None``); ``halves`` (``d2_present``,
        ``offdiagonal_mean_null`` and ``joint_null``, or ``None``); ``p_values`` (the three p's
        read, ``None`` each where absent); ``level``; ``rule``
        (:data:`SECTION_6_7_NONLINEAR_RULE`); ``why_not_read`` (the reasons, in order, empty where
        it is stated) and ``decides``.

    References
    ----------
    docs/pre_registration.md §6.7 (the D² paragraph), §12.1 and Appendix A; docs/amendments.md
    2026-11-28 (fifth entry), 2026-12-06 (eighth entry) and 2026-12-07 (fourth entry);
    docs/phase6_diagnostics.md 2026-11-28.
    """
    level = NONLINEAR_READING_LEVEL
    if (values is None) != (central_not_run is not None):
        raise ValueError("D² and 1/IPR are read exactly where the central reading ran")
    if values is None:
        return {
            "read": False,
            "reading": None,
            "halves": None,
            "p_values": {"d2": None, "offdiagonal_mean": None, "joint": None},
            "level": level,
            "rule": SECTION_6_7_NONLINEAR_RULE,
            "why_not_read": [NOT_RUN_PHASE5_CENTRAL + str(central_not_run)],
            "decides": NONLINEAR_DECIDES,
        }
    offdiagonal_p = None if tests is None else tests.tests["offdiagonal_mean"].p
    joint_p = None if tests is None else tests.joint_p
    why: list[str] = []
    if values.d2_not_run is not None:
        why.append(NONLINEAR_NOT_READ_D2 + values.d2_not_run)
    if tests is None:
        why.append(NONLINEAR_NOT_READ_NO_P)
    stated: dict[str, Any] = {
        "read": False,
        "reading": None,
        "halves": None,
        "p_values": {"d2": values.d2_p, "offdiagonal_mean": offdiagonal_p, "joint": joint_p},
        "level": level,
        "rule": SECTION_6_7_NONLINEAR_RULE,
        "why_not_read": why,
        "decides": NONLINEAR_DECIDES,
    }
    if why or values.d2_p is None or offdiagonal_p is None or joint_p is None:
        return stated
    halves = {
        "d2_present": values.d2_p < level,
        "offdiagonal_mean_null": offdiagonal_p >= level,
        "joint_null": joint_p >= level,
    }
    if halves["d2_present"] and halves["offdiagonal_mean_null"]:
        reading = NONLINEAR_COUPLING
        if halves["joint_null"]:
            reading += " " + NONLINEAR_SMALL_MAGNITUDE
    else:
        reading = NONLINEAR_CONDITION_NOT_HELD
    return {**stated, "read": True, "reading": reading, "halves": halves}


def _battery_refusals(battery: BatteryRecordReading) -> dict[str, str]:
    """Why §6.9.5's or §6.9.6's entry is not run where the battery's run refused it: its reason."""
    refused = {
        "day_of_week": battery.day_of_week_refused,
        "spectral_band": battery.spectral_band_refused,
    }
    return {key: REFUSED_BATTERY_LEDGER + why for key, why in refused.items() if why is not None}


def ledger_report(
    ledger: MultipleComparisonLedger, *, not_run_reasons: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """Return the ledger as the report states it: every entry, its count, and why each is not run.

    ``not_run_reasons`` overrides the composer's own reasons, entry by entry: the supplementaries'
    record states why it did not run what it did not run.

    Raises
    ------
    ValueError
        If an entry is not run and no reason for it is known here: a new producer the composer
        does not feed would otherwise be listed with no account of why.
    """
    reasons = {**_NOT_RUN_REASONS, **(not_run_reasons or {})}
    entries = []
    for entry in ledger.entries:
        row = _plain(asdict(entry))
        if entry.state is EntryState.NOT_RUN:
            if entry.key not in reasons:
                raise ValueError(f"ledger entry {entry.key} is not run, and no reason is known")
            row["why_not_run"] = reasons[entry.key]
        entries.append(row)
    return {
        "entries": entries,
        "total_entry_count": ledger.total_entry_count,
        "count_is_complete": ledger.count_is_complete,
        "unread_sources": list(ledger.unread_sources),
    }


def _plain(value: object) -> Any:
    """``value`` as JSON's types: enums by value, tuples as lists, mappings' keys as strings."""
    if isinstance(value, Enum):
        return _plain(value.value)
    if isinstance(value, dict):
        return {str(_plain(k)): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return _plain(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def reported_outcome_report(reported: ReportedOutcome) -> dict[str, Any]:
    """Return the outcome and its standing as the report states them.

    Beside the outcome, what §7.4, §7.5 and §7.7 have stated with it, each named: a §7.5 routing's
    reason and label (mixed or unanticipated patterns) and its base pattern; the named outcomes a
    §7.5 pattern satisfies together (Outcomes 8 and 13); Outcome 5's criterion, carried beside
    every outcome (amendment 2026-11-13, second entry); whether Phase 4 corroborated a rejection;
    and whether the §6.9 battery overlay is owed on it, which the report's ``battery_attribution``
    applies (:func:`battery_attribution_report`). The assembly's whole result is under ``base``.
    """
    base = reported.base
    return {
        "outcome": None if base.outcome is None else int(base.outcome),
        "outcome_name": None if base.outcome is None else base.outcome.name,
        "undetermined": base.undetermined,
        "section_7_5": base.section_7_5,
        "section_7_5_label": base.section_7_5_label,
        "base_pattern": None if base.base_pattern is None else int(base.base_pattern),
        "satisfied_outcomes": [int(o) for o in base.satisfied_outcomes],
        "outcome_5_criterion_q_above_band": base.phase4_q_above_band,
        "phase4_corroborated": base.phase4_corroborated,
        "battery_overlay_applies": base.battery_overlay_applies,
        "standing": reported.standing.value,
        "demoted_by": list(reported.demoted_by),
        "unreachable_reasons": list(reported.unreachable_reasons),
        "standing_undetermined": reported.undetermined,
        "failed_controls": list(reported.failed_controls),
        "section_7_5_readings": _plain([asdict(r) for r in reported.section_7_5_readings]),
        "base": _plain(asdict(base)),
    }


# --------------------------------------------------------------------------------- the report


def phase4_arm_failures(
    inputs: MainSetInputs, phase4: Phase4Reading
) -> tuple[dict[str, Phase4ArmReading], list[str]]:
    """Read §8's Phase-4 arms' verdicts; return them by arm, and every reason one cannot be read.

    Each must pass its own reader (:func:`gcpsig.controls.phase4_arms.read_arm_verdict`); one
    verdict an arm; and each must be tied to the Phase-4 verdict given here: composed beside it, by
    its sha256, with its two unscored counts (§6.6's scored window is read on the primary analysis's
    cells, so an arm's counts are the primary's). The commit is :func:`commit_failures`' (every
    input at one commit) and the reader's (the arm's primary verdict at the arm's own), so the arm's
    primary verdict is at the Phase-4 verdict's commit without a check here; the tie to R is
    :func:`commit_failures`' too.
    """
    readings: dict[str, Phase4ArmReading] = {}
    failures: list[str] = []
    for doc in inputs.phase4_arms:
        try:
            arm = read_arm_verdict(doc.document)
        except ValueError as refused:
            failures.append(f"{doc.path}: {refused}")
            continue
        if arm.arm in readings:
            failures.append(f"{doc.path}: a second verdict of the {arm.arm} arm")
            continue
        if arm.primary_verdict_sha256 != inputs.phase4.sha256:
            failures.append(
                f"{doc.path}: the {arm.arm} arm was composed beside the Phase-4 verdict "
                f"{arm.primary_verdict_sha256}, not the one given ({inputs.phase4.sha256})"
            )
        if (arm.n_skipped, arm.n_partial) != (phase4.n_skipped, phase4.n_partial):
            failures.append(
                f"{doc.path}: the {arm.arm} arm leaves {arm.n_skipped} and {arm.n_partial} windows "
                f"unscored, the Phase-4 verdict {phase4.n_skipped} and {phase4.n_partial}"
            )
        readings[arm.arm] = arm
    return readings, failures


def phase4_arm_refusal_failures(
    inputs: MainSetInputs, verdicts: Mapping[str, Phase4ArmReading]
) -> tuple[dict[str, Phase4ArmRefusalReading], list[str]]:
    """Read §8's Phase-4 arms' refusal records; return them by arm, and every reason one cannot be read.

    Each must pass its own reader (:func:`gcpsig.controls.phase4_arms.read_arm_refusal`); one record
    an arm, and none for an arm whose verdict is given (``verdicts``, :func:`phase4_arm_failures`'):
    a refused arm has no result; and each must be tied to the Phase-4 verdict given here, refused
    beside it, by its sha256. The commit and the tie to R are :func:`commit_failures`', as an arm
    verdict's are.
    """
    readings: dict[str, Phase4ArmRefusalReading] = {}
    failures: list[str] = []
    for doc in inputs.phase4_arm_refusals:
        try:
            refusal = read_arm_refusal(doc.document)
        except ValueError as refused:
            failures.append(f"{doc.path}: {refused}")
            continue
        if refusal.arm in readings:
            failures.append(f"{doc.path}: a second refusal record of the {refusal.arm} arm")
            continue
        if refusal.arm in verdicts:
            failures.append(
                f"{doc.path}: the {refusal.arm} arm is given both a verdict and a refusal record"
            )
        if refusal.primary_verdict_sha256 != inputs.phase4.sha256:
            failures.append(
                f"{doc.path}: the {refusal.arm} arm was refused beside the Phase-4 verdict "
                f"{refusal.primary_verdict_sha256}, not the one given ({inputs.phase4.sha256})"
            )
        readings[refusal.arm] = refusal
    return readings, failures


def _centrals_not_run(phase5: Phase5RecordReading) -> dict[str, str]:
    """Each arm's reason its central reading is recorded not run, by arm (2026-12-07, second)."""
    return {name: r.central for name, r in phase5.readings_not_run.items() if r.central is not None}


def _phase5_not_run_text(phase5: Phase5RecordReading) -> str:
    """Why Phase 5 is reported not run: :data:`PHASE5_NOT_RUN` and the primary's two reasons."""
    primary = phase5.readings_not_run["primary"]
    return f"{PHASE5_NOT_RUN}central: {primary.central} period: {primary.period}"


def disclosure_failures(inputs: MainSetInputs, disclosed: Mapping[str, Any]) -> list[str]:
    """Return each released run that does not say of check 2's failure what ``disclosed`` says.

    §11 has every report of a result of Phases 3 to 5 say it, and a run's record carries what its
    hold returned (``phase1_verdict``). ``disclosed`` is the hold's on the release beside the Phase-1
    verdict given here, that release's sha256 with it, so a run released on another is refused.
    """
    failures = []
    for name in _released_runs(inputs):
        seen = getattr(inputs, name).document.get("phase1_verdict")
        said = seen.get("failure_disclosed") if isinstance(seen, dict) else None
        if said != disclosed:
            failures.append(f"{name} does not say of check 2's failure what the release given says")
    return failures


def outcome_2_as_disclosed(
    reported: ReportedOutcome, disclosed: Mapping[str, Any], *, reproduced: bool
) -> ReportedOutcome:
    """Return ``reported`` with an Outcome 2 worded as §7.4 words it where check 2 still fails.

    §7.4's Outcome 2 is a clean null with the published result reproduced by §11's two checks, "or,
    where check 2 still fails when the hold ends under §11's rules, not reproduced to its band, which
    the report says beside both composites". The registered assembly knows the first wording alone
    and gives it as the outcome's basis, so the basis is replaced where check 2 fails (``reproduced``
    is the Phase-1 verdict's). Any other outcome is unchanged.
    """
    if reproduced or reported.base.outcome is not BaseOutcome.FULL_NULL:
        return reported
    check = disclosed["check_2"]
    basis = (
        "§7.4 Outcome 2 — all tests clean null, and the published result not reproduced to its "
        f"band: §11's check 2 gives {check['pipeline_composite']:.3f} against "
        f"{check['published_composite']:.3f}, with a limit of {check['band']} (scope: §6.8.7 and "
        "§7.8-A4 — a null is evidence against window-concentrated effects only)"
    )
    return replace(reported, base=replace(reported.base, basis=basis))


def compose_outcome_report(inputs: MainSetInputs) -> dict[str, Any]:
    """Read every input, audit it, and return the §7.4 outcome report.

    The order: the registered values' R, and K's battery-test demotions against its surviving tests
    (:func:`lock_in_test_failures`) and its phase demotions of their form
    (:func:`~gcpsig.supervised.lock_in_demotions.phase_demotions_problem`); the inputs' commits
    and their tie to R (:func:`commit_failures`); the Phase-1 hold at that commit; Phases 3 and 5
    against K's registered values; Phase 4's two verdicts by their own readers, and §8's Phase-4 arms' verdicts
    and refusal records tied to the first (:func:`phase4_arm_failures`,
    :func:`phase4_arm_refusal_failures`); Phase 5's period events against Phase 3's; the
    supplementaries' and the battery's records where given, each tied to Phases 3 and 5
    (:func:`supplementaries_tie_failures`, :func:`battery_tie_failures`); §6.6's day-of-year
    diagnostic's record where given (:func:`day_of_year_record_failures`); then the assembly
    (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`) with the gate's demotions, §7.7's
    attribution on it (:func:`battery_attribution_report`), and the readings reported beside it.

    Raises
    ------
    OutcomeInputError
        If an input cannot be vouched for (``source`` names which), or the registered values are
        not tied to R.
    Phase1HoldError
        If the hold has not ended on the Phase-1 verdict given and the release beside it (§11's three
        conditions, amendment 2026-12-27, second entry), or either was written at another commit.
    ValueError
        From the assembly, if the gate's record is not one the gate writes or does not permit
        lock-in (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`).
    """
    if inputs.registered.registration_commit != inputs.registration:
        raise OutcomeInputError(
            "lock_in",
            [
                f"registered.yaml is tied to R {inputs.registered.registration_commit}, not "
                f"{inputs.registration}"
            ],
        )
    disagree = lock_in_test_failures(
        inputs.lock_in, surviving_tests=inputs.registered.battery.surviving_tests
    )
    phases = phase_demotions_problem(
        inputs.lock_in.demoted_phases,
        inputs.lock_in.demoted_phase_reasons,
        inputs.lock_in.demoted_by,
    )
    if phases is not None:
        disagree.append(f"the gate's phase demotions are not of their form: {phases}")
    if disagree:
        raise OutcomeInputError("lock_in", disagree)
    tied = commit_failures(inputs)
    if tied:
        raise OutcomeInputError("inputs", tied)
    commit = str(inputs.phase1.document["git_commit"])
    hold = require_disclosed_release(inputs.phase1.path, git_head=commit)
    if hold["sha256"] != inputs.phase1.sha256:
        raise Phase1HoldError(f"the Phase-1 hold: {inputs.phase1.path} changed since it was read")
    disclosed: dict[str, Any] = hold["failure_disclosed"]
    unsaid = disclosure_failures(inputs, disclosed)
    if unsaid:
        raise OutcomeInputError("inputs", unsaid)
    phase1: Phase1Reading = read_phase1_verdict(inputs.phase1.document)
    phase3 = read_phase3_record(
        inputs.phase3.document, config=Phase3Config.from_registered(inputs.registered)
    )
    phase5 = read_phase5_record(
        inputs.phase5.document, config=Phase5Config.from_registered(inputs.registered)
    )
    try:
        phase4: Phase4Reading = read_phase4_verdict(inputs.phase4.document)
    except ValueError as refused:
        raise OutcomeInputError("phase4", [str(refused)]) from None
    # Its commit is the runs' (commit_failures); the rest of its identity, its label and its
    # reading are read_clone_verdict's audit (clone_verdict_failures).
    try:
        clone: Phase4CloneReading = read_clone_verdict(inputs.phase4_clone.document)
    except ValueError as refused:
        raise OutcomeInputError("phase4_clone", [str(refused)]) from None
    phase4_arms, refused_arms = phase4_arm_failures(inputs, phase4)
    phase4_arm_refusals, refused_records = phase4_arm_refusal_failures(inputs, phase4_arms)
    if refused_arms or refused_records:
        raise OutcomeInputError("phase4_arms", [*refused_arms, *refused_records])
    if phase5.period_event_ids != phase3.period_event_ids:
        raise OutcomeInputError(
            "phase5",
            [
                "its period-rule events are not Phase 3's: the two build the rule's blocks through "
                "one helper from one span and registry, so one of them read another"
            ],
        )
    # One era decision for both phases' §4.5 matches (§10; amendment 2026-12-06, fourth entry).
    era = era_record_failures(
        inputs.phase3.document.get("era_check"), inputs.phase5.document.get("era_check")
    )
    if era:
        raise OutcomeInputError("phase5", era)
    # ... on a freeze cut at K's E: each run's hold compared it with its own --registered file's.
    cut = era_cut_failures(
        inputs.phase3.document.get("era_check"), inputs.registered.era_check.epoch_count
    )
    if cut:
        raise OutcomeInputError("phase3", cut)
    supplementaries = _supplementaries_of(inputs, phase3, phase5)
    battery = _battery_of(inputs, phase3, phase5)
    day_of_year = (
        None
        if inputs.day_of_year is None
        else read_day_of_year_record(inputs.day_of_year.document, registered=inputs.registered)
    )

    # §6.7 (amendment 2026-12-07, second entry): with neither reading run, Phase 5 is reported not
    # run and §7's outcomes read it as §10 reads a Phase 5 demoted by its own Type-I control: the
    # gate's own demotion, Phase 5 and the outcomes read through it, applied to the gate's record,
    # so every reader below reads it as it reads the gate's (no second routing). Its zone is §7.4's
    # reading of a Phase 5 not run, which routes as no verdict.
    lock_in: LockInRecord = inputs.lock_in
    if phase5.not_run:
        lock_in = with_phase_demotion(
            inputs.lock_in,
            phase=PHASE_5,
            key=PHASE5_NOT_RUN_KEY,
            reason=_phase5_not_run_text(phase5),
            outcomes=OUTCOMES_READ_THROUGH_PHASE5,
        )
    reported = assemble_reported_outcome(
        OutcomeInputs(
            verdict=phase3.verdict,
            test_a_zone=phase3.test_a_zone,
            test_b_zone=phase3.test_b_zone,
            test_c_zone=phase3.test_c_zone,
            locus=phase3.locus,
            phase4_enrichment=phase4.enrichment,
            phase4_event_independent_anomalies=phase4.event_independent_anomalies,
            phase5=phase5.zone.resolution,
            genuineness_gate=phase3.genuineness_gate,
            # Outcome 2's second conjunct holds either way once the hold has ended under §11's rules
            # (§7.4, amendment 2026-12-27); outcome_2_as_disclosed gives the wording.
            phase1_integrity_reproduced=True,
        ),
        lock_in,
    )
    reported = outcome_2_as_disclosed(reported, disclosed, reproduced=phase1.reproduced)
    # §7.7's overlay, read once: the report states it and the ledger labels its entry from it.
    battery_attribution = battery_attribution_report(reported, battery, inputs.registered, lock_in)
    ledger = assemble_ledger(
        phase5=phase5.ledger_values,
        day_of_week=None if battery is None else battery.day_of_week,
        spectral_band=None if battery is None else battery.spectral_band,
        lagged_correlation=None if supplementaries is None else supplementaries.lagged_correlation,
        lagged_correlation_period=None
        if supplementaries is None
        else supplementaries.lagged_correlation_period,
        sub_window_scan=None if supplementaries is None else supplementaries.sub_window_scan,
        per_category_level1=None,
        per_event_distribution=None
        if supplementaries is None
        else supplementaries.per_event_distribution,
        origin_type_stratification=None,
        battery_demotions=lock_in.demoted_tests,
        # The owner's decision of 2026-12-06: a primary test the run left out is an entry, with
        # the reason its record states (a failed dataset, §6.9.9 not evaluable, K's demotion).
        battery_left_out=None if battery is None else battery.left_out,
        reported=reported,
        # Fork B: an outcome §7.7's rules 1 to 3 attribute is entered under its own number.
        attributed=attributed_outcome_standing(reported, battery, inputs.registered, lock_in),
        # The ninth entry: Outcome 9 stated beside the §7.5 mixed pattern a substantial residual
        # makes, which the report states as outcome_beside, is labelled so in the ledger.
        attributed_beside_section_7_5=battery_attribution.get("outcome_beside") is not None,
    )
    outcome_13 = (
        outcome_13_reading(phase3.period, phase4)
        if _satisfies(reported, BaseOutcome.LABEL_FREE_ENRICHMENT)
        else {"reported": False, "why": "Outcome 13's pattern is not satisfied"}
    )
    return {
        "schema_version": OUTCOME_REPORT_SCHEMA_VERSION,
        "registration_commit": inputs.registration,
        "calibration_commit": inputs.calibration,
        "run_commit": commit,
        "inputs": {
            name: {"path": str(doc.path), "sha256": doc.sha256}
            for name, doc in (
                ("phase1", inputs.phase1),
                ("phase3", inputs.phase3),
                ("phase4", inputs.phase4),
                ("phase4_clone", inputs.phase4_clone),
                ("phase5", inputs.phase5),
                *(
                    (("supplementaries", inputs.supplementaries),)
                    if inputs.supplementaries is not None
                    else ()
                ),
                *((("battery", inputs.battery),) if inputs.battery is not None else ()),
                *((("day_of_year", inputs.day_of_year),) if inputs.day_of_year is not None else ()),
                *_phase4_arm_documents(inputs),
            )
        },
        # §11: what every report says of check 2's failure, first.
        "phase1_failure_disclosed": disclosed,
        "outcome": reported_outcome_report(reported),
        # §7.7: the battery's overlay on a base Outcome 1, 4, 6, 8 or 12, or why it is not applied.
        "battery_attribution": battery_attribution,
        # §10: the primary battery tests the lock-in gate demoted at K, naming its keys.
        "battery_test_demotions": battery_test_demotions_report(lock_in),
        # §10: the phases the lock-in gate demoted at K, with the failure stated beside each, and
        # Phase 5 where it is not run (amendment 2026-12-07, second entry).
        "phase_demotions": phase_demotions_report(lock_in),
        "outcome_13_reading": outcome_13,
        "phase1": _plain(asdict(phase1)),
        # §10's §7.8-D2 bullet: the era decision, and, where the era match was adopted, that the
        # null controls calibrated the unrestricted match (review round 5, K3).
        "era_check": era_check_report(inputs.phase3.document["era_check"]),
        "phase3": {
            "verdict": phase3.verdict.value,
            "zones": {
                "A": phase3.test_a_zone.value,
                "B": phase3.test_b_zone.value,
                "C": phase3.test_c_zone.value,
            },
            "window_robust": phase3.window_robust,
            "locus": None if phase3.locus is None else phase3.locus.value,
            "carrier": phase3.carrier,
        },
        "phase4": _plain(asdict(phase4)),
        # §6.6, beside its test: the day-of-year diagnostic, deciding nothing, or why it is not run.
        "day_of_year": day_of_year_report(day_of_year),
        # §6.8 item 5 (a-iv) and (c): the main-set clone's scan, reported beside Outcome 5.
        "phase4_clone": _plain(asdict(clone)),
        # §7.4's preamble: Phase 5's zone, p and joint-RBF MMD², whichever zone it is.
        "phase5": {
            **_plain(asdict(phase5.zone)),
            "carrier": phase5.primary.carrier,
            # §6.7: Phase 5 not run where neither of the primary's readings ran, and each arm's
            # readings recorded not run, with their reasons (amendment 2026-12-07, second entry).
            "not_run": _phase5_not_run_text(phase5) if phase5.not_run else None,
            "readings_not_run": {
                name: {"central": r.central, "period": r.period}
                for name, r in phase5.readings_not_run.items()
            },
            # §6.7: each summary's p, beside the joint test, for every arm's central reading:
            # stated, deciding nothing (SUMMARY_TESTS_DECIDE); not run beside a central reading
            # not run.
            "summary_tests": {
                **{
                    name: _plain(summary_tests_report(tests))
                    for name, tests in phase5.summary_tests.items()
                },
                **{
                    name: {"not_run": NOT_RUN_PHASE5_CENTRAL + why}
                    for name, why in _centrals_not_run(phase5).items()
                },
            },
            **(
                {"not_in_record": ["second_moment (D²)", "diagnostics (1/IPR)"]}
                if phase5.ledger_values is None and "primary" not in _centrals_not_run(phase5)
                else {
                    # The primary arm's are the ledger's two entries; §8's arms' are reported
                    # beside them and, as the arms are, outside the §12.1 ledger. A central
                    # reading not run has neither, and says so.
                    "second_moment_and_diagnostics": (
                        _plain(asdict(phase5.ledger_values))
                        if phase5.ledger_values is not None
                        else {
                            "not_run": NOT_RUN_PHASE5_CENTRAL + _centrals_not_run(phase5)["primary"]
                        }
                    ),
                    "arms_second_moment_and_diagnostics": {
                        **{name: _plain(asdict(v)) for name, v in phase5.arms_exploratory.items()},
                        **{
                            name: {"not_run": NOT_RUN_PHASE5_CENTRAL + why}
                            for name, why in _centrals_not_run(phase5).items()
                            if name != "primary"
                        },
                    },
                    # §6.7's nonlinear reading beside D², each arm's as the primary's, on its
                    # central reading at §6.7's reading level (amendment 2026-12-07, fourth
                    # entry): exploratory, deciding nothing.
                    "nonlinear_reading": nonlinear_reading(
                        phase5.ledger_values,
                        phase5.summary_tests.get("primary"),
                        central_not_run=_centrals_not_run(phase5).get("primary"),
                    ),
                    "arms_nonlinear_reading": {
                        **{
                            name: nonlinear_reading(v, phase5.summary_tests.get(name))
                            for name, v in phase5.arms_exploratory.items()
                        },
                        **{
                            name: nonlinear_reading(None, None, central_not_run=why)
                            for name, why in _centrals_not_run(phase5).items()
                            if name != "primary"
                        },
                    },
                    # §6.7: the number of D² pairs left out, per window, for every arm.
                    "d2_pairs_left_out": {
                        name: d2_pairs_left_out_report(counts)
                        for name, counts in phase5.d2_pairs_left_out.items()
                    },
                }
            ),
            # §6.7: each arm's eggs left out of its windows' matrices (amendment 2026-12-06,
            # sixth entry).
            "eggs_left_out": {
                name: eggs_left_out_report(counts) for name, counts in phase5.eggs_left_out.items()
            },
            # §6.7: each arm's windows and tiles left with fewer than two Phase-5 eggs, which the
            # primary reading leaves out of its contrast (amendment 2026-12-06, eighth entry).
            "windows_left_out": {
                name: windows_left_out_report(counts)
                for name, counts in phase5.windows_left_out.items()
            },
        },
        "outcome_8_reading": outcome_8_reading(reported, phase3, inputs.registered),
        # §7.4: S beside the verdict whenever Test A rejects, deciding nothing.
        "signed_shift_reading": signed_shift_reading(reported, phase3),
        "outcome_11_reading": outcome_11_reading(reported),
        "locus_reading": locus_reading(phase3),
        "test_a_grid": grid_reading(phase3, inputs.registered),
        "tau_rung": tau_rung_reading(phase3),
        "lag_reading": lag_reading(phase3),
        "genuineness_gate": gate_axes(phase3),
        "arms": arms_table(phase3, phase5, phase4, phase4_arms, phase4_arm_refusals),
        "active_egg_strata": active_egg_strata_reading(phase3),
        # §7.8: exploratory, descriptive, gating no §7.4 outcome.
        "supplementaries": supplementaries_report(supplementaries),
        "ledger": ledger_report(
            ledger,
            not_run_reasons={
                **({} if supplementaries is None else supplementaries.not_run),
                **({} if battery is None else _battery_refusals(battery)),
                **_phase5_d2_not_run(phase5),
            },
        ),
    }


def write_outcome_report(report: Mapping[str, Any], path: Path) -> dict[str, Any]:
    """Write the report once and read it back; return what was read.

    Raises
    ------
    FileExistsError
        If ``path`` exists: the report is written once.
    RuntimeError
        If the file read back is not the report written.
    """
    text = json.dumps(_plain(dict(report)), indent=2, sort_keys=True) + "\n"
    with Path(path).open("x", encoding="utf-8") as handle:
        handle.write(text)
    back: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    if back != json.loads(text):
        raise RuntimeError(f"{path} does not read back as the report written")
    return back
