"""Lock-in verdict aggregator.

Reads every verdict JSON file produced by the Phase 6 / §9 calibration
runners and assembles a single :class:`LockInVerdict` describing whether
OSF lock-in is permitted, which §7.4 named outcomes remain confirmatory,
and — if lock-in is refused — exactly why.

The aggregator is the structural counterpart to the runner-kwarg
discipline noted in ``docs/phase6_diagnostics.md`` 2026-05-14: each
runner's verdict file echoes the kwargs it actually consumed, and this module compares those
echoes against the registered values (:data:`PREREGISTERED_DEFAULTS`, built from runner defaults
and Appendix A) and reads each control's success predicate. A runner's default is not always the
registered value: the event-set producers default to ``sub_window_tau=None``, the retired
whole-window construction, which the audit refuses. The gate is a function of the verdict files
and the registration commit R. Each verdict's import manifest must name R's blobs (amendment
2026-11-13, third entry). That replaced a rule on the locked config's mtime, which depended on
filesystem granularity and inverted §9's order (verdicts first, then ``registered.yaml``; review
finding K8). After K the gate reads ``registered.yaml`` with the lock record, and every value in it
must be what its producer's verdict gives
(:func:`~gcpsig.controls.runners.registered_writer.check_registered`; ``s1-registered-values``).

Since 2026-09-25 the gate implements §10's map (amendment 2026-09-25, fourth entry): a Phase-3
calibration failure blocks lock-in, the other §6.8 failures make the dependent §7.4 outcomes
unreachable as confirmatory outcomes, and the §9.1/§9.2/§6.8.3 gates are read from the
event-set calibration's verdict, not the legacy per-small-set sweep.

Scope of this chunk
-------------------
* Aggregation logic only. A future ``gcpsig calibrate-aggregate`` CLI
  may wrap :func:`aggregate_verdicts` thinly; this module deliberately
  contains no CLI surface.
* Operates on already-written verdict files. The aggregator does not
  itself run any calibration.

Decision-flow summary
---------------------
``aggregate_verdicts`` evaluates the refusal conditions, the content-based blocking gates,
and the pass-through (outcome-demoting) gates, in that order. Each finding is emitted into
:attr:`LockInVerdict.lock_in_failure_reasons` with a severity prefix:

* ``"REFUSAL: ..."`` — blocks lock-in (refusal condition).
* ``"BLOCKING: ..."`` — blocks lock-in (content gate).
* ``"WARNING: ..."`` — does **not** block lock-in. Most name a demoted §7.4 outcome (a
  pass-through gate failed or is missing, or the outcome's infrastructure is not built); the
  rest record a reported finding (§6.8(v), §6.8.5(b), §6.8 item 3's generators (i) and (iv)),
  §6.8(v)(a)'s per-summary breakdown,
  §7.7's attribution caveat for a reachable Outcome 8, a recognised verdict that gates
  nothing, or §6.8.7's period reading, which gates nothing and is reported when it reads and
  warned of when it is missing or does not (amendment 2026-11-30, third entry).

``lock_in_permitted`` is the conjunction of "no ``REFUSAL:``" and
"no ``BLOCKING:``" — ``WARNING:`` entries are informational only.
Surfacing demotions in the same list means an all-pass-but-everything-
demoted run no longer looks deceptively clean: ``lock_in_permitted`` may
be ``True`` while ``lock_in_failure_reasons`` carries explicit per-
outcome WARNING entries the operator must reckon with.

1. **Refusal conditions** — any of these forces
   ``lock_in_permitted = False`` regardless of the rest:

   - any verdict's ``git_commit`` is
     :data:`gcpsig.controls.runners._verdict.GIT_COMMIT_UNAVAILABLE`, or is not a non-empty string;
   - any verdict's audited config values deviate from the runner's
     pre-registered ``DEFAULT_*`` (see :data:`PREREGISTERED_DEFAULTS`);
   - a §6.8.1, §6.8.2 or §6.8.5 verdict lacks ``synthetic_stand_in: false``;
   - a Phase-4 verdict is not a declared stand-in: the real Phase-4 run analyses the main set,
     which the Lock-in clause allows only after lock-in (amendment 2026-10-02);
   - a §6.8.5 verdict's grid is not the main set's whole days, or its calendar is not the
     registered one (amendment 2026-10-02, first and third entries);
   - a §6.8.5 verdict's ``type_i.passed`` disagrees with its recorded counts under the registered
     rule, or a composed part, the fitted response among them, names no computing commit
     (amendment 2026-10-02, fourth and sixth entries);
   - a verdict's ``control_id`` is unknown;
   - §6.8.1/§6.8.2 ran fewer than 200 replicates; §6.8.2's event dates leave the tuning set or
     run backwards; a Test-A control, the set-level §6.8(v) control, or the event-set verdict's
     final curve or threshold ran at a c other than the §9.1-selected one; or any other Monte
     Carlo count is under the resolution rule's floor (amendment 2026-09-25, eighth entry);
   - the event-set verdict's §9.1 selection or §9.2 threshold was not measured at the ρ* of the
     curve it belongs to; a curve's points are not its registered grid (the event-set curves, and
     the set-level §6.8(v) curve and dual pole); or a §9 effect-size floor is missing, off its ρ or
     c, or under its count or median rule (amendment 2026-09-25, ninth entry);
   - once the registration commit R is recorded, a verdict whose import manifest is missing, was
     written from a dirty tree, names no driver of the repository's (review round 4, K3), or names
     a blob other than R's for a module it imported or for its driver (amendment 2026-11-13, third
     entry);
   - after K (``lock_record`` given), a verdict directory that is not the record's, and a
     ``registered.yaml`` value that is not what its producer's verdict gives, that no producer
     gives, or a file tied to another R than the gate's or the record's;
   - §9.4's battery verdict keeping a primary test among its surviving tests while the gate
     demotes it, or leaving out one the gate does not demote (:func:`_battery_survivors_failures`);
     or not being what ``battery_lockin.decide`` gives on the deposit beside it, decided under
     other rule constants, or naming another §6.9.9 validation than the directory's
     (:func:`_battery_verdict_failures`, option A of 2026-12-06), or its lock's central plan drawn
     at another seed than the registered one (its echoed seeds are the config audit's; §11, review
     round 4, K1).

2. **Lock-in-blocking gates** — the Phase-3 calibrations: §6.8.1's and §6.8.2's Test-A arm
   (missing or failed), and the event-set verdict (missing; a failed §9.1 selection, a selected
   c off the registered grid, or a selection its own record does not re-derive; no usable §9.2
   threshold; §6.8.3's set-level power gate, recomputed from the final curve, not passed; or
   §7.6's lock check, re-derived from §9.2(e)'s per-replicate level MMD², below 80% or
   unreadable — amendment 2026-10-06). §9.5's calibration of E is not among them: §9.5 is
   retired and E is ten by rule (amendment 2026-12-08, seventh entry), so the gate reads no §9.5
   verdict and blocks on nothing for its absence, and K's writer composes ``era_check.epoch_count``
   from the constant. *(From 2026-12-07 to 2026-12-10 a missing §9.5 verdict, one that did not
   re-derive, or one that selected no E blocked here.)* A §9.5 verdict left in the directory is an
   unknown control id, refused as any is (review finding K6), as §9.3's was after its retirement.

3. **Pass-through gates** — lock-in may still be permitted, but the §7.4 outcomes that depend
   on a failed or missing control are unreachable as confirmatory outcomes, by §10's map
   (:data:`_OUTCOMES_DEPENDING_ON`). A missing verdict never scores better than a failed one.
   Decisions are re-derived from each verdict's recorded curves or counts where it records them
   (§6.8.3, the Phase-5 arm, §9.1, the set-level §6.8(v) flags, and §6.8.5 (a)); a stored flag is
   a report.

4. **Battery-test demotions** — §10 also demotes a primary battery test that fails its §9.4 power
   target, and §6.9.3 whose κ stays below 0.6 after its one recode: lock-in proceeds, and the test
   is reported descriptively and left out of §7.7's rules. :attr:`LockInVerdict.demoted_tests`
   holds them, typed as :attr:`LockInVerdict.demoted_by` holds an outcome's: §6.9.1-§6.9.4 by
   §9.4's battery verdict's outcome for each (:func:`battery_test_key`), re-derived from its
   deposit, and §6.9.9 by its own validation's verdict, re-derived from its records (amendment
   2026-12-03); a missing verdict, one that does not re-derive, or an outcome not recorded, demotes
   as a failure does.

Outcome reachability follows the named-outcome table in
``docs/pre_registration.md`` §7.4, all thirteen outcomes.
Outcomes whose analysis infrastructure is not yet built are flagged as
**not yet implementable** rather than failing the audit (:data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES`);
none is since 2026-12-06. Outcomes 7 / 9 / 10 were the last: they left the table when §9.4's
battery lock-in verdict and §6.9.9's validation reached this gate, and are read through §10's map
like any other (7 demoted by §6.8.6's gate-validation rows, 9 and 10 by no row; a demoted battery
test changes §7.7's signature, not the outcome's reachability). Phase 4 became library-complete in chunks 5b and 6
(2026-05-15 / 2026-05-16) and Phase 5 on 2026-06-14, at which point
outcomes 1 / 6 / 8 — which depend on a Phase-5 verdict — left the
unreachable set. Their Phase-5 null-side calibration has run through §6.8.1/§6.8.2's Phase-5
arms since 2026-06-15 (the ``.phase5`` gate keys); :data:`_OUTCOMES_OWED_PHASE5_CONTROL` is
empty and kept as a pinned record of the closed debt.

References
----------
- ``docs/pre_registration.md`` §7.4 (named outcomes), §9 (calibration
  steps), §10 (contingencies for calibration failure).
- ``docs/phase6_diagnostics.md`` 2026-05-14 (runner kwarg discipline,
  lock-in audit step, §6.8.2 synthetic-stand-in caveat).
"""

from __future__ import annotations

import hashlib
import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Final

from gcpsig.alternatives.attribution import MASK_SECTION, SECTIONS
from gcpsig.alternatives.timing_archive import DEFAULT_ALPHA as TIMING_ARCHIVE_DEFAULT_ALPHA
from gcpsig.anomaly.enrichment import AGGREGATE_P_THRESHOLD
from gcpsig.audit.post_lock_freeze import (
    CALIBRATION_RECORD_REL,
    calibration_in_force,
    descends_from,
    file_at,
    files_at,
    fix_changed_paths,
    fix_failures,
    registration_chain,
    resolve_commit,
)
from gcpsig.audit.post_lock_freeze import registration_commit as _registration_in_header
from gcpsig.config import MAIN_SET as MAIN_SET
from gcpsig.config import RNG_SEED
from gcpsig.config import TUNING_SET as TUNING_SET
from gcpsig.controls.anchor import bracket_grid, rho_window_equivalent
from gcpsig.controls.calibration_utils import (
    MEDIAN_RELATIVE_SE,
    MONOTONE_TOLERANCE,
    median_relative_se,
    monotone_within,
    replicates_for_cut,
)
from gcpsig.controls.genuineness import ATTENUATION_CUT, GateVerdict
from gcpsig.controls.phase4_fields import STRUCTURED_MODELS
from gcpsig.controls.phase4_knn_archives import KNN_STREAMS, RESPONSE_STREAMS
from gcpsig.controls.runners import battery_lockin
from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    blobs_at,
    code_repository,
    import_tie_failures,
    read_verdict_directory,
)
from gcpsig.controls.runners.battery_lockin import CONTROL_ID as BATTERY_LOCKIN_CONTROL_ID
from gcpsig.controls.runners.battery_lockin import REGISTERED_ECHO as BATTERY_LOCKIN_ECHO
from gcpsig.controls.runners.directional_cells_trigger import (
    CONTROL_ID as DIRECTIONAL_CELLS_CONTROL_ID,
)
from gcpsig.controls.runners.directional_cells_trigger import (
    REGISTERED_ECHO as DIRECTIONAL_CELLS_ECHO,
)
from gcpsig.controls.runners.directional_cells_trigger import (
    directional_cells_verdict_failures,
)
from gcpsig.controls.runners.event_set_calibration import (
    CURVE_REPLICATE_FLOOR,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    EVENT_SET_INJECTION,
    GENERATOR_I_CONTROL_ID,
    GENERATOR_I_REPLICATE_FLOOR,
    GENERATOR_III_CONTROL_ID,
    GENERATOR_III_PHASE5_NULL_BAR,
    GENERATOR_III_REPLICATE_FLOOR,
    GENERATOR_INJECTION,
    GENERATOR_IV_CONTROL_ID,
    GENERATOR_IV_GRID,
    GENERATOR_IV_REPLICATE_FLOOR,
    OUTCOME8_DUAL_C1_MULTIPLES,
    OUTCOME8_GRID_MULTIPLES,
    OUTCOME8_INJECTION,
    OUTCOME8_REPLICATE_FLOOR,
    PHASE5_FLOOR_C_PHI,
    PHASE5_FLOOR_REPLICATE_FLOOR,
    SELECTION_REPLICATE_FLOOR,
    TESTC_FLOOR_REPLICATE_FLOOR,
    THRESHOLD_REPLICATE_FLOOR,
    GeneratorBatteryFlags,
    Outcome8Window,
    derive_generator_battery,
    derive_outcome8_window,
    generator_i_grid,
    generator_iii_grid,
    interpolate_crossing,
)
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_FEATURE_FORM as EVENT_SET_FEATURE_FORM,
)
from gcpsig.controls.runners.genuineness_validation import (
    CARRIER_DELTA_SIGMA,
    N_YEARS,
    TWO_STAGE,
    UNIFORM_RHO_MULTIPLE,
    VALIDATION_STREAMS,
    HalfReading,
    read_half,
)
from gcpsig.controls.runners.genuineness_validation import (
    CONTROL_ID as GENUINENESS_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.runners.genuineness_validation import (
    DEFAULT_FEATURE_FORM as GENUINENESS_VALIDATION_FEATURE_FORM,
)
from gcpsig.controls.runners.genuineness_validation_period import (
    CONTROL_ID as GENUINENESS_PERIOD_CONTROL_ID,
)
from gcpsig.controls.runners.genuineness_validation_period import (
    REGISTERED_ECHO as GENUINENESS_PERIOD_ECHO,
)
from gcpsig.controls.runners.genuineness_validation_period import (
    period_validation_verdict_failures,
)
from gcpsig.controls.runners.lock_record import (
    CalibrationLockRecord,
    CarryOver,
    check_lock_record,
    load_lock_record,
    lock_record_from_text,
)
from gcpsig.controls.runners.mask_family_validation import (
    CONTROL_ID as MASK_FAMILY_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.runners.mask_family_validation import (
    REGISTERED_ECHO as MASK_FAMILY_VALIDATION_ECHO,
)
from gcpsig.controls.runners.mask_family_validation import validation_verdict_failures
from gcpsig.controls.runners.null_control_verdict import null_control_verdict_failures
from gcpsig.controls.runners.period_floors import CONTROL_ID as PERIOD_FLOORS_CONTROL_ID
from gcpsig.controls.runners.period_floors import REGISTERED_ECHO as PERIOD_FLOORS_ECHO
from gcpsig.controls.runners.period_floors import period_floors_verdict_failures
from gcpsig.controls.runners.period_reading import CONTROL_ID as PERIOD_READING_CONTROL_ID
from gcpsig.controls.runners.period_reading import (
    echo_deviations as period_reading_echo_deviations,
)
from gcpsig.controls.runners.period_reading import period_reading_verdict_failures
from gcpsig.controls.runners.phase4_anomaly_scan import (
    PREREGISTERED_ECHO as PHASE4_PREREGISTERED_ECHO,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    FIDELITY_BAND,
    FIDELITY_REPLICATES,
    KNN_CROSSCHECK_FAIL_AT,
    KNN_CROSSCHECK_REPLICATES,
    POSITIVE_REPLICATES,
    POSITIVE_STREAMS,
    RECALL_PLANT_STREAM,
    SCAN_ARCHIVE_STREAM,
    TYPE_I_ARM_SIZE,
    TYPE_I_ARMS,
    TYPE_I_FAMILY_SIZE,
    TYPE_I_STREAMS,
    binomial_fail_at,
    commit_failures,
    part_streams,
    present_parts,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_CALENDAR_SHA256 as PHASE4_CALENDAR_SHA256,
)
from gcpsig.controls.runners.power_sweep import (
    CONTROL_ID as POWER_SWEEP_CONTROL_ID,
)
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_ALPHA_REJECTION,
    DEFAULT_ALPHA_TYPE_I,
    DEFAULT_C_GRID,
    DEFAULT_OUTCOME8_DEFLATION_VISIBILITY,
    DEFAULT_TARGET_POWER,
    OUTCOME8_CONTROL_ID,
    _select_c_with_tie_break,
)
from gcpsig.controls.runners.registered_writer import RegisteredMismatch, check_registered
from gcpsig.controls.runners.shuffled_event import SHUFFLED_STREAM
from gcpsig.controls.runners.uniformity import (
    DEFAULT_KS_ALPHA,
    NULL_CONTROL_REPLICATE_FLOOR,
    PSEUDORANDOM_CONTROL_ID,
    SHUFFLED_EVENT_CONTROL_ID,
)
from gcpsig.controls.runners.xor_ablation import (
    CONTROL_ID as XOR_ABLATION_CONTROL_ID,
)
from gcpsig.controls.runners.xor_ablation import (
    DEFAULT_ALPHA as XOR_DEFAULT_ALPHA,
)
from gcpsig.controls.runners.xor_ablation import (
    DEFAULT_AR_RHO,
    DEFAULT_MARGINAL_BIAS_P_OFFSET,
    DEFAULT_N_BASELINE_PATHS,
    DEFAULT_N_EVENT_PATHS,
    DEFAULT_N_SIMULATIONS,
    DEFAULT_REJECTION_RATE_THRESHOLD,
)
from gcpsig.controls.runners.xor_ablation import (
    DEFAULT_FEATURE_FORM as XOR_ABLATION_FEATURE_FORM,
)
from gcpsig.controls.runners.xor_ablation import (
    DEFAULT_N_EGGS_PER_WINDOW as XOR_N_EGGS_PER_WINDOW,
)
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import NULL_DRAWS, SUMMARY_NAMES
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import feature_form_echo
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.registered import load_registered
from gcpsig.supervised.level_locus import LEVEL_SHARE_LOCK_MIN_RATE, level_share_region_rate
from gcpsig.supervised.lock_in_demotions import (
    BATTERY_PRIMARY_TESTS,
    OUTCOMES_READ_THROUGH_PHASE5,
    PHASE_4,
    PHASE_5,
)
from gcpsig.supervised.test_c import N_INNER_FOLDS, N_OUTER_FOLDS

#: The five control ids below are literals; each producer module is authoritative and a test pins
#: the two. They were typed to break an import cycle through ``controls.runners.__init__``, which
#: has not existed since the package's re-exports became lazy (``e404ddb``, 2026-08-04; review
#: finding C4). They could be imported in any order (reuse lens, 2026-09-25, nine orders tried) and
#: are kept as literals because each pin fails on the first divergence: moving a producer's id
#: failed its pin in every case tried.
#:
#: Phase 4 chunk-6 control identifier. Pinned by
#: ``test_phase4_anomaly_scan.py::test_aggregator_and_runner_control_id_in_sync``.
PHASE4_ANOMALY_SCAN_CONTROL_ID: Final[str] = "phase4_anomaly_scan"

#: §6.8.5 Phase-4 enrichment control identifier (null-path Type-I + positive
#: two-generator + diurnality; amendment 2026-07-08). Pinned by
#: ``TestPhase4EnrichmentControlMarker::test_control_id_in_sync``.
PHASE4_ENRICHMENT_CONTROL_ID: Final[str] = "phase4_enrichment_control"

#: §6.9.4 timing/archive-integrity battery test identifier. Pinned by
#: ``TestTimingArchiveControlIdInSync::test_aggregator_and_runner_control_id_in_sync``.
#: This is a §6.9 **battery** test, not a §6.8 control — its verdict is
#: recognised and provenance-audited if present, but it enters no gating set
#: (no blocking gate, no demotion in ``_OUTCOMES_DEPENDING_ON``); it feeds the
#: (later) §7.7 attribution rule, not lock-in.
TIMING_ARCHIVE_CONTROL_ID: Final[str] = "§6.9.4"

#: The event-set calibration's verdict: an ``EventSetCalibrationResult``, the §6.8.7 replication
#: behind §9.1's selection, §9.2's threshold and §6.8.3's power gate. Since the 2026-07-10
#: amendment these gates are set-level, and until 2026-09-25 this module read the legacy
#: per-small-set sweep for them instead (review findings K2/K6).
#: ``test_event_set_control_ids_in_sync`` pins it to ``event_set_calibration.CONTROL_ID``.
EVENT_SET_CONTROL_ID: Final[str] = "§6.8.7+§9.1+§9.2 (event-set)"

#: The set-level §6.8(v) Outcome-8 control's verdict (an ``Outcome8VerdictResult``): §6.8(v)(c)'s
#: evidence since the 2026-09-25 second amendment. The per-window ``OUTCOME8_CONTROL_ID`` is a
#: construction check and gates nothing. Pinned like :data:`EVENT_SET_CONTROL_ID`.
OUTCOME8_SET_CONTROL_ID: Final[str] = "§6.8(v) (event-set)"

#: §6.8.1 and §6.8.2's registered minimum replicate count (amendment 2026-09-25, fourth entry;
#: Appendix A): the producer's own default, one constant, as the event-set floors are. It was typed
#: here and twice in the producer, and its test imported it, so it passed at 20 and at 1 (reuse
#: lens R7, 2026-09-25).
MIN_NULL_CONTROL_REPLICATES: Final[int] = NULL_CONTROL_REPLICATE_FLOOR

# §4.3's TUNING_SET (a real-archive §6.8.2 verdict's event dates must lie in it) and MAIN_SET (a
# §6.8.5 verdict's grid must be its whole days) are read from ``gcpsig.config``, and Phase 4's
# registered calendar ``PHASE4_CALENDAR_SHA256`` from the control module; each was typed here as
# a second or third copy (review, controls/runners chunk 6, R1). The names stay importable here.

#: §6.8.7's calibration egg count N_cal and the headline window T* (Appendix A), read from the
#: producer's defaults. They were literals pinned to those defaults by a test, beside a comment
#: claiming the audit table re-types none (linear lens L6, 2026-09-26); the test now pins the
#: registered 30 and 900.
N_CAL: Final[int] = DEFAULT_N_CAL
HEADLINE_WINDOW_SECONDS: Final[int] = DEFAULT_T_SECONDS

#: ρ_w(N_cal, T*), the magnitude §6.8.3's gates are read at (§6.8.7). The Phase-5 arm is read here
#: too since amendment 2026-09-25, eighth entry (review finding I5): it passed if Phase-5 power
#: reached the target anywhere on the curve, whose grid runs to 3ρ_w.
RHO_W: Final[float] = rho_window_equivalent(N_CAL, float(HEADLINE_WINDOW_SECONDS))

#: The registered grids (amendment 2026-09-25, ninth entry; review finding S4): ρ\* is interpolated
#: between grid points, and a legal 4-point grid moved the recorded ρ\* by 23-27%. The §6.8.7
#: bracket grid (9 log points plus ξ₀ and ρ_w, 11 in all) and the set-level §6.8(v) control's own
#: grids, each as every recorded run used it.
EVENT_SET_GRID: Final[list[float]] = [
    float(g) for g in bracket_grid(n_eggs=N_CAL, T_w_seconds=float(HEADLINE_WINDOW_SECONDS))
]
OUTCOME8_GRID: Final[list[float]] = [RHO_W * f for f in OUTCOME8_GRID_MULTIPLES]
OUTCOME8_DUAL_C1_GRID: Final[list[float]] = [RHO_W * f for f in OUTCOME8_DUAL_C1_MULTIPLES]

#: §6.8 item 3's generators (iii) and (iv) at set level, the K4 build: their registered grids
#: (amendment 2026-09-27, third entry), read from the producer. (iii) is the variance scale matching
#: each §6.8.7 bracket point's network variance; (iv) is ω on {0.8·2⁻ᵏ}.
GENERATOR_III_GRID: Final[list[float]] = [
    float(g) for g in generator_iii_grid(n_eggs=N_CAL, T_seconds=HEADLINE_WINDOW_SECONDS)
]
GENERATOR_IV_GRID_REGISTERED: Final[list[float]] = [float(g) for g in GENERATOR_IV_GRID]
#: Generator (i)'s grid, the per-egg mean shift matching each §6.8.7 bracket point's event Z, read
#: from the producer. **Not registered:** built 2026-12-05 and the owner's to decide (design notes
#: 2026-12-05, third entry; ``s1-synthetic-injection-monotone-each-generator``). The audit holds a
#: (i) verdict to it as it holds (iii) and (iv) to theirs, so a decision that moves it moves both.
GENERATOR_I_GRID: Final[list[float]] = [
    float(g) for g in generator_i_grid(n_eggs=N_CAL, T_seconds=HEADLINE_WINDOW_SECONDS)
]
#: The three generators' ids, grids and replicate floors, in one place for the audits.
_GENERATOR_BATTERIES: Final[dict[str, tuple[str, list[float], int]]] = {
    GENERATOR_I_CONTROL_ID: ("i", GENERATOR_I_GRID, GENERATOR_I_REPLICATE_FLOOR),
    GENERATOR_III_CONTROL_ID: ("iii", GENERATOR_III_GRID, GENERATOR_III_REPLICATE_FLOOR),
    GENERATOR_IV_CONTROL_ID: ("iv", GENERATOR_IV_GRID_REGISTERED, GENERATOR_IV_REPLICATE_FLOOR),
}

#: §6.8.5(a)'s Type-I is held to §6.6's decision threshold — "the decision threshold and its
#: calibration nominal coincide" (§6.6) — so it is read from that threshold, and the resolution
#: rule asks 9,900 replicates of it at 0.01 (amendment 2026-09-25, eighth entry; the owner's
#: decision). It was a literal pinned to nothing, so a §6.6 amendment of the threshold would have
#: left this α and its floor at the old value and refused every real §6.8.5 verdict as a config
#: deviation (reuse lens R2, 2026-09-25).
PHASE4_ENRICHMENT_TYPE_I: Final[float] = AGGREGATE_P_THRESHOLD
PHASE4_ENRICHMENT_REPLICATE_FLOOR: Final[int] = replicates_for_cut(PHASE4_ENRICHMENT_TYPE_I)

#: Severity prefix for lock-in-blocking refusal conditions: a verdict that could not have been
#: the registered measurement (git commit sentinel, config-echo deviation, synthetic stand-in,
#: unknown control id, the run-integrity checks, temporal consistency). Entries with this prefix
#: flip ``lock_in_permitted`` to ``False``.
#: The pre-registration whose header records the registration commit R.
_PREREG_PATH: Final[Path] = Path(__file__).resolve().parents[4] / "docs" / "pre_registration.md"

SEVERITY_REFUSAL: Final[str] = "REFUSAL"

#: Severity prefix for lock-in-blocking content-gate failures: a Phase-3 calibration (§6.8.1's or
#: §6.8.2's Test-A arm, §6.8.3's set-level power gate, §9.1, §9.2) is missing or did not pass.
#: §9.3, which demoted from the fourth 2026-09-25 amendment, was retired by the fifth. Entries
#: with this prefix flip ``lock_in_permitted`` to ``False``.
SEVERITY_BLOCKING: Final[str] = "BLOCKING"

#: Severity prefix for informational entries: demoted §7.4 outcomes, reported findings, §7.7's
#: attribution caveat and ignored verdicts (see the module docstring). Entries with this prefix do
#: **not** affect ``lock_in_permitted``.
SEVERITY_WARNING: Final[str] = "WARNING"

#: Human-readable names of the §7.4 named outcomes, used to make
#: ``WARNING:`` entries self-explanatory in audit logs.
_OUTCOME_NAMES: Final[dict[int, str]] = {
    1: "Strong confirmation",
    2: "Full null",
    3: "Fragile signal",
    4: "Localised to correlation, not corroborated by Phase 4",
    5: "Event-independent anomaly structure",
    6: "Aggregate deviation without coordination",
    7: "Apparent signal traced to instrumental confounds",
    8: "Structured correlation invisible to the aggregate",
    9: "Apparent signal explained by sociological-electromagnetic coupling",
    10: "Apparent signal explained by archive-handling artefact",
    11: "Insufficient resolution",
    12: "Directional shift surviving XOR",
    # Added 2026-09-25 (chunk-2 K8): §7.4 has had 13 outcomes since 2026-08-16, and the
    # base-outcome assembly routes 13 since a350f70; this module enumerated 1-12.
    13: "Label-free enrichment without supervised rejection",
}

#: Canonical control-id strings used elsewhere in this module. Re-exported
#: for tests that want to assemble synthetic verdict directories without
#: depending on the underlying runner modules.
KNOWN_CONTROL_IDS: Final[frozenset[str]] = frozenset(
    {
        POWER_SWEEP_CONTROL_ID,
        OUTCOME8_CONTROL_ID,
        PSEUDORANDOM_CONTROL_ID,
        SHUFFLED_EVENT_CONTROL_ID,
        XOR_ABLATION_CONTROL_ID,
        PHASE4_ANOMALY_SCAN_CONTROL_ID,
        PHASE4_ENRICHMENT_CONTROL_ID,
        EVENT_SET_CONTROL_ID,
        OUTCOME8_SET_CONTROL_ID,
        # §6.8 item 3's generator (i) at set level (2026-12-05): reported, demoting nothing (§10's
        # map); missing or unreadable, it warns (_warning_entries_for_generator_i).
        GENERATOR_I_CONTROL_ID,
        GENERATOR_III_CONTROL_ID,
        GENERATOR_IV_CONTROL_ID,
        GENUINENESS_VALIDATION_CONTROL_ID,
        # §6.8.6's period arm (amendment 2026-11-30, third entry): demotes {1, 4, 6, 7, 12} when
        # missing, failing or unreadable, beside the central arm (_genuineness_period_failure).
        GENUINENESS_PERIOD_CONTROL_ID,
        # §6.9 battery: recognised + provenance-audited if present, but gates
        # nothing (see TIMING_ARCHIVE_CONTROL_ID). Exploratory §6.9.5/§6.9.6
        # are deliberately absent — they emit no verdict and gate nothing.
        TIMING_ARCHIVE_CONTROL_ID,
        # §7.6's directional cells re-run at lock-in for §10's Test B trigger (the owner's decision
        # of 2026-11-29): blocks when missing or failing (_directional_cells_failures).
        DIRECTIONAL_CELLS_CONTROL_ID,
        # §9.2's period floors found at lock (amendment 2026-11-30): blocks when missing, failing
        # or not passed (_period_floors_failures).
        PERIOD_FLOORS_CONTROL_ID,
        # §9.4's battery at lock (amendment 2026-11-30, second entry; 2026-12-04): K's writer reads
        # registered.yaml's battery keys from it, and refuses K without it (registered_writer).
        BATTERY_LOCKIN_CONTROL_ID,
        # §6.8.7's period reading (amendment 2026-11-30, third entry): reported, gating nothing.
        # Recognised and audited if present; missing or unreadable, it warns and demotes nothing
        # (_warning_entries_for_period_reading).
        PERIOD_READING_CONTROL_ID,
        # §6.9.9's validation (amendment 2026-12-03, first and second entries): a failing, missing
        # or unreadable verdict demotes §6.9.9 under §10 (_battery_test_demotions).
        MASK_FAMILY_VALIDATION_CONTROL_ID,
        # §9.5's calibration of E was here from 2026-12-07; §9.5 is retired (amendment 2026-12-08,
        # seventh entry), so its id is unknown again, as §9.3's became.
    }
)


#: Per-control audit map of ``{config_key → expected_default}``. Built from named constants —
#: each runner's ``DEFAULT_*`` values, the registered floors and grids, §6.6's decision threshold,
#: the one seed — and from the protocol's own "c = 1" for pass 1, never from re-typed literals, so
#: a registered change made at its source reaches the audit. The §6.9.4 row was two literals until
#: 2026-09-25 (reuse lens R5). Lists are stored rather than tuples so the comparison against the
#: JSON-decoded ``config_echo`` (which contains lists, not tuples) is symmetric.
#: The registered values every headline run echoes (Appendix A, §11): B = 10,000, depth L* = 5,
#: window T* = 900 s, and the one seed. A control's verdict at other values could not have been
#: the pre-registered measurement: at B = 19, c = 3, L = 4, T = 60 and 3 replicates a §6.8.1
#: verdict passed this audit, and a failing control could be re-run at another seed until it passed
#: (review finding K7, 2026-09-25).
_HEADLINE_RUN: Final[dict[str, Any]] = {
    "B": int(B_PREREG),
    "depth": int(HEADLINE_DEPTH),
    "T_seconds": int(HEADLINE_WINDOW_SECONDS),
    "seed": int(RNG_SEED),
}

#: The event-set geometry every §6.8.7-scale verdict echoes: the headline run at N_cal and τ_s*.
_EVENT_SET_RUN: Final[dict[str, Any]] = {
    **_HEADLINE_RUN,
    "n_eggs": int(N_CAL),
    "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
    # M = 467, the main-set windows Test A reads (the owner's decision of 2026-12-08, item 20 (a);
    # amendment 2026-12-08, twenty-ninth entry): 465, Phase 4's calendar of accepted events, from
    # 2026-11-30 (third entry), and the nominal 450 "until Phase 1 fixes it" before that, so a
    # verdict recorded at 450 or 465 is refused here and the calibration runs at 467 before lock. It
    # reaches every row built on this one: the event-set verdict, the set-level §6.8(v) control,
    # generators (iii) and (iv), and §6.8.6's central arm. N_baseline = 10 is registered (§4.5,
    # Appendix A). Neither was audited, and a calibration at M = 1 was accepted (review finding I4;
    # amendment 2026-09-25, eighth entry, the owner's decision on M).
    "m_events": int(DEFAULT_M_EVENTS),
    "n_baseline_per_event": int(DEFAULT_N_BASELINE_PER_EVENT),
    "alpha": float(DEFAULT_ALPHA_REJECTION),
    "target_power": float(DEFAULT_TARGET_POWER),
    "monotonic_tolerance": float(MONOTONE_TOLERANCE),
    # The form the §5.1 feature was computed in and the map's digest (amendment 2026-12-10, sixth
    # entry): every in-memory synthetic calibration computes it through the exact polynomial form
    # and states so, and a verdict, or a stage of one, stating none or another digest is refused.
    # The form is the engine's own constant, so a harness whose check fails flips it there.
    **feature_form_echo(EVENT_SET_FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
}

#: The geometry each sub-result's own echo must carry. The gate's decisions are read from the
#: sub-results — the selection, the curves, the threshold — and a verdict assembled from separately
#: run stages can carry a different geometry in each; only the top-level echo was audited (review
#: finding I3, 2026-09-25).
_CURVE_GEOMETRY: Final[tuple[str, ...]] = (
    "B",
    "depth",
    "T_seconds",
    "n_eggs",
    "seed",
    "sub_window_tau",
    "m_events",
    "n_baseline_per_event",
    # Each stage states the form its features were computed in (amendment 2026-12-10, sixth entry).
    "feature_form",
    "feature_digest",
)


#: A stage's geometry without B: the Test-C floor's AUC runs no permutation test.
_STAGE_GEOMETRY: Final[tuple[str, ...]] = tuple(k for k in _CURVE_GEOMETRY if k != "B")


def _prefixed(prefix: str, keys: Iterable[str]) -> dict[str, Any]:
    """``{prefix.key: registered value}`` for ``keys`` of :data:`_EVENT_SET_RUN`."""
    return {f"{prefix}.{key}": _EVENT_SET_RUN[key] for key in keys}


PREREGISTERED_DEFAULTS: Final[dict[str, dict[str, Any]]] = {
    # The Phase-4 run: the scan's locked constants and the §6.6 aggregate's (amendment 2026-09-25,
    # fifth and seventh entries), as its config_echo carries them. The runner's docstring said since
    # chunk 6 that this table consumed its echo; it had no row, so a Phase-4 verdict run at any k,
    # holdout or seed passed. A verdict of the retired top-k test carries none of the aggregate's
    # keys and is refused here too.
    # One list with the post-lock reading of the real verdict, which reads it from the runner, a
    # module that does not reach the calibration anchor (2026-11-28, s1-phase4-run-driver).
    PHASE4_ANOMALY_SCAN_CONTROL_ID: dict(PHASE4_PREREGISTERED_ECHO),
    # The legacy per-small-set sweep (POWER_SWEEP_CONTROL_ID) and the per-window Outcome-8
    # construction check (OUTCOME8_CONTROL_ID) are no longer audited here: neither gates anything,
    # and their "pre-registered" defaults were retired or never registered (review findings C6,
    # K6 and F1). They are recognised, and a WARNING says they were ignored.
    EVENT_SET_CONTROL_ID: {
        **_EVENT_SET_RUN,
        "c_grid": [float(c) for c in DEFAULT_C_GRID],
        "grid": EVENT_SET_GRID,
        **_prefixed("pass1_curve", _CURVE_GEOMETRY),
        # Pass 1's ρ* is the §9.1 selection point, so its α and target are the registered ones too;
        # a pass-1 curve at α 0.2 and target 0.5 was accepted (review finding S1).
        "pass1_curve.c_phi": 1.0,
        "pass1_curve.alpha": float(DEFAULT_ALPHA_REJECTION),
        "pass1_curve.target_power": float(DEFAULT_TARGET_POWER),
        "pass1_curve.grid": EVENT_SET_GRID,
        **_prefixed("final_curve", _CURVE_GEOMETRY),
        "final_curve.grid": EVENT_SET_GRID,
        # The selection and the threshold decide §9.1 and §9.2 and recorded only B; their own
        # echoes are audited since review finding S2 (amendment 2026-09-25, ninth entry).
        **_prefixed("selection", _CURVE_GEOMETRY),
        "selection.c_grid": [float(c) for c in DEFAULT_C_GRID],
        # The selection's per-test α and its Type-I bound, and the threshold's α: recorded in their
        # echoes and read by nothing, so a selection at the wrong Type-I bound picked another c and
        # every c cross-check followed it (reuse lens R3, 2026-09-25).
        "selection.alpha": float(DEFAULT_ALPHA_REJECTION),
        "selection.alpha_type_i": float(DEFAULT_ALPHA_TYPE_I),
        **_prefixed("threshold", _CURVE_GEOMETRY),
        "threshold.alpha": float(DEFAULT_ALPHA_REJECTION),
        # The §9 floors' geometry, audited like every other sub-result's since reuse lens R4: a
        # second path of its own recorded a deviation as a refusal while the record's typed fields
        # said the config audit passed.
        **_prefixed("phase5_floor", _CURVE_GEOMETRY),
        **_prefixed("testc_floor", _STAGE_GEOMETRY),
        # The generator the curves and the Phase-5 floor drew from, and Test C's nested 5 × 5
        # (Appendix A, §6.3): echoed and never read, so an event-set verdict drawn from generator
        # (iii), or a Test-C floor at 2 × 2, passed (review, chunk 4, S1 and S3). The selection,
        # threshold and Test-C stages take no generator argument.
        "pass1_curve.injection": EVENT_SET_INJECTION,
        "final_curve.injection": EVENT_SET_INJECTION,
        "phase5_floor.injection": EVENT_SET_INJECTION,
        # The c the Phase-5 floor is drawn at: M_b reads no c, but the replicate seed does, so a
        # floor at another c was a re-draw the gate could not see (review, chunk 4, linear LA1;
        # amendment 2026-09-30, second entry).
        "phase5_floor.c_phi": PHASE5_FLOOR_C_PHI,
        "testc_floor.n_outer_folds": N_OUTER_FOLDS,
        "testc_floor.n_inner_folds": N_INNER_FOLDS,
    },
    OUTCOME8_SET_CONTROL_ID: {
        **_EVENT_SET_RUN,
        "deflation_visibility": float(DEFAULT_OUTCOME8_DEFLATION_VISIBILITY),
        "grid": OUTCOME8_GRID,
        "dual_c1_grid": OUTCOME8_DUAL_C1_GRID,
        **_prefixed("curve", _CURVE_GEOMETRY),
        "curve.grid": OUTCOME8_GRID,
        # Each sub-curve's own α and target, and the dual pole's c = 1, as for pass 1 (S1): they
        # were unaudited while the top-level echo was (reuse lens, 2026-09-25, past the cap).
        "curve.alpha": float(DEFAULT_ALPHA_REJECTION),
        "curve.target_power": float(DEFAULT_TARGET_POWER),
        **_prefixed("dual_c1", _CURVE_GEOMETRY),
        "dual_c1.grid": OUTCOME8_DUAL_C1_GRID,
        "dual_c1.c_phi": 1.0,
        "dual_c1.alpha": float(DEFAULT_ALPHA_REJECTION),
        "dual_c1.target_power": float(DEFAULT_TARGET_POWER),
        # Generator (v), on the echo and both curves: a §6.8(v) verdict drawn from generator (ii)
        # passed with Outcome 8 reachable (review, chunk 4, S1).
        "injection": OUTCOME8_INJECTION,
        "curve.injection": OUTCOME8_INJECTION,
        "dual_c1.injection": OUTCOME8_INJECTION,
    },
    # §6.8 item 3's generators (iii) and (iv) at set level (amendment 2026-09-27, third entry): the
    # registered geometry, grid, injection and (iii)'s separation bar, on the echo and on the curve.
    # Generator (i) is held to the same row (2026-12-05), at its built grid, which is not registered.
    **{
        control_id: {
            **_EVENT_SET_RUN,
            "generator": generator,
            "injection": injection,
            "grid": grid,
            "phase5_null_bar": bar,
            # (iii)'s Phase-5 positive control is at ρ_w; (iv) has none (review, chunk 4, I4).
            "phase5_positive_rho": RHO_W if generator == "iii" else None,
            # Its α too: a control counted at α 0.5 passed where the registered one failed (S3).
            **(
                {
                    **_prefixed("phase5_positive_control", _CURVE_GEOMETRY),
                    "phase5_positive_control.alpha": float(DEFAULT_ALPHA_REJECTION),
                }
                if generator == "iii"
                else {}
            ),
            **_prefixed("curve", _CURVE_GEOMETRY),
            "curve.grid": grid,
            "curve.injection": injection,
            "curve.alpha": float(DEFAULT_ALPHA_REJECTION),
            "curve.target_power": float(DEFAULT_TARGET_POWER),
            "curve.monotonic_tolerance": float(MONOTONE_TOLERANCE),
            # D⁽²⁾ runs on (iv) and on (iv) only (K1): a (iv) verdict without it passed, and the gate
            # printed its missing powers as measured (review, chunk 4, S4).
            "with_d2": generator == "iv",
            "curve.with_d2": generator == "iv",
        }
        for control_id, generator, injection, grid, bar in (
            (
                GENERATOR_I_CONTROL_ID,
                "i",
                GENERATOR_INJECTION["i"],
                GENERATOR_I_GRID,
                None,
            ),
            (
                GENERATOR_III_CONTROL_ID,
                "iii",
                GENERATOR_INJECTION["iii"],
                GENERATOR_III_GRID,
                float(GENERATOR_III_PHASE5_NULL_BAR),
            ),
            (
                GENERATOR_IV_CONTROL_ID,
                "iv",
                GENERATOR_INJECTION["iv"],
                GENERATOR_IV_GRID_REGISTERED,
                None,
            ),
        )
    },
    # §6.8.5: the one demoting control with no row, so a verdict re-run at another seed or α
    # until (a) passed cleared the demotion of five outcomes (review finding I2, 2026-09-25).
    # The four rule constants (a) is read by joined it on 2026-10-02 (review, chunk 6, S2): the echo
    # stated them and nothing read them, so a verdict composed under another kNN fail-at, family
    # size or fidelity band kept Outcomes 1, 4, 5 and 13. (a) itself is re-derived from the
    # recorded counts (:func:`_rederive_phase4_type_i`). The Type-I streams joined it on
    # 2026-10-21: the arms of the 2026-10-16 verdict drew the streams the adopted §6.6 design was
    # chosen on, and a seed audit alone could not tell (``scripts/`` round, lens 1, K1). The value
    # here is the full table; the audit reads it for the arms the verdict records, and each arm's
    # own stream (:func:`_phase4_stream_expectation`; lens 4, S2). The other parts' streams joined
    # it on 2026-10-30, read for the parts the verdict records: §11 requires them echoed and audited,
    # and only the Type-I arms' were (the ``controls/`` round, chunk 2, lens 1, K2).
    PHASE4_ENRICHMENT_CONTROL_ID: {
        "seed": int(RNG_SEED),
        "alpha": float(PHASE4_ENRICHMENT_TYPE_I),
        "type_i_family_size": float(TYPE_I_FAMILY_SIZE),
        "type_i_arms": int(TYPE_I_ARMS),
        "type_i_streams": dict(TYPE_I_STREAMS),
        "knn_streams": dict(KNN_STREAMS),
        "response_streams": dict(RESPONSE_STREAMS),
        "positive_streams": dict(POSITIVE_STREAMS),
        "recall_plant_stream": int(RECALL_PLANT_STREAM),
        "scan_archive_stream": int(SCAN_ARCHIVE_STREAM),
        "knn_crosscheck_fail_at": int(KNN_CROSSCHECK_FAIL_AT),
        "fidelity_band": float(FIDELITY_BAND),
    },
    # §6.8.6's gate-validation, a row of §10 since amendment 2026-10-30, seventh entry. c and the
    # floor are §9's, so they are read against the event-set verdict, not fixed here
    # (:func:`_genuineness_validation_failure`).
    # §7.6's directional cells for §10's Test B trigger: the verification's construction (cells,
    # geometry, c = 0.5, N_SIM, B) at the one seed and its own stream, as the runner registers it.
    DIRECTIONAL_CELLS_CONTROL_ID: dict(DIRECTIONAL_CELLS_ECHO),
    # §9.2's period floors: the search, final and refinement construction at the one seed and its
    # own stream. c, N and the calendar are the run's, read against the event-set verdict instead.
    PERIOD_FLOORS_CONTROL_ID: dict(PERIOD_FLOORS_ECHO),
    # §6.8.6's period arm: its two halves' magnitudes, the count, B, the construction and the cut,
    # at the one seed and its own stream. Its floors, c, N and calendar are read against the
    # period floors' and the event-set verdicts instead (_genuineness_period_failure).
    GENUINENESS_PERIOD_CONTROL_ID: dict(GENUINENESS_PERIOD_ECHO),
    # §6.9.9's validation: B with no exploratory reason, the null table's draws, its own stream
    # and the provisional point fixed before R (docs/alternatives_diagnostics.md 2026-12-04).
    MASK_FAMILY_VALIDATION_CONTROL_ID: dict(MASK_FAMILY_VALIDATION_ECHO),
    # §9.4's battery at lock: the seeds its two harnesses draw by, one a reading, from RNG_SEED on
    # their own streams. It had no row, so a battery re-planned at other seeds was permitted before
    # and after K, and K locked its four values (review round 4, K1). Its plan's central seed, which
    # the echo does not carry, is held by its re-derivation (battery_lockin.verdict_failures).
    BATTERY_LOCKIN_CONTROL_ID: dict(BATTERY_LOCKIN_ECHO),
    GENUINENESS_VALIDATION_CONTROL_ID: {
        "seed": int(RNG_SEED),
        # The two-stage count (amendment 2026-11-30, third entry); "n_replicates" 200 and
        # "pass_count" 190 until then, so a verdict counted by the old rule is refused.
        "count": asdict(TWO_STAGE),
        "rho": float(UNIFORM_RHO_MULTIPLE * RHO_W),
        "carrier_delta_sigma": float(CARRIER_DELTA_SIGMA),
        "m_events": int(DEFAULT_M_EVENTS),
        "n_baseline_per_event": int(DEFAULT_N_BASELINE_PER_EVENT),
        "T_seconds": int(HEADLINE_WINDOW_SECONDS),
        "n_eggs": int(N_CAL),
        "depth": int(HEADLINE_DEPTH),
        "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
        "n_years": int(N_YEARS),
        "streams": dict(VALIDATION_STREAMS),
        # The gate's rule the arms were read by (amendment 2026-11-19, second entry). A verdict
        # made under the floor reading echoes no cut, and validated another gate.
        "attenuation_cut": float(ATTENUATION_CUT),
        # The form its features were computed in and the map's digest (amendment 2026-12-10, sixth
        # entry), from the harness's own constant.
        **feature_form_echo(GENUINENESS_VALIDATION_FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
    },
    # §6.8.1/§6.8.2 run §6.1's Test A, so they are audited at τ_s*: a whole-window verdict passed
    # this row while calibrating a feature the primary analysis does not use (chunk-3 finding K1,
    # 2026-09-26). No egg count: none is registered for them, a real substrate has no single N,
    # and the key could only refuse an honest real-substrate verdict (K6).
    PSEUDORANDOM_CONTROL_ID: {
        "alpha": float(DEFAULT_KS_ALPHA),
        "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
        **_HEADLINE_RUN,
    },
    SHUFFLED_EVENT_CONTROL_ID: {
        "alpha": float(DEFAULT_KS_ALPHA),
        "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
        **_HEADLINE_RUN,
        # The lock-in runner's own stream (shuffled_event.lock_in_seeds) and §6.7's null draws.
        "stream": int(SHUFFLED_STREAM),
        "phase5_null_draws": int(NULL_DRAWS),
    },
    XOR_ABLATION_CONTROL_ID: {
        "alpha": float(XOR_DEFAULT_ALPHA),
        # The registered magnitudes, the grid points the §6.8 item 4 rule selected (amendment
        # 2026-10-01). They were the grids' tops until then, a check that could not fail.
        "marginal_bias_p_offset": float(DEFAULT_MARGINAL_BIAS_P_OFFSET),
        "ar_rho": float(DEFAULT_AR_RHO),
        "rejection_rate_threshold": float(DEFAULT_REJECTION_RATE_THRESHOLD),
        # The registered geometry (same entry): N_cal eggs and 20 + 20 windows. It audited N = 5,
        # a geometry nothing registered, and not the window counts at all (K3, K6).
        "n_eggs_per_window": int(XOR_N_EGGS_PER_WINDOW),
        "n_event_paths": int(DEFAULT_N_EVENT_PATHS),
        "n_baseline_paths": int(DEFAULT_N_BASELINE_PATHS),
        # The §5.1 sub-path construction §6.8 item 4 was re-verified on; whole-window was
        # accepted (review finding S7, 2026-09-25).
        "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
        # The form its features were computed in and the map's digest (amendment 2026-12-10, sixth
        # entry), from the harness's own constant.
        **feature_form_echo(XOR_ABLATION_FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
        **_HEADLINE_RUN,
    },
    # §6.9.4 battery test (audit-only). Locked B (Appendix A) and per-test α (§6.9 / §7.7), from
    # the producer: as literals, an amended α refused every real §6.9.4 verdict though it gates
    # nothing (reuse lens R5). Audited if a verdict is present; never required (the test runs
    # post-lock on the main set).
    TIMING_ARCHIVE_CONTROL_ID: {
        "alpha": float(TIMING_ARCHIVE_DEFAULT_ALPHA),
        "B": int(B_PREREG),
    },
}


#: Reasons each currently-unimplementable §7.4 outcome cannot be
#: evaluated. Recorded explicitly so the aggregator's output is
#: meaningful at the current state of the project; when Phases 4 / 5
#: and the post-hoc diagnostics infrastructure land, the corresponding
#: entries are removed and these outcomes become evaluable through the
#: normal gate logic.
#:
#: **Empty since 2026-12-06**, kept and pinned by a test as :data:`_OUTCOMES_OWED_PHASE5_CONTROL`
#: is, so the closed debt is documented. 7, 9 and 10 were the last: their reasons said no battery
#: verdict reached this gate, and since the K-step wiring §9.4's battery lock-in verdict demotes
#: §6.9.1-§6.9.4 here and §6.9.9's validation demotes §6.9.9 (:func:`_battery_test_demotions`), so
#: they are evaluated through §10's map (:data:`_OUTCOMES_DEPENDING_ON`) like any other outcome.
#: §10's rows name 7 (§6.8.6's gate-validation, both arms) and name neither 9 nor 10. A demoted or
#: underpowered battery test does not make them unreachable: §10 demotes the test, not the outcome,
#: and the test's absence changes the §7.7 signature (rule 4 leaves it out, and a signature that
#: needs it consistent cannot be asserted). The owner's decision of 2026-12-06 (fork B,
#: ``docs/preregistration_design_notes.md``, second entry) reads an attributed outcome's standing as
#: this gate's for its number joined with its base outcome's demotions
#: (:func:`gcpsig.supervised.outcome.attributed_standing`). The reasons they carried until then:
#:
#: - 7: no §6.9.1 verdict reached this gate (its archive run and §9.4's power calibration owed);
#:   §6.8.6's validation demoted it when either arm failed or was missing.
#: - 9: no §6.9.2 or §6.9.3 verdict reached this gate (their archive runs, §9.4's power calibration
#:   and the locked event-category coding owed).
#: - 10: §6.9.4 emitted a verdict, but Outcome 10 is §7.7 rule 1's conjunction with §6.9.1-§6.9.3
#:   all not supported, and none of those reached this gate.
_NOT_YET_IMPLEMENTABLE_OUTCOMES: Final[dict[int, list[str]]] = {
    # 2026-06-14: Phase 5 (network correlation) became library-complete, so
    # outcomes 1, 6 and 8 — which depend on a Phase-5 verdict — left this set
    # and are now reachable. 2026-06-15: §6.8.1/§6.8.2 were extended through
    # Phase 5 and §6.8.3 retargeted to generator (ii), so their Phase-5
    # *null-side* calibration debt is closed (see _OUTCOMES_DEPENDING_ON's
    # ".phase5" keys); outcome 8's *positive-detection* control is the set-level §6.8(v) row of
    # _OUTCOMES_DEPENDING_ON (it was tracked in _OUTCOMES_MISSING_PHASE5_POWER_CONTROL, now empty). What remains depends
    # on infrastructure still to land. 2026-06-15 (§6.9 archive-only tier): the
    # §6.9.4 trigger coordinate for Outcome 10 is now built (and emits an
    # audited verdict), but Outcome 10's *selection* is a §7.7 rule-1
    # conjunction needing §6.9.1/2/3 too — so 10 stays here with a refined
    # reason rather than clearing. Each reason records the specific inputs owed:
    # 2026-11-28: the §6.9.1-§6.9.4 tests and §7.7's rules are built (gcpsig.alternatives, the
    # 2026-11-20 battery build), so the reasons below say what is owed now: no battery verdict
    # reaches this gate, since the battery's archive runs and §9.4's power calibration
    # (s1-battery-power-calibration) are not built. Until then they read "not yet implemented".
    # 2026-12-06: 7, 9 and 10 removed (above): the battery's verdicts reach this gate.
}


#: Outcomes reachable but owed a Phase-5 *null-side* calibration control.
#: 2026-06-15: closed. §6.8.1 (pseudorandom) and §6.8.2 (shuffled-event) now run
#: a Phase-5 arm (the §6.8 control *constructions* — null substrate / shuffled
#: labels — pushed through the M_b primary and D⁽²⁾, asserted null), so the
#: Phase-5 Type-I / matching-validity of outcomes 1, 6 and 8 is gated by the
#: ".phase5" keys in :data:`_OUTCOMES_DEPENDING_ON`. Kept (empty) so the closed
#: debt is documented and pinned by a test. See ``docs/phase5_diagnostics.md``.
_OUTCOMES_OWED_PHASE5_CONTROL: Final[frozenset[int]] = frozenset()


#: Outcomes reachable and null-side-calibrated but lacking a pre-registered
#: positive-detection (power) control for their Phase-5 rejection. **Closed
#: 2026-06-24/25** — the gap was Outcome 8 ("structured correlation invisible to
#: the aggregate"), whose discriminating content (sign-balanced coupling that
#: cancels in the scalar aggregate) no §6.8 (i)–(iv) generator injected. The
#: §6.8(v) **sign-balanced generator** provides it (amendments 2026-06-24/25). Its lock-in evidence
#: is the set-level control, :data:`OUTCOME8_SET_CONTROL_ID` (amendment 2026-09-25, second entry),
#: not the per-window ``power_sweep.run_outcome8_control``, which is a construction check. A missing
#: or dead set-level verdict demotes 8 (:data:`_OUTCOMES_DEPENDING_ON`); a live one's reported
#: findings are surfaced by :func:`_warning_entries_for_outcome8_power_control`. Kept (empty) and
#: pinned by a test, like :data:`_OUTCOMES_OWED_PHASE5_CONTROL`.
_OUTCOMES_MISSING_PHASE5_POWER_CONTROL: Final[frozenset[int]] = frozenset()


#: Outcomes that consume the **Phase-4 enrichment verdict** and therefore need
#: the §6.8.5 Phase-4 enrichment control (null-path Type-I + positive
#: two-generator; amendment 2026-07-08). A missing §6.8.5 verdict or a failed (a) arm demotes them
#: (:data:`_OUTCOMES_DEPENDING_ON`; amendment 2026-09-25, sixth entry, review finding C1); a (b)
#: shortfall is a reported finding for them. The set is
#: {1, 4, 5, 13} — Outcome 1's "Phase 4 enrichment significant" conjunct, Outcome 4's "fails
#: Phase 4 enrichment" conjunct (since
#: amendment 2026-09-18, third entry — a Phase-4 verdict that is wrong in either direction
#: moves a result between Outcomes 1 and 4), Outcome 5 (event-independent anomaly) and Outcome 13
#: (label-free enrichment, defined by the §6.6 criterion; added 2026-09-25, fourth amendment).
#: **Outcome 3 left the set on 2026-09-26** (amendment, fourth entry): its "fails Phase 4
#: enrichment" arm was removed, a robust rejection the scan does not enrich keeps its mechanism
#: outcome, and Outcome 3 now reads Test D alone. Outcomes 6 and 12 are reached with or without
#: enrichment, so no Phase-4 verdict can make them wrong either. **Outcome 6 is deliberately absent — it is the Phase-5 "aggregate deviation
#: without coordination" outcome and is not gated by any Phase-4 control** (the
#: canonical §7.4 numbering; a stale 8-outcome schema once called
#: event-independent anomaly "Outcome 6"). The (b) finding is surfaced by
#: :func:`_warning_entries_for_phase4_control`; the real-scan requirement is enforced by
#: :func:`_audit_synthetic_stand_in`. Pinned by a constant-assertion test. The §6.8.5(a) row of
#: :data:`_OUTCOMES_DEPENDING_ON` demotes this set by name: it was typed four times, each claimed to
#: be "the same set", and the consumers moved twice in one week (reuse lens R6, 2026-09-25). The
#: §9.3 and descriptive-only rows that shared it were retired with §9.3 (fifth 2026-09-25 entry).
_OUTCOMES_MISSING_PHASE4_CONTROL: Final[frozenset[int]] = frozenset({1, 4, 5, 13})

#: The outcomes read through Phase 5, whose Type-I §6.8.1's and §6.8.2's Phase-5 arms calibrate:
#: 1, 4, 6 and 8 (see the rows in :data:`_OUTCOMES_DEPENDING_ON`). Typed once for both rows, in
#: :mod:`gcpsig.supervised.lock_in_demotions`, since the outcome composer reads the same set for a
#: Phase 5 recorded not run (amendment 2026-12-07, second entry) and cannot import this module.
_OUTCOMES_READ_THROUGH_PHASE5: Final[frozenset[int]] = OUTCOMES_READ_THROUGH_PHASE5

#: Outcomes whose preconditions per §7.4 require each calibration
#: gate. Ordered identically to the named outcomes in
#: ``docs/pre_registration.md`` §7.4. Outcomes preempted by
#: :data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES` were omitted from
#: the dependency lists below until they landed. None is since 2026-12-06: of the last three, §10
#: names 7 (§6.8.6's gate-validation rows, below) and names neither 9 nor 10, so no row lists them.
_OUTCOMES_DEPENDING_ON: Final[dict[str, frozenset[int]]] = {
    # §10's map, amendment 2026-09-25 (fourth entry). A demoted outcome is unreachable as a
    # confirmatory outcome. The Phase-3 calibrations (§6.8.1/§6.8.2's Test-A arm, §6.8.3's power
    # gate, §9.1, §9.2) are not here: their failure BLOCKS lock-in (_check_blocking_gates). Until
    # 2026-09-25 §6.8.1/§6.8.2's Test-A arm demoted only the rejection side {1, 3, 4, 6, 7, 12},
    # leaving the null-side outcomes 2, 8 and 11 confirmatory on the same failed Test A (K1).
    #
    # §6.8.1 Phase-5 arm (the null substrate through the M_b primary + D⁽²⁾,
    # asserted null) calibrates the Type-I of every outcome read through Phase 5:
    # 1 (inter-egg confirmation), 4 (inter-egg correlation without Phase-4
    # corroboration — it needs the Phase-5 relational resolution since
    # amendment 2026-09-18, third entry), 6 (its Phase-5 null conjunct is only a null if Phase 5's
    # Type-I holds), 8 (Phase-5-only rejection — this is where 8's null-side control lives).
    PSEUDORANDOM_CONTROL_ID + ".phase5": _OUTCOMES_READ_THROUGH_PHASE5,
    # §6.8.2's Phase-5 arm demotes the same Phase-5 set.
    SHUFFLED_EVENT_CONTROL_ID + ".phase5": _OUTCOMES_READ_THROUGH_PHASE5,
    # §6.8.3's Phase-5 arm at set scale (generator (ii) through the M_b primary: Phase 5 reaches
    # target power at ρ_w, the Test-A gate's point, and rises monotonically on the final curve —
    # amendment 2026-09-25, eighth entry; it read "anywhere on the curve") gates 1, 4 and 6. NOT 8: (ii) is coupling the
    # aggregate also catches; 8's positive control is §6.8(v). Read off the event-set verdict since
    # 2026-09-25; it was the legacy sweep's phase5_injection_passed.
    EVENT_SET_CONTROL_ID + ".phase5": frozenset({1, 4, 6}),
    # §6.7's Phase-5 floor undefined (Phase 5 never reaches 0.80 on the final curve): a Phase 5
    # the central reading carries has no clean-rejection zone, so the outcomes that read it there
    # are not reached through it (§6.8, "Replicate counts"; amendment 2026-11-10, sixth entry,
    # decision 4). Reported; it blocks nothing. The same curve fails the arm above, which already
    # takes 1 and 4. Outcome 8 is not taken: Phase 5's zone reads the floor of the reading that
    # carries it, and a Phase 5 the period reading carries is read against the period floor, which
    # lock-in always has (§7.4, §9.2; amendment 2026-12-08, seventeenth entry). From 2026-11-12
    # (lock-in reminder 19) to that amendment this row took 8 too. A centrally carried Phase 5
    # with no floor still reads no clean-rejection zone, through ``outcome.read_phase5``.
    EVENT_SET_CONTROL_ID + ".phase5_floor": frozenset({1, 4}),
    # §6.8.3 generator (iii) at set level (the K4 build; amendment 2026-09-27, third entry). Either
    # curve not monotone demotes 6, as decided on 2026-09-25 (fourth entry): (iii) is what "confirms
    # Phase 5 separates (ii) from (iii) (Outcome 1 vs Outcome 6)" (§6.8 item 3). Phase 5 above its
    # 0.10 separation bar on (iii) demotes the Phase-5 arm's set {1, 4, 6}: a Phase 5 that fires on
    # non-relational variance routes a variance effect to Outcome 1 or 4. A missing verdict, an
    # unreadable curve or a Test A that never saw (iii) left the separation unmeasured, and demotes
    # the same set, since a missing verdict never scores better than a failed one (amendment
    # 2026-09-25, sixth entry). (i) and (iv) demote nothing; their findings are reported
    # (_warning_entries_for_generator_i and _warning_entries_for_generator_iv).
    GENERATOR_III_CONTROL_ID: frozenset({1, 4, 6}),
    GENERATOR_III_CONTROL_ID + ".monotone": frozenset({6}),
    # §6.8(v)'s set-level control missing, or a harness that never rejected: it measured nothing,
    # so Outcome 8 is unreachable as a confirmatory outcome and lock-in proceeds (amendment
    # 2026-09-25, sixth entry). A dead harness was refused and a missing verdict only warned, so
    # deleting the dead verdict turned a refused lock-in into a permitted one (review finding C1).
    # A live verdict's shortfalls are reported findings
    # (_warning_entries_for_outcome8_power_control).
    OUTCOME8_SET_CONTROL_ID: frozenset({8}),
    # §6.8.4 failure: every outcome read through a §7.6 locus (amendment 2026-09-25, fourth
    # entry). It demoted 4 and 12 only, though 1 and 6 route on the same correlation locus as 4
    # (review finding K3).
    XOR_ABLATION_CONTROL_ID: frozenset({1, 4, 6, 12}),
    # §6.8.5(a): a Type-I failure of the Phase-4 enrichment control demotes the outcomes that
    # consume the enrichment verdict (§6.8.5, "as for §6.8.2"). The aggregator read only the
    # verdict's overall `passed` and called every failure a reported finding (review K5). A missing
    # §6.8.5 verdict leaves (a) unmeasured and demotes the same set (amendment 2026-09-25, sixth
    # entry); it only warned, so deleting a failed verdict restored five outcomes (review C1).
    PHASE4_ENRICHMENT_CONTROL_ID + ".type_i": _OUTCOMES_MISSING_PHASE4_CONTROL,
    # §6.8.6's gate-validation: a gate that cannot tell a uniform effect from one egg's cannot
    # separate Outcomes 6 and 7, nor license the survival Outcomes 1, 4 and 12 also need (§10, added
    # 2026-10-30, seventh entry; ninth entry). A missing verdict had no consequence, so lock-in
    # passed with the control never run (the controls/ round, chunk 3, lens 1, K6).
    GENUINENESS_VALIDATION_CONTROL_ID: frozenset({1, 4, 6, 7, 12}),
    # Its period arm, the same row (§10: "either half of either arm (central or period), or either
    # verdict missing"; amendment 2026-11-30, third entry), keyed apart so ``demoted_by`` names
    # which arm failed. It demotes every outcome reading the gate, not only results the period rule
    # carries: which rule carries is read after unblinding (the amendment's "chosen over").
    GENUINENESS_PERIOD_CONTROL_ID: frozenset({1, 4, 6, 7, 12}),
    # §9.3 (block length) and the enrichment verdict's descriptive-only zone demoted the same set
    # from the fourth 2026-09-25 entry. The fifth retired both: the aggregate's null is an exact
    # shift group (whole days; whole weeks since 2026-10-10), with no block length to calibrate.
}

#: The rows of §10's map that demote a phase as well as their outcomes, by gate key, and the phase
#: each demotes: "A row demotes a phase only where the failed control is that phase's own Type-I
#: calibration: the Phase-5 arms of §6.8.1 and §6.8.2 demote Phase 5 to exploratory supplementary
#: analysis, and §6.8.5(a) does the same for Phase 4" (§10's first bullet; amendment 2026-11-28,
#: seventh entry). The phase goes with its row, so a row that fires on a verdict missing or not
#: recorded demotes the phase as it demotes the row's outcomes: a missing verdict never scores
#: better than a failed one (amendment 2026-09-25, sixth entry). Every other row demotes only its
#: outcomes. Until 2026-12-06 the gate stated no phase demotion, and the drafts listed it as theirs
#: to complete (:mod:`gcpsig.supervised.demotion_drafts`).
PHASES_DEMOTED_BY: Final[dict[str, str]] = {
    PSEUDORANDOM_CONTROL_ID + ".phase5": PHASE_5,
    SHUFFLED_EVENT_CONTROL_ID + ".phase5": PHASE_5,
    PHASE4_ENRICHMENT_CONTROL_ID + ".type_i": PHASE_4,
}


@dataclass(frozen=True)
class LockInVerdict:
    """Aggregated lock-in decision.

    Attributes
    ----------
    lock_in_permitted
        The master gate. ``True`` iff every refusal condition and every
        blocking gate passed. Pass-through gate failures (which only
        demote outcomes) do not flip this to ``False``.
    lock_in_failure_reasons
        Severity-prefixed list of every finding. Each entry starts with
        one of ``"REFUSAL:"``, ``"BLOCKING:"``, or ``"WARNING:"``.
        Refusal and blocking entries flip :attr:`lock_in_permitted` to
        ``False``; warnings document demoted §7.4 outcomes (whether from
        pass-through gate failures or from not-yet-implementable phases)
        without blocking lock-in. Until 2026-12-06 the list was never empty, since 7, 9
        and 10 were held not yet implementable; they are read through §10's map since. (6
        waited on generator (iii)'s set-level measurement until the K4 build; a missing (iii)
        verdict now demotes {1, 4, 6}.)
    verdict_files_read
        Absolute paths of every JSON file the aggregator consulted,
        sorted lexicographically for determinism.
    verdicts
        Mapping ``control_id → full verdict envelope``. The envelope is
        the raw JSON document — ``{schema_version, control_id,
        timestamp, git_commit, notes, result}`` — preserved verbatim so
        consumers can re-audit any field without re-reading disk.
    reachable_outcomes
        Mapping ``outcome_number → True`` for the §7.4 outcomes that
        remain confirmatory under the current verdict set. Outcomes
        absent from this mapping are unreachable; the reasons are in
        :attr:`unreachable_outcomes`.
    unreachable_outcomes
        Mapping ``outcome_number → list[reason_str]`` for the §7.4
        outcomes that are demoted. Each reason is human-readable and
        names the demoting control (e.g. ``"§6.8.4 failed"``) or the
        not-yet-implementable phase.
    config_audit_passed
        ``True`` iff every verdict's audited fields match
        :data:`PREREGISTERED_DEFAULTS`.
    config_audit_failures
        One string per deviation in the form
        ``"<control_id>.<key>: expected <expected>, got <actual>"``.
    git_commit_audit_passed
        ``True`` iff every verdict's ``git_commit`` is a non-empty string other than
        :data:`gcpsig.controls.runners._verdict.GIT_COMMIT_UNAVAILABLE`.
    import_tie_passed
        ``True`` iff every verdict's import manifest names the registration commit R's blob for
        every module it imported and for its driver, from a clean tree; ``None`` before R is
        recorded, when the tie is not read (a warning says so). It replaced
        ``temporal_consistency_passed``, the mtime rule (amendment 2026-11-13, third entry).
    aggregation_timestamp
        UTC timestamp at which the aggregation ran. Recorded for audit
        only; not used in any decision logic.
    """

    lock_in_permitted: bool
    lock_in_failure_reasons: list[str]
    verdict_files_read: list[Path]
    verdicts: dict[str, dict[str, Any]]
    reachable_outcomes: dict[int, bool]
    unreachable_outcomes: dict[int, list[str]]
    config_audit_passed: bool
    config_audit_failures: list[str]
    git_commit_audit_passed: bool
    import_tie_passed: bool | None
    aggregation_timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    #: For each outcome demoted by a gate, the keys of :data:`_OUTCOMES_DEPENDING_ON` that demote
    #: it. §10 reports such an outcome "as exploratory, naming the failed control"; the control was
    #: named only in prose, so a consumer had to parse text (review finding S6, 2026-09-25). The
    #: §7.4 assembly reads it through ``gcpsig.supervised.outcome.assemble_reported_outcome``
    #: (``s1-lock-in-exploratory-join``, 2026-11-28). A not-yet-evaluable outcome has an entry when
    #: a failing row names it; until 2026-11-28 the reachability loop skipped them before reading
    #: the gates, so 7, then one, never had one. None is not yet evaluable since 2026-12-06, so every
    #: unreachable outcome has an entry here. :attr:`unreachable_outcomes` holds every unreachable
    #: outcome.
    demoted_by: dict[int, tuple[str, ...]] = field(default_factory=dict)
    #: ``True`` iff ``configs/registered.yaml`` holds exactly what each value's producer gives and
    #: is tied to R and to the lock record's R; ``None`` before K, when no lock record is given and
    #: the file is not read (``s1-registered-values``).
    registered_audit_passed: bool | None = None
    #: Every difference that check found, by key
    #: (:func:`gcpsig.controls.runners.registered_writer.check_registered`); each refuses lock-in.
    registered_mismatches: tuple[RegisteredMismatch, ...] = ()
    #: The primary battery tests §10 demotes to exploratory at lock-in, by section (``"§6.9.9"``),
    #: each with the gate keys that demote it, as :attr:`demoted_by` holds an outcome's: §6.9.9's
    #: validation (:data:`MASK_FAMILY_VALIDATION_CONTROL_ID`) failing, missing or unreadable. A
    #: demoted test is reported descriptively and left out of §7.7's rules (§10); a demoted §6.9.9
    #: leaves a base Outcome 8 no engaged test, so §7.7's rule 4 reports it under §7.5 with the
    #: caveat that the battery could not have attributed it. The outcome stays reachable.
    demoted_tests: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: Each demoted test's reasons, one per key of :attr:`demoted_tests`, in its order.
    demoted_test_reasons: dict[str, list[str]] = field(default_factory=dict)
    #: The phases §10 demotes to exploratory supplementary analysis at lock-in (``"Phase 4"``,
    #: ``"Phase 5"``), each with the gate keys that demote it (:data:`PHASES_DEMOTED_BY`): Phase 5 by
    #: §6.8.1's or §6.8.2's Phase-5 arm, Phase 4 by §6.8.5(a). A demoted phase "is reported
    #: descriptively rather than inferentially, in its own tables, with the failure stated beside
    #: it; its tests are not ledger entries" (§10). Each key also demotes its row's outcomes, so it
    #: is in :attr:`demoted_by` too. K's demotions file carries it for the outcome report
    #: (:mod:`gcpsig.supervised.lock_in_demotions`, form 3).
    demoted_phases: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: Each demoted phase's reasons, one per key of :attr:`demoted_phases`, in its order: the
    #: reason the gate gives that key's row.
    demoted_phase_reasons: dict[str, list[str]] = field(default_factory=dict)
    #: The carry-over the gate read at a registration commit after the first, R′ (the Lock-in
    #: clause, "How R′ is made, recorded and checked"; amendment 2026-12-10, seventh entry): for
    #: each verdict file, whether it carried over, and for each that did not, the files the fix
    #: changed under it (:func:`carry_over_reading`). ``None`` with R alone recorded, when nothing
    #: carries over.
    carry_over: CarryOver | None = None


def aggregate_verdicts(
    verdict_dir: Path,
    config_path: Path,
    *,
    registration: str | None = None,
    lock_record: Path | None = None,
) -> LockInVerdict:
    """Aggregate every verdict file under ``verdict_dir`` into one decision.

    Parameters
    ----------
    verdict_dir
        Directory containing the calibration verdict JSON files. Every
        ``*.json`` file directly inside (non-recursive) is read. A file
        whose ``control_id`` does not appear in :data:`KNOWN_CONTROL_IDS`
        is kept in :attr:`verdicts` and refuses lock-in: the gate cannot
        read it, and a failed verdict under an unrecognised id was once
        silently ignored (review finding K6, 2026-09-25).
    config_path
        Path to ``configs/registered.yaml``, or a stand-in for it before K. It must exist. Before
        K (``lock_record`` is ``None``) its content is not read: the file does not exist yet, and
        the gate's verdict is what it is written from. After K it is loaded and validated
        (:func:`gcpsig.registered.load_registered`), and each value is compared with what its
        producer's verdict gives (:func:`gcpsig.controls.runners.registered_writer.
        check_registered`); a difference, a value no built producer gives, or a file tied to
        another registration commit refuses lock-in. (Its mtime was read until amendment
        2026-11-13, third entry.)
    registration
        The registration commit R the verdicts are tied to. ``None`` reads it from the
        pre-registration's header (:func:`gcpsig.audit.post_lock_freeze.registration_commit`);
        before registration there is none, and the tie is reported as not read.
    lock_record
        The calibration lock record committed with K (``configs/calibration_lock_record.yaml``),
        read after K so that the gate reads the verdict files K recorded and no others: a file the
        record does not name, a named file that is absent, or one whose SHA-256, size, commit or
        control does not match refuses lock-in
        (:func:`gcpsig.controls.runners.lock_record.check_lock_record`). ``None`` before K, when
        the record does not exist yet and the gate's verdict is what it is written from.

    Returns
    -------
    LockInVerdict

    Raises
    ------
    FileNotFoundError
        If ``verdict_dir`` does not exist or ``config_path`` does not
        exist.
    ValueError
        If two verdict files declare the same ``control_id`` (the
        verdict directory is meant to be at most one verdict per
        calibration step; a duplicate is a structural error, not a
        decision the aggregator should silently make for the operator);
        or a ``*.json`` entry is not a file, is not valid JSON, is not an object, lacks a
        required field, or has a ``control_id`` that is not a string
        (:func:`gcpsig.controls.runners._verdict.read_verdict_directory`); or ``lock_record`` is
        not a valid record (:func:`gcpsig.controls.runners.lock_record.load_lock_record`); or,
        with ``lock_record``, ``config_path`` is not a valid registered.yaml
        (:class:`gcpsig.registered.RegisteredValuesError`).
    """
    verdict_dir = Path(verdict_dir)
    config_path = Path(config_path)
    if not verdict_dir.is_dir():
        raise FileNotFoundError(f"verdict directory does not exist: {verdict_dir}")
    if not config_path.is_file():
        raise FileNotFoundError(f"config file does not exist: {config_path}")

    read = read_verdict_directory(verdict_dir)
    files = [file_path for file_path, _ in read]
    verdicts: dict[str, dict[str, Any]] = {envelope["control_id"]: envelope for _, envelope in read}

    if registration is None:
        registration = _registration_in_header(_PREREG_PATH.read_text(encoding="utf-8"))

    findings: list[str] = []
    registered_audit_passed: bool | None = None
    registered_mismatches: tuple[RegisteredMismatch, ...] = ()
    if lock_record is not None:
        record = load_lock_record(lock_record)
        record_failures = check_lock_record(record, verdict_dir)
        findings.extend(_prefix(_prefix(record_failures, "lock record"), SEVERITY_REFUSAL))
        # After K: K's other file, every value against the verdict that produced it, the file tied
        # to R and to the record's R (s1-registered-values).
        registered_mismatches = tuple(
            check_registered(
                load_registered(config_path),
                verdicts,
                registration=registration,
                record_registration=record.registration_commit,
            )
        )
        registered_audit_passed = not registered_mismatches
        findings.extend(
            _prefix(
                _prefix([f"{m.key}: {m.reason}" for m in registered_mismatches], "registered.yaml"),
                SEVERITY_REFUSAL,
            )
        )

    git_commit_audit_passed, git_failures = _audit_git_commits(verdicts)
    findings.extend(_prefix(git_failures, SEVERITY_REFUSAL))

    config_audit_passed, config_failures = _audit_config_echoes(verdicts)
    findings.extend(_prefix(_prefix(config_failures, "config audit"), SEVERITY_REFUSAL))

    stand_in_failures = _audit_synthetic_stand_in(verdicts)
    findings.extend(_prefix(stand_in_failures, SEVERITY_REFUSAL))
    findings.extend(_prefix(_audit_main_set_before_lock(verdicts), SEVERITY_REFUSAL))

    findings.extend(_prefix(_audit_unknown_control_ids(verdicts), SEVERITY_REFUSAL))
    findings.extend(_prefix(_audit_run_integrity(verdicts), SEVERITY_REFUSAL))

    import_tie_passed, tie_failures = _audit_import_tie(verdicts, registration)
    if import_tie_passed is None:
        findings.append(
            f"{SEVERITY_WARNING}: import tie not read: no registration commit R is recorded "
            "(the Lock-in clause; amendment 2026-11-13, third entry)"
        )
    findings.extend(_prefix(tie_failures, SEVERITY_REFUSAL))
    carry_over, carry_over_failures = carry_over_reading(read, registration)
    findings.extend(_prefix(carry_over_failures, SEVERITY_REFUSAL))
    if lock_record is not None:
        stated = carry_over_record_failures(load_lock_record(lock_record), carry_over)
        findings.extend(_prefix(_prefix(stated, "lock record"), SEVERITY_REFUSAL))

    blocking_failures = _check_blocking_gates(verdicts)
    findings.extend(_prefix(blocking_failures, SEVERITY_BLOCKING))

    reachable, unreachable, demoted_by = _evaluate_outcome_reachability(verdicts)
    demoted_phases, demoted_phase_reasons = _phase_demotions(verdicts)
    # §9.4's battery verdict is re-derived from its deposit before any of it is read (option A).
    battery_failures = _battery_verdict_failures(verdicts, read, verdict_dir)
    findings.extend(_prefix(battery_failures, SEVERITY_REFUSAL))
    demoted_tests, demoted_test_reasons = _battery_test_demotions(verdicts, battery_failures)
    # registered.yaml's battery.surviving_tests is the battery's own reading of the same tests,
    # and K locks both: they must agree. A verdict that does not re-derive is refused above.
    if not battery_failures:
        findings.extend(
            _prefix(_battery_survivors_failures(verdicts, demoted_tests), SEVERITY_REFUSAL)
        )
    findings.extend(_warning_entries_for_demoted_outcomes(unreachable))
    findings.extend(_warning_entries_for_demoted_phases(demoted_phase_reasons))
    findings.extend(_warning_entries_for_demoted_tests(demoted_test_reasons))
    findings.extend(_warning_entries_for_owed_phase5_control(reachable))
    findings.extend(_warning_entries_for_outcome8_power_control(reachable, verdicts))
    findings.extend(_warning_entries_for_outcome8_summary_breakdown(verdicts))
    findings.extend(_warning_entries_for_generator_i(verdicts))
    findings.extend(_warning_entries_for_generator_iv(verdicts))
    findings.extend(_warning_entries_for_phase4_control(reachable, verdicts))
    findings.extend(_warning_entries_for_ignored_verdicts(verdicts))
    findings.extend(_warning_entries_for_period_reading(verdicts))

    lock_in_permitted = not any(
        entry.startswith(f"{SEVERITY_REFUSAL}:") or entry.startswith(f"{SEVERITY_BLOCKING}:")
        for entry in findings
    )

    return LockInVerdict(
        lock_in_permitted=lock_in_permitted,
        lock_in_failure_reasons=findings,
        verdict_files_read=files,
        verdicts=verdicts,
        reachable_outcomes=reachable,
        unreachable_outcomes=unreachable,
        config_audit_passed=config_audit_passed,
        config_audit_failures=config_failures,
        git_commit_audit_passed=git_commit_audit_passed,
        import_tie_passed=import_tie_passed,
        demoted_by=demoted_by,
        registered_audit_passed=registered_audit_passed,
        registered_mismatches=registered_mismatches,
        demoted_tests=demoted_tests,
        demoted_test_reasons=demoted_test_reasons,
        demoted_phases=demoted_phases,
        demoted_phase_reasons=demoted_phase_reasons,
        carry_over=carry_over,
    )


# ---------------------------------------------------------------------------
# File reading
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Audits
# ---------------------------------------------------------------------------


def _audit_git_commits(verdicts: Mapping[str, dict[str, Any]]) -> tuple[bool, list[str]]:
    """Check that every verdict names the commit of the code that ran it."""
    failures: list[str] = []
    for control_id, envelope in verdicts.items():
        commit = envelope.get("git_commit")
        if commit == GIT_COMMIT_UNAVAILABLE:
            failures.append(
                f"git commit audit: verdict {control_id!r} has "
                f"git_commit={GIT_COMMIT_UNAVAILABLE!r} (the runner could not resolve the "
                "code's commit: its source tree is not a git repository, git is missing, or the "
                "call timed out)"
            )
        # An empty or non-string commit identifies no code either (review, seams lens, 2026-09-25).
        # It was reported as the sentinel, and blamed on the runner, which never writes one
        # (linear lens L5, 2026-09-26).
        elif not isinstance(commit, str) or not commit.strip():
            failures.append(
                f"git commit audit: verdict {control_id!r} has git_commit={commit!r}, which "
                "names no commit"
            )
    return (not failures), failures


def _audit_config_echoes(
    verdicts: Mapping[str, dict[str, Any]],
) -> tuple[bool, list[str]]:
    """Compare each verdict's audited fields against pre-registered defaults."""
    failures: list[str] = []
    for control_id, envelope in verdicts.items():
        if control_id not in PREREGISTERED_DEFAULTS:
            continue
        expected = PREREGISTERED_DEFAULTS[control_id]
        if (
            control_id == EVENT_SET_CONTROL_ID
            and envelope["result"].get("phase5_floor") is None
            and _phase5_floor_undefined(envelope["result"])
        ):
            # An undefined Phase-5 floor has no geometry to audit; a missing one is refused by
            # _floor_failures and still audited here (review, chunk 4, I2).
            expected = {k: v for k, v in expected.items() if not k.startswith("phase5_floor.")}
        if control_id == EVENT_SET_CONTROL_ID and _event_set_calibration_failed(envelope["result"]):
            # A failure record has only what ran: pass 1, and the selection if one was made (S5).
            absent = ["final_curve.", "threshold.", "phase5_floor.", "testc_floor."]
            if not isinstance(envelope["result"].get("selection"), dict):
                absent.append("selection.")
            expected = {k: v for k, v in expected.items() if not k.startswith(tuple(absent))}
        if control_id == PHASE4_ENRICHMENT_CONTROL_ID:
            expected, arm_failures = _phase4_stream_expectation(envelope["result"], expected)
            failures.extend(f"{control_id}.{f}" for f in arm_failures)
        actual = _audit_config_for(control_id, envelope["result"])
        for key, expected_value in expected.items():
            actual_value = actual.get(key, _MISSING)
            if not _values_equal(actual_value, expected_value):
                failures.append(
                    f"{control_id}.{key}: expected {expected_value!r}, got {actual_value!r}"
                )
    return (not failures), failures


#: The §6.8.5 row's stream tables besides the Type-I arms', read for the parts a verdict records.
_PHASE4_PART_STREAM_KEYS: Final[frozenset[str]] = frozenset(
    {
        "knn_streams",
        "response_streams",
        "positive_streams",
        "recall_plant_stream",
        "scan_archive_stream",
    }
)


def _phase4_stream_expectation(
    result: Mapping[str, Any], expected: Mapping[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Return §6.8.5's expected echo for the arms this verdict records, and its arms' own failures.

    The echo states the streams of the arms composed, so an arm not run is absent from it as from
    ``type_i.arms``: (a) then reads "not recorded", which demotes, rather than a stream deviation,
    which refuses. Each arm's own ``stream`` must be its registered one too, since the echo is a copy
    the gate would otherwise read alone: arms on the design streams under an echo of the registered
    ones passed (the ``scripts/`` round, lens 4, S2).

    The other parts' streams are expected for the parts the verdict records
    (:func:`~gcpsig.controls.runners.phase4_enrichment_control.part_streams`), the kNN archives' by
    the models it checked; a part not composed is absent from the echo as from the verdict.
    """
    type_i = result.get("type_i")
    raw_positive = result.get("positive")
    positive: Mapping[str, Any] = raw_positive if isinstance(raw_positive, Mapping) else {}
    knn = type_i.get("knn_crosscheck") if isinstance(type_i, Mapping) else None
    knn = knn if isinstance(knn, list) else []
    parts = present_parts(
        arms=(type_i.get("arms") if isinstance(type_i, Mapping) else None) or [],
        knn=knn,
        tod_matched_rate=positive.get("tod_matched_rate"),
        fidelity=type_i.get("fidelity") if isinstance(type_i, Mapping) else None,
        recall=positive.get("recall"),
        diurnality=result.get("diurnality"),
    )
    expected = {k: v for k, v in expected.items() if k not in _PHASE4_PART_STREAM_KEYS}
    expected.update(part_streams(parts, [k.get("label") for k in knn if isinstance(k, Mapping)]))
    arms = type_i.get("arms") if isinstance(type_i, Mapping) else None
    if not isinstance(arms, list):
        return dict(expected), []
    labels = [a.get("label") for a in arms if isinstance(a, Mapping)]
    streams = {label: TYPE_I_STREAMS.get(label) for label in labels if isinstance(label, str)}
    failures = []
    for arm in arms:
        if not isinstance(arm, Mapping):
            continue  # a malformed arm is refused by the record audit
        label = arm.get("label")
        registered = TYPE_I_STREAMS.get(label) if isinstance(label, str) else None
        stream = arm.get("stream", _MISSING)
        if not _values_equal(stream, registered):
            failures.append(f"type_i.arms[{label}].stream: expected {registered!r}, got {stream!r}")
    return {**expected, "type_i_streams": streams}, failures


def _audit_synthetic_stand_in(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse a §6.8.1, §6.8.2 or §6.8.5 verdict that lacks a real-substrate marker.

    Each runner's :data:`gcpsig.controls.synthetic` and real paths produce structurally identical
    verdict envelopes; only the ``synthetic_stand_in`` flag distinguishes them. The lock-in audit
    refuses to lock until each has been re-executed on its real substrate with
    ``synthetic_stand_in=False``. §6.8.1's substrate is a pseudorandom clone of the tuning-span
    archive (amendment 2026-11-10, fifth entry; GCP's own dataset no longer exists), and a stand-in
    without the archive's structure does not certify lock-in. It was accepted until 2026-09-25 (K7).

    The Phase-4 run is not among them: it is the main-set analysis, refused at lock-in by
    :func:`_audit_main_set_before_lock`. Until amendment 2026-10-02 this audit demanded its real
    verdict, so a main-set run made before lock-in passed and a dry run was refused (review,
    controls/runners chunk 6, K2).
    """
    failures: list[str] = []
    for control_id in (
        PSEUDORANDOM_CONTROL_ID,
        SHUFFLED_EVENT_CONTROL_ID,
        PHASE4_ENRICHMENT_CONTROL_ID,
    ):
        envelope = verdicts.get(control_id)
        if envelope is None:
            # Absence is handled by the outcome-reachability /
            # blocking-gate logic, not here.
            continue
        config_echo = envelope["result"].get("config_echo")
        if not isinstance(config_echo, dict) or config_echo.get("synthetic_stand_in") is not False:
            failures.append(
                f"{control_id} synthetic-stand-in audit: verdict "
                "config_echo does not declare synthetic_stand_in=False; the control has not "
                "been run on its real substrate (the pseudorandom clone of the tuning-span archive "
                "for §6.8.1, the tuning-set archive for §6.8.2, the real scan for §6.8.5; see "
                "docs/phase6_diagnostics.md 2026-05-14)"
            )
    return failures


def _audit_main_set_before_lock(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse a Phase-4 verdict that is not a declared synthetic stand-in.

    The Lock-in clause: "The first analytical run on the main set ... begins only after this
    document is OSF-registered". The Phase-4 run scores the main set and reads its events, so a
    real one present at lock-in is a main-set analysis made before it. A declared stand-in
    (``synthetic_stand_in: true``) is a dry run of the runner; :func:`_audit_config_echoes` checks
    its constants. A verdict that does not declare itself a stand-in is read as real (amendment
    2026-10-02, the owner's decision on review finding K2).
    """
    envelope = verdicts.get(PHASE4_ANOMALY_SCAN_CONTROL_ID)
    if envelope is None:
        return []
    result = envelope["result"]
    config_echo = result.get("config_echo")
    # Both copies of the flag must say True: the echo alone admitted a verdict whose top level read
    # the string "False" (review, chunk 6, I2). The flag is self-declared; nothing in a verdict or
    # its archive can tie it to the archive that ran, and that limit is disclosed.
    if (
        result.get("synthetic_stand_in") is True
        and isinstance(config_echo, dict)
        and config_echo.get("synthetic_stand_in") is True
    ):
        return []
    return [
        f"{PHASE4_ANOMALY_SCAN_CONTROL_ID}: a verdict that is not a declared synthetic stand-in "
        "is present at lock-in. The Phase-4 run analyses the main set, which the Lock-in clause "
        "allows only after lock-in."
    ]


def _audit_unknown_control_ids(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse a verdict whose ``control_id`` the gate does not know.

    Unknown ids were kept and skipped, so a failed verdict under an unrecognised id, such as the
    calibration driver's checkpoints, was silently ignored (review finding K6, 2026-09-25).
    """
    return [
        f"unknown control_id {control_id!r}: the lock-in gate cannot read this verdict"
        for control_id in sorted(verdicts)
        if control_id not in KNOWN_CONTROL_IDS
    ]


def _phase4_control_span_failures(envelope: dict[str, Any] | None) -> list[str]:
    """Report a §6.8.5 verdict whose grid is not the main set's whole days, as a bare entry."""
    if envelope is None:
        return []
    echo = envelope["result"].get("config_echo")
    start = echo.get("grid_start") if isinstance(echo, dict) else None
    days = echo.get("grid_days") if isinstance(echo, dict) else None
    expected_start = datetime(
        MAIN_SET[0].year, MAIN_SET[0].month, MAIN_SET[0].day, tzinfo=timezone.utc
    )
    expected_days = (MAIN_SET[1] - MAIN_SET[0]).days + 1
    try:
        read_start = datetime.fromisoformat(start) if isinstance(start, str) else None
    except ValueError:
        read_start = None
    if read_start != expected_start or type(days) is not int or days != expected_days:
        return [
            f"{PHASE4_ENRICHMENT_CONTROL_ID}: grid {start!r} for {days!r} days is not the main "
            f"set, {expected_start.isoformat()} for {expected_days} days"
        ]
    return []


def _phase4_control_calendar_failures(envelope: dict[str, Any] | None) -> list[str]:
    """Report a §6.8.5 verdict not read on :data:`PHASE4_CALENDAR_SHA256`, as a bare entry.

    A missing digest is refused like a wrong one: the gate cannot tell which calendar ran.
    """
    if envelope is None:
        return []
    echo = envelope["result"].get("config_echo")
    digest = echo.get("calendar_sha256") if isinstance(echo, dict) else None
    if digest != PHASE4_CALENDAR_SHA256:
        return [
            f"{PHASE4_ENRICHMENT_CONTROL_ID}: read on calendar {digest!r}, not the registered "
            f"{PHASE4_CALENDAR_SHA256}"
        ]
    return []


def _rederive_phase4_type_i(result: Mapping[str, Any]) -> bool | None:
    """Re-derive §6.8.5 (a) from the counts the verdict records.

    ``False`` on a failed or unreadable part, ``None`` while a part is missing, ``True`` only when
    every part is present and passes. The rule is the registered one, read here rather than from the producer's ``passed``: each of
    the eight arms passes below :func:`binomial_fail_at` at 0.01 and 0.005 / 8, each of the seven
    kNN checks below 22 of 1,000, and the fidelity check's three Q sum below 38.94 (amendments
    2026-09-26, 2026-10-02; review, controls/runners chunk 6, S2). The raw p-values are not
    recorded, so each count is still the producer's.
    """
    type_i = result.get("type_i")
    if not isinstance(type_i, Mapping):
        return None
    arms = type_i.get("arms") or []
    knn = type_i.get("knn_crosscheck") or []
    fidelity = type_i.get("fidelity")
    failed = False
    arm_labels: set[Any] = set()
    for arm in arms:
        n, k = (arm.get("n_reps"), arm.get("n_rejected")) if isinstance(arm, Mapping) else (0, 0)
        if type(n) is not int or type(k) is not int or n < 1 or not 0 <= k <= n:
            return False
        arm_labels.add(arm.get("label"))
        failed |= k >= binomial_fail_at(n, PHASE4_ENRICHMENT_TYPE_I, TYPE_I_ARM_SIZE)
    knn_labels: set[Any] = set()
    for check in knn:
        n, k = (
            (check.get("n_reps"), check.get("n_rejected")) if isinstance(check, Mapping) else (0, 0)
        )
        if n != KNN_CROSSCHECK_REPLICATES or type(k) is not int or not 0 <= k <= n:
            return False
        knn_labels.add(check.get("label"))
        failed |= k >= KNN_CROSSCHECK_FAIL_AT
    if fidelity is not None:
        q = fidelity.get("q") if isinstance(fidelity, Mapping) else None
        pooled = fidelity.get("pooled_q") if isinstance(fidelity, Mapping) else None
        if (
            not isinstance(q, list)
            or len(q) != FIDELITY_REPLICATES
            or not all(isinstance(v, int | float) and math.isfinite(v) for v in q)
            or not isinstance(pooled, int | float)
            or not math.isclose(math.fsum(q), pooled, rel_tol=1e-9, abs_tol=1e-9)
        ):
            return False
        failed |= not pooled < FIDELITY_BAND
    if failed:
        return False
    models = {m.label for m in STRUCTURED_MODELS}
    complete = (
        arm_labels == {"null_substrate", *models} and knn_labels == models and fidelity is not None
    )
    return True if complete else None


def _phase4_control_record_failures(envelope: dict[str, Any] | None) -> list[str]:
    """Report a §6.8.5 verdict whose (a) contradicts its counts, or whose parts name no commit.

    Bare entries; the caller prefixes ``REFUSAL``. Amendment 2026-10-02, fourth entry (review,
    chunk 6, S2 and S3): the gate read the producer's ``type_i.passed`` and the writer's commit,
    and so certified rules and code it never saw.
    """
    if envelope is None:
        return []
    result = envelope["result"]
    out = []
    producer = (result.get("type_i") or {}).get("passed", _MISSING)
    derived = _rederive_phase4_type_i(result)
    if producer is not derived:
        out.append(
            f"{PHASE4_ENRICHMENT_CONTROL_ID}: type_i.passed={producer!r}, but its recorded counts "
            f"read {derived!r} under the registered rule"
        )
    type_i = result.get("type_i") if isinstance(result.get("type_i"), Mapping) else {}
    positive = result.get("positive") if isinstance(result.get("positive"), Mapping) else {}
    parts = present_parts(
        arms=type_i.get("arms") or [],
        knn=type_i.get("knn_crosscheck") or [],
        tod_matched_rate=positive.get("tod_matched_rate"),
        fidelity=type_i.get("fidelity"),
        recall=positive.get("recall"),
        diurnality=result.get("diurnality"),
    )
    out += [
        f"{PHASE4_ENRICHMENT_CONTROL_ID}: {why}"
        for why in commit_failures(result.get("part_commits", _MISSING), parts)
    ]
    return out


def _audit_run_integrity(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse control verdicts that could not have been the registered measurement.

    - §6.8.1 and §6.8.2 need at least :data:`MIN_NULL_CONTROL_REPLICATES` replicates.
    - A real-archive §6.8.2 verdict's event dates lie inside the tuning set, in order.
    - A §6.8.5 verdict's grid is the main set's whole days (amendment 2026-10-02: a 60-day grid
      passed; review, controls/runners chunk 6, K4), and its calendar the registered one (third
      entry: a control read on 1 event was admitted; review, chunk 6, I1).
    - The Test-A controls, the set-level §6.8(v) and generator (iii)/(iv) controls (their curves,
      and (iii)'s Phase-5 positive control), and the event-set verdict's final curve, §9.2
      threshold and §7.2 Test-C floor ran at the §9.1-selected c. The Phase-5 floor's c = 1 is
      checked in the config audit, beside pass 1's.
    - The §9.1 selection and the §9.2 threshold were measured at their curves' ρ*, and the
      event-set curves' points are the registered grid (:func:`_event_set_linkage_failures`);
      the set-level §6.8(v) curves' points are theirs (:func:`_outcome8_grid_failures`).
    - The §9 effect-size floors are present, at their ρ, and meet their count and median rules
      (:func:`_floor_failures`). This said it checked their c too, which moved out of it (review,
      chunk 4, linear LB8).
    - Every other Monte Carlo count meets the resolution rule's floor
      (:func:`_replicate_floor_failures`).
    - A §6.8.5 verdict's ``type_i.passed`` is what its recorded counts give under the registered
      rule, and each composed part names its computing commit
      (:func:`_phase4_control_record_failures`; amendment 2026-10-02, fourth and sixth entries).

    Each was accepted until 2026-09-25 (review findings K7, I1, I3, I7; amendment 2026-09-25,
    fourth and eighth entries).
    A set-level §6.8(v) harness that never rejected was refused here too (K4) until the sixth
    entry the same day made it demote Outcome 8 instead (review finding C1). Bare entries; the
    caller prefixes ``REFUSAL``.
    """
    failures: list[str] = []
    for control_id in (PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID):
        envelope = verdicts.get(control_id)
        if envelope is None:
            continue
        # The floor is read on the replicates the arms were computed on, not on the echoed request:
        # a 150-value stream echoing 200 passed (review, chunk 3, seams S1). Since 2026-11-30 the
        # verdict holds every replicate's five streams (null_control_verdict, amendment 2026-11-26,
        # fourth entry), and the achieved count is the one that has to clear the floor.
        stream = envelope["result"].get("replicates")
        n = len(stream) if isinstance(stream, list) else None
        if not isinstance(n, int) or n < MIN_NULL_CONTROL_REPLICATES:
            failures.append(
                f"{control_id}: {n!r} replicates recorded, below the registered minimum of "
                f"{MIN_NULL_CONTROL_REPLICATES}"
            )
    shuffled = verdicts.get(SHUFFLED_EVENT_CONTROL_ID)
    if shuffled is not None:
        echo = shuffled["result"].get("config_echo")
        dates = echo.get("event_dates") if isinstance(echo, dict) else None
        span = _date_span(dates)
        if span is None:
            failures.append(f"{SHUFFLED_EVENT_CONTROL_ID}: no readable event dates recorded")
        elif span[0] > span[1]:
            failures.append(
                f"{SHUFFLED_EVENT_CONTROL_ID}: event dates {span[0]}..{span[1]} run backwards"
            )
        elif span[0] < TUNING_SET[0] or span[1] > TUNING_SET[1]:
            failures.append(
                f"{SHUFFLED_EVENT_CONTROL_ID}: event dates {span[0]}..{span[1]} leave the tuning "
                f"set {TUNING_SET[0]}..{TUNING_SET[1]}"
            )
    failures.extend(_phase4_control_span_failures(verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)))
    failures.extend(_phase4_control_calendar_failures(verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)))
    failures.extend(_phase4_control_record_failures(verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)))
    selected_c = _selected_c(verdicts)
    if selected_c is not None:
        for control_id in (
            PSEUDORANDOM_CONTROL_ID,
            SHUFFLED_EVENT_CONTROL_ID,
            OUTCOME8_SET_CONTROL_ID,
            GENERATOR_I_CONTROL_ID,
            GENERATOR_III_CONTROL_ID,
            GENERATOR_IV_CONTROL_ID,
        ):
            envelope = verdicts.get(control_id)
            if envelope is None:
                continue
            echo = envelope["result"].get("config_echo")
            c_phi = echo.get("c_phi", _MISSING) if isinstance(echo, dict) else _MISSING
            if not _values_equal(c_phi, float(selected_c)):
                failures.append(
                    f"{control_id}: ran at c_phi={c_phi!r}, not the §9.1-selected c = {selected_c}"
                )
        # The final curve decides §6.8.3 and the threshold is §9.2's; both are at the selected c
        # by construction in one run, and neither was checked (review findings I3, I7). A missing
        # sub-result is BLOCKING in _check_blocking_gates, not reported twice here. The §7.2
        # Test-C floor is drawn there too: Test C reads no c, but every replicate's seed does, so
        # an unchecked c re-drew the floor unseen. Its check was dropped on the premise that the
        # floor's computation reads no c (amendment 2026-09-28, K8) and is restored (the owner's
        # decision on review finding LA1, chunk 4; amendment 2026-09-30, second entry). A missing
        # floor is refused in _floor_failures.
        event_set = verdicts[EVENT_SET_CONTROL_ID]["result"]
        for name in ("final_curve", "threshold", "testc_floor"):
            sub = event_set.get(name)
            if isinstance(sub, dict) and not _values_equal(
                sub.get("c_phi", _MISSING), float(selected_c)
            ):
                failures.append(
                    f"{EVENT_SET_CONTROL_ID}: its {name} ran at c_phi="
                    f"{sub.get('c_phi', _MISSING)!r}, not the §9.1-selected c = {selected_c}"
                )
        # (iii)'s Phase-5 positive control is drawn at the selected c too: M_b reads no c, but the
        # replicate seed does, and its power decides whether {1, 4, 6} are demoted. It was the one
        # c-seeded sub-result the gate never read (the owner's decision on review finding LB1,
        # chunk 4; amendment 2026-09-30, third entry). (iv) has no such point.
        for control_id in (OUTCOME8_SET_CONTROL_ID, *_GENERATOR_BATTERIES):
            envelope = verdicts.get(control_id)
            for name in ("curve", "phase5_positive_control"):
                sub = envelope["result"].get(name) if envelope is not None else None
                if isinstance(sub, dict) and not _values_equal(
                    sub.get("c_phi", _MISSING), float(selected_c)
                ):
                    failures.append(
                        f"{control_id}: its {name} ran at c_phi={sub.get('c_phi', _MISSING)!r}, "
                        f"not the §9.1-selected c = {selected_c}"
                    )
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    if event_set is not None and not _event_set_calibration_failed(event_set["result"]):
        failures.extend(_event_set_linkage_failures(event_set["result"]))
        failures.extend(_floor_failures(event_set["result"]))
    failures.extend(_outcome8_grid_failures(verdicts))
    failures.extend(_generator_grid_failures(verdicts))
    failures.extend(_replicate_floor_failures(verdicts))
    return failures


def _event_set_linkage_failures(result: Mapping[str, Any]) -> list[str]:
    """Refuse a selection or threshold not measured at the ρ its curve records.

    §9.1 selects at pass 1's ρ* and §9.2's threshold is measured at the final curve's ρ*, but
    nothing tied them together: re-running the curves, as the eighth entry's floors require, left
    the old selection and threshold standing, and the driver resumed every stage on file
    existence (review finding S1, 2026-09-25). The record satisfies both equalities exactly.
    """
    failures: list[str] = []
    pairs: list[tuple[str, Any, str, Any]] = []
    selection = result.get("selection")
    if isinstance(selection, dict):
        pairs.append(
            (
                "the §9.1 selection point",
                selection.get("rho_selection", _MISSING),
                "pass 1's rho*",
                _field(result.get("pass1_curve"), "rho_star"),
            )
        )
    threshold = result.get("threshold")
    if isinstance(threshold, dict):
        rho = threshold.get("rho", _MISSING)
        pairs.append(
            (
                "the §9.2 threshold's rho",
                rho,
                "the final curve's rho*",
                _field(result.get("final_curve"), "rho_star"),
            )
        )
        pairs.append(
            (
                "the §9.2 threshold's rho",
                rho,
                "rho_star_final",
                result.get("rho_star_final", _MISSING),
            )
        )
    for what, value, source, expected in pairs:
        v, e = _number(value), _number(expected)
        if v is None or e is None or not _values_equal(v, e):
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: {what} ({value!r}) is not {source} ({expected!r}); it was "
                "measured from another curve"
            )
    failures.extend(_rho_star_failures(result))
    # The points the gate decides on must be the registered grid its echo is audited against: the
    # §6.8.3 gate is recomputed from the final curve's points, and a curve of three points, one off
    # the grid, beside an 11-point echo was accepted (reuse lens, 2026-09-25, past the cap).
    for name in ("pass1_curve", "final_curve"):
        curve = result.get(name)
        if not isinstance(curve, dict):
            continue
        rhos = [_field(pt, "rho") for pt in (curve.get("points") or [])]
        if not _values_equal(rhos, EVENT_SET_GRID):
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: its {name}'s points are at {rhos!r}, not the registered "
                f"{len(EVENT_SET_GRID)}-point grid"
            )
    return failures


def _rho_star_failures(result: Mapping[str, Any]) -> list[str]:
    """Refuse an event-set curve whose stored ρ* is not where its own points cross the target.

    §9.1's selection point, §9.2's threshold and both §9 floors are tied to the curves' ρ* and ρ*_P5
    (S1, S5), and those were read as stored: a final curve whose points cross 0.80 at 4.6×10⁻⁵
    carried a stored ρ* of 4.1×10⁻⁴, and the threshold and Test-C floor measured there were
    accepted (linear lens LB1, 2026-09-26). The rule is the producer's own
    (:func:`~gcpsig.controls.runners.event_set_calibration.interpolate_crossing`, the first upward
    crossing, linear in log10 ρ) at the registered target, and every recorded curve re-derives
    bit for bit. ρ*_P5 is checked when every point records a Phase-5 power, as the producer
    computes it only then.
    """
    failures: list[str] = []
    target = float(DEFAULT_TARGET_POWER)
    checks = (
        ("pass1_curve", "rho_star", "test_a_power"),
        ("final_curve", "rho_star", "test_a_power"),
        ("final_curve", "phase5_rho_star", "phase5_joint_power"),
    )
    for name, key, power_field in checks:
        curve = result.get(name)
        if not isinstance(curve, dict):
            continue
        points = curve.get("points") or []
        rhos = [_number(_field(pt, "rho")) for pt in points]
        raw = [_field(pt, power_field) for pt in points]
        if key == "phase5_rho_star" and all(p is None or p is _MISSING for p in raw):
            continue
        powers = [_number(p) for p in raw]
        grid = [r for r in rhos if r is not None and r > 0]
        values = [p for p in powers if p is not None]
        if not points or len(grid) != len(points) or len(values) != len(points):
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: its {name}'s {key} cannot be re-derived: the curve does "
                f"not record a positive rho and a {power_field} at every point"
            )
            continue
        derived, _ = interpolate_crossing(grid, values, target=target)
        stored = curve.get(key, _MISSING)
        number = _number(stored)
        if derived is None:
            agrees = stored is None
        else:
            agrees = number is not None and _values_equal(number, derived)
        if not agrees:
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: its {name}'s {key} is {stored!r}, but its points cross "
                f"{target} at {derived!r}"
            )
    return failures


def _event_set_calibration_failed(result: Mapping[str, Any]) -> bool:
    """Whether an event-set verdict is a failure record: no final curve, and no selected c.

    A calibration whose pass 1 never reaches the target, or whose §9.1 selection fails, records
    itself as far as it ran (review, chunk 4, S5). Such a verdict BLOCKS on its reason in
    :func:`_check_blocking_gates`, so the audits of what it never measured are skipped rather than
    refused; skipping cannot help a verdict pass, since it blocks either way.
    """
    selection = result.get("selection")
    return not isinstance(result.get("final_curve"), dict) and (
        not isinstance(selection, dict) or selection.get("selected_c") is None
    )


def _phase5_floor_undefined(result: Mapping[str, Any]) -> bool:
    """Whether the final curve's own points never reach the target in Phase 5: no ρ*_P5 exists.

    Re-derived from the points by the producer's rule, as :func:`_rho_star_failures` checks the
    stored ρ*_P5; a curve that does not record a positive ρ and a Phase-5 power at every point is
    not read as undefined, so its missing floor is refused.
    """
    final = result.get("final_curve")
    if not isinstance(final, dict):
        return False
    points = final.get("points") or []
    rhos = [_number(_field(pt, "rho")) for pt in points]
    powers = [_number(_field(pt, "phase5_joint_power")) for pt in points]
    grid = [r for r in rhos if r is not None and r > 0]
    values = [p for p in powers if p is not None]
    if not points or len(grid) != len(points) or len(values) != len(points):
        return False
    derived, _ = interpolate_crossing(grid, values, target=float(DEFAULT_TARGET_POWER))
    return derived is None


def _floor_failures(result: Mapping[str, Any]) -> list[str]:
    """Check the §9 effect-size floors, routed into the gate (amendment 2026-09-25, ninth entry).

    The §6.7 Phase-5 floor and the §7.2 Test-C floor were driver checkpoints the gate could not
    read, so neither's replicate floor nor its source was checked, and the eighth entry's claim
    that the gate refuses a Phase-5 floor below 400 was false (review finding S5). Each must be
    present, at the resolution rule's floor, and measured where its definition puts it (its
    geometry is audited with every other sub-result's, in the config audit; reuse lens R4): the
    Phase-5 floor at the final curve's ρ*_P5, the Test-C floor at its ρ*. Each floor's c is
    checked elsewhere: the Phase-5 floor's in the config audit, beside pass 1's, and the Test-C
    floor's in :func:`_audit_run_integrity`'s selected-c loop (review, chunk 4, linear LA1). The
    Phase-5 floor's count follows the rate rule (its point is where Phase-5 power crosses 0.80);
    both are medians, so the median rule applies to each as well.
    """
    failures: list[str] = []
    final = result.get("final_curve")
    floor = result.get("phase5_floor")
    if not isinstance(floor, dict):
        # Undefined is not missing (amendment 2026-09-28, fourth entry; review, chunk 4, I2): where
        # Phase 5 never reaches the target on the final curve, ρ*_P5 does not exist and no floor
        # can be measured. That same curve fails the Phase-5 arm, which demotes Outcomes 1, 4 and
        # 6, and the missing floor leaves a centrally carried Phase 5 no clean-rejection zone (the
        # ".phase5_floor" key, 1 and 4; amendment 2026-12-08, seventeenth entry); refusing
        # lock-in as well made a weaker Phase 5 block where a slightly stronger one only demoted.
        if not _phase5_floor_undefined(result):
            failures.append(f"{EVENT_SET_CONTROL_ID}: no §6.7 Phase-5 floor recorded")
    else:
        n = _curve_replicates(floor)
        if _count(n) is None or n < PHASE5_FLOOR_REPLICATE_FLOOR:
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: the Phase-5 floor ran {n!r} replicates, below the "
                f"resolution rule's floor of {PHASE5_FLOOR_REPLICATE_FLOOR}"
            )
        points = floor.get("points") or []
        point = points[0] if len(points) == 1 and isinstance(points[0], dict) else None
        if point is None:
            failures.append(f"{EVENT_SET_CONTROL_ID}: the Phase-5 floor is not a one-point curve")
        else:
            rho, source = _number(point.get("rho")), _number(_field(final, "phase5_rho_star"))
            if rho is None or source is None or not _values_equal(rho, source):
                failures.append(
                    f"{EVENT_SET_CONTROL_ID}: the Phase-5 floor was measured at rho="
                    f"{point.get('rho')!r}, not the final curve's rho*_P5 "
                    f"({_field(final, 'phase5_rho_star')!r})"
                )
            relative = _median_relative_se_from(
                point.get("median_phase5_joint_mmd"), point.get("phase5_joint_mmd_iqr"), n
            )
            if not relative <= MEDIAN_RELATIVE_SE:
                failures.append(
                    f"{EVENT_SET_CONTROL_ID}: the Phase-5 floor's median has a relative standard "
                    f"error of {relative:.1%}, above the resolution rule's {MEDIAN_RELATIVE_SE:.0%}"
                )
    testc = result.get("testc_floor")
    if not isinstance(testc, dict):
        failures.append(f"{EVENT_SET_CONTROL_ID}: no §7.2 Test-C floor recorded")
    else:
        rho, source = _number(testc.get("rho")), _number(_field(final, "rho_star"))
        if rho is None or source is None or not _values_equal(rho, source):
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: the Test-C floor was measured at rho={testc.get('rho')!r}, "
                f"not the final curve's rho* ({_field(final, 'rho_star')!r})"
            )
        aucs = testc.get("aucs")
        raw = [_number(a) for a in aucs] if isinstance(aucs, list) else []
        floats = [v for v in raw if v is not None]
        relative = math.inf
        if len(floats) >= 2 and len(floats) == len(raw):
            # numpy's default percentile, which the producer's other quartiles use.
            q1, _, q3 = statistics.quantiles(floats, n=4, method="inclusive")
            relative = median_relative_se(statistics.median(floats), q1, q3, len(floats))
        if not relative <= MEDIAN_RELATIVE_SE:
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: the Test-C floor's median AUC has a relative standard "
                f"error of {relative:.1%}, above the resolution rule's {MEDIAN_RELATIVE_SE:.0%}"
            )
    return failures


def _median_relative_se_from(median: Any, iqr: Any, n: Any) -> float:
    """``median_relative_se`` from JSON fields; ``inf`` if any is unreadable."""
    m, count = _number(median), _count(n)
    if m is None or count is None or not isinstance(iqr, list) or len(iqr) != 2:
        return math.inf
    q1, q3 = _number(iqr[0]), _number(iqr[1])
    if q1 is None or q3 is None:
        return math.inf
    return median_relative_se(m, q1, q3, count)


def _count(value: Any) -> int | None:
    """``value`` if it is an ``int`` (not a ``bool``), else ``None``."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _curve_replicates(curve: Mapping[str, Any]) -> Any:
    """Return a curve's replicate count: the smallest of its echo's and its points', or the bad one.

    A count that is absent or not an integer is returned as found, so the caller reports it.
    """
    raw = curve.get("config_echo")
    echo: Mapping[str, Any] = raw if isinstance(raw, dict) else {}
    counts = [echo.get("n_replicates", _MISSING)] + [
        pt.get("n_replicates", _MISSING) if isinstance(pt, dict) else _MISSING
        for pt in (curve.get("points") or [])
    ]
    bad = [c for c in counts if _count(c) is None]
    return bad[0] if bad else min(counts)


def _number(value: Any) -> float | None:
    """``value`` as a finite float if it is a real number (not a ``bool``), else ``None``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _threshold_relative_se(threshold: Mapping[str, Any]) -> float:
    """Return the §9.2 threshold median's relative SE from its quartiles; ``inf`` if unreadable."""
    return _median_relative_se_from(
        threshold.get("median_mmd"), threshold.get("mmd_iqr"), threshold.get("n_replicates")
    )


def _replicate_floor_failures(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Report counts under the resolution rule's floors (amendment 2026-09-25, eighth entry).

    A Monte Carlo rate a gate compares with a registered cut needs a binomial SE at the cut of at
    most a tenth of the cut's distance to the nearer of 0 and 1; a step needs two SEs inside the
    monotone allowance; a median needs a relative SE of at most 5%
    (:mod:`gcpsig.controls.calibration_utils`). No count but §6.8.1's and §6.8.2's was read, so a
    §9.1 selection at one replicate was accepted, and every producer defaulted the selection to the
    200 at which a recorded run had selected the wrong c (review finding I1, 2026-09-25). Bare
    entries; the caller prefixes ``REFUSAL``.
    """
    failures: list[str] = []

    def check(control_id: str, what: str, n: Any, floor: int) -> None:
        count = _count(n)
        if count is None or count < floor:
            failures.append(
                f"{control_id}: {what} ran {n!r} replicates, below the resolution rule's floor "
                f"of {floor}"
            )

    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    if event_set is not None:
        result = event_set["result"]
        selection = result.get("selection")
        if isinstance(selection, dict):
            check(
                EVENT_SET_CONTROL_ID,
                "the §9.1 selection",
                selection.get("n_replicates", _MISSING),
                SELECTION_REPLICATE_FLOOR,
            )
        for name in ("pass1_curve", "final_curve"):
            curve = result.get(name)
            if isinstance(curve, dict):
                check(
                    EVENT_SET_CONTROL_ID,
                    f"its {name}",
                    _curve_replicates(curve),
                    CURVE_REPLICATE_FLOOR,
                )
        threshold = result.get("threshold")
        if isinstance(threshold, dict):
            # The count floors beside the median rule (amendment 2026-09-28, fourth entry): the
            # rule reads its SE from the sample's own quartiles, which collapse at tiny n, and a
            # 2-replicate threshold passed it 16% of the time (review, chunk 4, I1).
            check(
                EVENT_SET_CONTROL_ID,
                "the §9.2 threshold",
                threshold.get("n_replicates", _MISSING),
                THRESHOLD_REPLICATE_FLOOR,
            )
            relative = _threshold_relative_se(threshold)
            if not relative <= MEDIAN_RELATIVE_SE:
                failures.append(
                    f"{EVENT_SET_CONTROL_ID}: the §9.2 threshold's median has a relative standard "
                    f"error of {relative:.1%} over {threshold.get('n_replicates', _MISSING)!r} "
                    f"replicates, above the resolution rule's {MEDIAN_RELATIVE_SE:.0%}"
                )
        testc = result.get("testc_floor")
        if isinstance(testc, dict):
            # The Test-C floor's median is read over its AUCs, so both the recorded count and the
            # AUCs it holds must meet the floor (same entry).
            n_testc = testc.get("n_replicates", _MISSING)
            check(
                EVENT_SET_CONTROL_ID, "the §7.2 Test-C floor", n_testc, TESTC_FLOOR_REPLICATE_FLOOR
            )
            aucs = testc.get("aucs")
            if not isinstance(aucs, list) or len(aucs) != n_testc:
                failures.append(
                    f"{EVENT_SET_CONTROL_ID}: the §7.2 Test-C floor records "
                    f"{len(aucs) if isinstance(aucs, list) else aucs!r} AUCs for "
                    f"{n_testc!r} replicates"
                )
    outcome8 = verdicts.get(OUTCOME8_SET_CONTROL_ID)
    if outcome8 is not None:
        result = outcome8["result"]
        echo = result.get("config_echo")
        check(
            OUTCOME8_SET_CONTROL_ID,
            "the control",
            echo.get("n_replicates", _MISSING) if isinstance(echo, dict) else _MISSING,
            OUTCOME8_REPLICATE_FLOOR,
        )
        for name in ("curve", "dual_c1"):
            curve = result.get(name)
            if isinstance(curve, dict):
                check(
                    OUTCOME8_SET_CONTROL_ID,
                    f"its {name}",
                    _curve_replicates(curve),
                    OUTCOME8_REPLICATE_FLOOR,
                )
    for control_id, (_, _, floor) in _GENERATOR_BATTERIES.items():
        envelope = verdicts.get(control_id)
        if envelope is None:
            continue
        echo = envelope["result"].get("config_echo")
        check(
            control_id,
            "the control",
            echo.get("n_replicates", _MISSING) if isinstance(echo, dict) else _MISSING,
            floor,
        )
        curve = envelope["result"].get("curve")
        if isinstance(curve, dict):
            check(control_id, "its curve", _curve_replicates(curve), floor)
    xor = verdicts.get(XOR_ABLATION_CONTROL_ID)
    if xor is not None:
        echo = xor["result"].get("config_echo")
        check(
            XOR_ABLATION_CONTROL_ID,
            "each substrate",
            echo.get("n_simulations", _MISSING) if isinstance(echo, dict) else _MISSING,
            DEFAULT_N_SIMULATIONS,
        )
    phase4_control = verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)
    if phase4_control is not None:
        echo = phase4_control["result"].get("config_echo")
        check(
            PHASE4_ENRICHMENT_CONTROL_ID,
            "its arms",
            echo.get("n_reps", _MISSING) if isinstance(echo, dict) else _MISSING,
            PHASE4_ENRICHMENT_REPLICATE_FLOOR,
        )
        # (b)'s power-vs-magnitude curves: the power-curve floor (amendment 2026-10-02, fourth
        # entry). A 3-replicate (b) had been admitted and its reported finding silenced (S4).
        check(
            PHASE4_ENRICHMENT_CONTROL_ID,
            "(b)'s curve points",
            echo.get("positive_n_reps", _MISSING) if isinstance(echo, dict) else _MISSING,
            POSITIVE_REPLICATES,
        )
    return failures


def _selected_c(verdicts: Mapping[str, dict[str, Any]]) -> float | None:
    """Return the event-set verdict's §9.1-selected c if it is on the registered grid, else None.

    The blocking gate and the c cross-checks read this one reader. The gate took any value but
    ``None`` as a selection, and the cross-checks treated ``True``, ``"0.5"`` or a c off the grid
    as no selection and switched themselves off (review finding I6, 2026-09-25).
    """
    envelope = verdicts.get(EVENT_SET_CONTROL_ID)
    if envelope is None:
        return None
    c = _number(_field(envelope["result"].get("selection"), "selected_c"))
    if c is None:
        return None
    return next((float(g) for g in DEFAULT_C_GRID if _values_equal(c, float(g))), None)


def _by_registered_c(mapping: Any) -> dict[float, Any] | None:
    """Re-key a JSON ``{c: value}`` map onto the registered c grid; ``None`` unless it is exactly it."""
    if not isinstance(mapping, dict):
        return None
    keyed: dict[float, Any] = {}
    for key, value in mapping.items():
        try:
            c = float(key)
        except (TypeError, ValueError):
            return None
        keyed[c] = value
    grid = [float(g) for g in DEFAULT_C_GRID]
    # Two spellings of one c ("0.5", "0.50") collapsed onto it, last one winning, so an alias could
    # make the re-derivation agree with a wrong stored selection (linear lens, 2026-09-26).
    if len(mapping) != len(grid) or set(keyed) != set(grid):
        return None
    return {c: keyed[c] for c in grid}


def _event_set_selection_failure(selection: Any) -> str | None:
    """§9.1's selection, re-derived from the record's own powers; ``None`` if the two agree.

    The gate read ``selected_c`` and ``selection_failed`` as stored, next to the per-c powers,
    Type-I rates and per-replicate decisions they were decided from, and read none of those: a
    selection of c = 0.5 over powers recorded for {1.0, 2.0} only, or of a c whose Type-I was 0.08
    in a selection echoing a 0.10 bound where 0.05 is registered, was accepted (reuse lens R3,
    2026-09-25). The rule is the producer's own
    (:func:`~gcpsig.controls.runners.power_sweep._select_c_with_tie_break`) at the registered grid
    and Type-I bound, as §6.8.3's gate is recomputed from its curve (S3). A selection that is not a
    mapping is reported by the blocking gate's own check.
    """
    if not isinstance(selection, dict):
        return None
    # Zero replicates divided by zero inside the rule and escaped as ZeroDivisionError, losing the
    # refusal already computed for them (linear lens L2, 2026-09-26).
    n = _count(selection.get("n_replicates"))
    if n is not None and n < 1:
        n = None
    powers = _by_registered_c(selection.get("power_by_c"))
    type_i = _by_registered_c(selection.get("type_i_by_c"))
    flags = _by_registered_c(selection.get("power_rejections_by_c"))
    if n is None or powers is None or type_i is None or flags is None:
        return (
            f"{EVENT_SET_CONTROL_ID}: the §9.1 selection does not record its powers, Type-I rates "
            "and per-replicate decisions at every registered c, so it cannot be re-derived"
        )
    power_values = {c: _number(v) for c, v in powers.items()}
    type_i_values = {c: _number(v) for c, v in type_i.items()}
    decisions = {
        c: tuple(v) if isinstance(v, list) and all(isinstance(x, bool) for x in v) else None
        for c, v in flags.items()
    }
    if (
        any(v is None for v in power_values.values())
        or any(v is None for v in type_i_values.values())
        or any(v is None for v in decisions.values())
    ):
        return (
            f"{EVENT_SET_CONTROL_ID}: the §9.1 selection records a power, Type-I rate or decision "
            "list that is not a number or a list of booleans"
        )
    grid = tuple(float(g) for g in DEFAULT_C_GRID)
    try:
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=grid,
            type_i_by_c={c: v for c, v in type_i_values.items() if v is not None},
            power_at_selection_delta={c: v for c, v in power_values.items() if v is not None},
            n_simulations_per_cell=n,
            alpha_type_i=float(DEFAULT_ALPHA_TYPE_I),
            rejections_by_c={c: v for c, v in decisions.items() if v is not None},
        )
    except ValueError as err:
        return f"{EVENT_SET_CONTROL_ID}: the §9.1 selection's record is inconsistent ({err})"
    recorded = _number(selection.get("selected_c"))
    recorded_ties = selection.get("tie_set")
    agrees = (
        selection.get("selection_failed") is (selected is None)
        and (recorded is None if selected is None else _values_equal(recorded, selected))
        and isinstance(recorded_ties, list)
        and _values_equal(recorded_ties, list(tie_set))
    )
    if agrees:
        return None
    rederived = f"c = {selected}, tie set {list(tie_set)}" if selected is not None else reason
    return (
        f"{EVENT_SET_CONTROL_ID}: the §9.1 selection is not what its own record selects: it "
        f"records selected_c={selection.get('selected_c')!r}, tie set {recorded_ties!r}, "
        f"selection_failed={selection.get('selection_failed', _MISSING)!r}; re-derived at the "
        f"registered grid and Type-I bound {DEFAULT_ALPHA_TYPE_I}: {rederived}, selection_failed="
        f"{selected is None}"
    )


def _date_span(dates: Any) -> tuple[date, date] | None:
    """Parse ``{"start": iso, "end": iso}``; ``None`` if absent or unreadable."""
    if not isinstance(dates, dict):
        return None
    try:
        return date.fromisoformat(str(dates["start"])), date.fromisoformat(str(dates["end"]))
    except (KeyError, ValueError):
        return None


def _audit_import_tie(
    verdicts: Mapping[str, dict[str, Any]], registration: str | None
) -> tuple[bool | None, list[str]]:
    """Tie each verdict to the registration commit R by its import manifest.

    The Lock-in clause (amendment 2026-11-13, third entry): every ``gcpsig`` module a verdict's
    writing process imported, and its driver, must be R's blob, from a clean tree. Returns
    ``(None, [])`` before R is recorded. The rule for one verdict is
    :func:`~gcpsig.controls.runners._verdict.import_tie_failures` (written out here until
    2026-12-07, when K's writer read §9.5's verdict by it too; §9.5 is retired, amendment
    2026-12-08, seventh entry). §9.4's battery verdict must also record its harness scripts
    (:func:`_battery_harness_tie_failures`).
    """
    if registration is None:
        return None, []
    blobs = blobs_at(registration)
    if blobs is None:
        return False, [f"import tie: the registration commit {registration!r} cannot be read"]
    failures = [
        failure
        for control_id, envelope in verdicts.items()
        for failure in import_tie_failures(control_id, envelope, blobs)
    ]
    battery = verdicts.get(BATTERY_LOCKIN_CONTROL_ID)
    if battery is not None:
        failures.extend(_battery_harness_tie_failures(battery))
    return (not failures), failures


def _battery_harness_tie_failures(battery: Mapping[str, Any]) -> list[str]:
    """Return why §9.4's battery verdict does not tie its harness scripts to R; ``[]`` if it does.

    The battery's replicates are drawn by its harnesses, in processes of their own, at the one
    commit the verdict states (``battery_lockin.records_commit``); the composing process's import
    manifest records each harness script's blob, and :func:`import_tie_failures` holds every file it
    records to R. A manifest that leaves a harness out ties the verdict on the lock-in driver alone,
    as every battery verdict did until 2026-12-09 (review round 10, I2). A verdict with no manifest
    is refused by the tie itself.
    """
    manifest = battery.get("import_manifest")
    files = manifest.get("files") if isinstance(manifest, Mapping) else None
    if not isinstance(files, Mapping) or not files:
        return []
    missing = [path for path in battery_lockin.HARNESS_SCRIPTS if path not in files]
    if not missing:
        return []
    return [
        f"import tie: verdict {BATTERY_LOCKIN_CONTROL_ID!r} does not record the harness scripts "
        f"that drew its replicates, {missing}, so they cannot be tied to R"
    ]


def carry_over_reading(
    read: Sequence[tuple[Path, Mapping[str, Any]]],
    registration: str | None,
    *,
    prereg_text: str | None = None,
    repo: Path | None = None,
) -> tuple[CarryOver | None, list[str]]:
    """Read which verdicts carried over to a later registration commit, and which were re-run.

    The Lock-in clause, "How R′ is made, recorded and checked" (amendment 2026-12-10, seventh entry,
    clarifying amendment 2026-12-08, sixth entry): "The lock-in gate reads the carry-over. A verdict
    file that K's lock record names by its SHA-256 carries over when the import tie, read against
    R′, passes for it and the fix changes no file of R's under ``configs/``; a verdict written at R′
    or after it is a re-run; any other verdict is refused." And when R's code cannot complete a
    lock-in control, so R′ is made before K (amendment 2026-12-18, first entry): "Before K, no lock
    record names a verdict. A verdict written at R or after it, and before the registration commit
    in force, therefore carries over when two conditions hold: its import tie, read against the
    registration commit in force, passes, and no fix since R changes a file of R's under
    ``configs/``. Every other lock-in verdict is re-run at R′'s code."

    ``read`` is the verdict directory as the gate read it, ``registration`` the registration commit
    the gate ties the verdicts to. The header's chain is read from ``prereg_text`` (the working
    tree's pre-registration, as the gate reads R, by default), and git from ``repo`` (the imported
    code's repository by default). With two or more registration commits recorded, R′ is the last
    and R the one before it ("A second such failure needs its own new registration commit, under
    the same rule, with R′ in R's place"):

    - the gate's ``registration`` must be R′, the registration commit in force;
    - R′ must be R with its declared fix alone (:func:`gcpsig.audit.post_lock_freeze.fix_failures`);
    - K is R's calibration commit (:func:`gcpsig.audit.post_lock_freeze.calibration_in_force` over
      the chain up to R), and its lock record is read as K commits it. R′ was made before K when
      none is found, or the one found descends from R′ (the first commit of HEAD's history to add
      ``configs/registered.yaml`` is then the calibration commit made from R′); where git cannot
      say, the one found is read as K;
    - a verdict whose ``git_commit`` is R′ or descends from it is a re-run;
    - after K, a verdict whose file's SHA-256 K's record names may carry over; before K, a verdict
      whose ``git_commit`` git reads as a full hash that is the first registration commit or
      descends from it, and of which R′ descends, may. Before K it is counted from the first, not
      from the one before R′: no lock record names a carried verdict again, so a second fix made
      before K would otherwise re-run every verdict written before the first fix;
    - one that may carries over, unless a file R holds under ``configs/`` is changed (after K, by
      the fix; before K, by any fix since the first registration commit: then none does) or its
      import tie read against R′ fails (refused by the tie, :func:`_audit_import_tie`, and here as
      not re-run);
    - any other verdict is refused.

    For each verdict that did not carry over, the files the fix changed under it are the paths the
    fix changes outside ``docs/`` (:func:`gcpsig.audit.post_lock_freeze.fix_changed_paths`) among
    the files its import manifest records (its imported modules and its driver), and every file of
    R's under ``configs/`` the fix changes.

    Returns
    -------
    tuple
        ``(None, [])`` with R alone, or none, recorded. Otherwise the reading
        (:class:`~gcpsig.controls.runners.lock_record.CarryOver`, ``None`` if R or R′ cannot be
        read) and every refusal, each prefixed ``"carry-over: "``.
    """
    text = _PREREG_PATH.read_text(encoding="utf-8") if prereg_text is None else prereg_text
    chain = registration_chain(text)
    if len(chain) < 2:
        return None, []
    root = code_repository() if repo is None else repo
    if root is None:
        return None, ["carry-over: no repository holds the registration commits the header records"]
    in_force, previous = resolve_commit(root, chain[-1]), resolve_commit(root, chain[-2])
    first = resolve_commit(root, chain[0])
    if in_force is None or previous is None or first is None:
        return None, [f"carry-over: git cannot read the registration commits {', '.join(chain)}"]
    failures: list[str] = []
    given = None if registration is None else resolve_commit(root, registration)
    if given != in_force:
        failures.append(
            f"the gate ties the verdicts to {registration!r}, not to the registration commit in "
            f"force {in_force[:12]}"
        )
    failures.extend(fix_failures(root, text))
    k = calibration_in_force(root, chain[:-1])
    before_k = k is None or descends_from(root, in_force, k)
    named: frozenset[str] = frozenset()
    if k is not None and not before_k:
        named, record_failures = _named_by(root, k)
        failures.extend(record_failures)
    fix = fix_changed_paths(root, previous, in_force)
    held = files_at(root, previous, "configs")
    if fix is None or held is None:
        failures.append(f"git cannot compare {previous[:12]} with {in_force[:12]}")
        fix, held = [], []
    configs_moved = sorted(set(fix) & set(held))
    if before_k and first != previous:
        since_r = fix_changed_paths(root, first, in_force)
        held_at_r = files_at(root, first, "configs")
        if since_r is None or held_at_r is None:
            failures.append(f"git cannot compare {first[:12]} with {in_force[:12]}")
            since_r, held_at_r = [], []
        carry_blocked = sorted(set(since_r) & set(held_at_r))
    else:
        carry_blocked = configs_moved
    since = first if before_k else previous
    blobs = blobs_at(in_force, root)
    carried: dict[str, bool] = {}
    changed: dict[str, tuple[str, ...]] = {}
    for path, envelope in read:
        control_id = envelope.get("control_id")
        commit = envelope.get("git_commit")
        full = (
            commit if isinstance(commit, str) and resolve_commit(root, commit) == commit else None
        )
        rerun = full is not None and descends_from(root, in_force, full)
        if before_k:
            may_carry = (
                full is not None
                and descends_from(root, first, full)
                and descends_from(root, full, in_force)
            )
        else:
            may_carry = hashlib.sha256(path.read_bytes()).hexdigest() in named
        tied = blobs is not None and not import_tie_failures(str(control_id), envelope, blobs)
        if not rerun and may_carry:
            if carry_blocked:
                failures.append(
                    f"verdict {control_id!r} does not carry over: {carry_blocked}, files of "
                    f"{since[:12]}'s under configs/, are changed by {in_force[:12]}, and it was not "
                    "re-run"
                )
            elif not tied:
                failures.append(
                    f"verdict {control_id!r} does not carry over: its import tie read against "
                    f"{in_force[:12]} fails, and it was not re-run"
                )
            else:
                carried[path.name] = True
                continue
        elif not rerun and before_k:
            failures.append(
                f"verdict {control_id!r} was written neither between {first[:12]} and "
                f"{in_force[:12]}, with no calibration commit before it, nor at or after the "
                f"registration commit in force {in_force[:12]}"
            )
        elif not rerun:
            failures.append(
                f"verdict {control_id!r} is neither named by K's lock record nor written at or after "
                f"the registration commit in force {in_force[:12]}"
            )
        carried[path.name] = False
        changed[path.name] = _changed_under(envelope, fix, configs_moved)
    reading = CarryOver(previous_registration=previous, carried=carried, changed=changed)
    return reading, [f"carry-over: {failure}" for failure in failures]


def _named_by(repo: Path, k: str) -> tuple[frozenset[str], list[str]]:
    """Return the SHA-256s the calibration commit ``k``'s lock record names, and any refusal."""
    text = file_at(repo, k, CALIBRATION_RECORD_REL)
    if text is None:
        return frozenset(), [f"K {k[:12]} holds no {CALIBRATION_RECORD_REL}"]
    try:
        record = lock_record_from_text(text, source=f"{CALIBRATION_RECORD_REL} at {k[:12]}")
    except ValueError as unread:
        return frozenset(), [f"K's lock record cannot be read: {unread}"]
    return frozenset(entry.sha256 for entry in record.verdicts), []


def _changed_under(
    envelope: Mapping[str, Any], fix: Sequence[str], configs_moved: Sequence[str]
) -> tuple[str, ...]:
    """Return the files the fix changed among a verdict's imports and driver, and in configs/."""
    manifest = envelope.get("import_manifest")
    files = manifest.get("files") if isinstance(manifest, Mapping) else None
    recorded = set(files) if isinstance(files, Mapping) else set()
    return tuple(sorted((set(fix) & recorded) | set(configs_moved)))


def carry_over_record_failures(
    record: CalibrationLockRecord, reading: CarryOver | None
) -> list[str]:
    """Return how a lock record's carry-over differs from the gate's reading; ``[]`` if it does not.

    K′'s lock record "states for each verdict whether it carried over, and for each re-run one the
    files the fix changes" (amendment 2026-12-10, seventh entry): it must state what the gate read
    (:func:`carry_over_reading`). With R alone recorded, nothing carried over, and the record names
    no earlier registration commit.
    """
    previous = None if reading is None else reading.previous_registration
    failures: list[str] = []
    if record.previous_registration_commit != previous:
        failures.append(
            f"it names {record.previous_registration_commit!r} as the registration commit before "
            f"its own, and the header records {previous!r}"
        )
    for entry in record.verdicts:
        carried = False if reading is None else reading.carried.get(entry.path, False)
        changed = () if reading is None else reading.changed.get(entry.path, ())
        if entry.carried_over != carried:
            failures.append(
                f"{entry.path}: carried_over is {entry.carried_over}, the gate read {carried}"
            )
        if entry.changed_files != tuple(changed):
            failures.append(
                f"{entry.path}: changed_files is {list(entry.changed_files)}, the gate read "
                f"{list(changed)}"
            )
    return failures


# ---------------------------------------------------------------------------
# Blocking and pass-through gates
# ---------------------------------------------------------------------------


def _level_share_lock_failure(threshold: Mapping[str, Any]) -> str | None:
    """§7.6's lock check, re-derived from §9.2(e): ``None`` when it passes.

    The level-share cuts are fixed (amendment 2026-10-06), and at lock at least
    :data:`~gcpsig.supervised.level_locus.LEVEL_SHARE_LOCK_MIN_RATE` of the threshold stage's
    generator-(ii) replicates at ρ*, read at c = 0.5, must lie in the level-share region. The count
    is read from the per-replicate level MMD² the stage records, by the rule's own function, so no
    stored share or flag is trusted; a record without them cannot pass. And it records one row
    for each of the stage's replicates (``n_replicates``), as the Test-C floor records an AUC for
    each of its own: the rate is of the stage's replicates, so rows dropped from the record would
    otherwise raise it, 100 in-region rows of 200 failing and the same 100 alone passing (review
    round 4, I3).
    """
    rows = threshold.get("level_mmds_per_replicate", _MISSING)
    n_replicates = threshold.get("n_replicates", _MISSING)
    if not isinstance(rows, list | tuple) or len(rows) != n_replicates:
        return (
            f"{EVENT_SET_CONTROL_ID}: §7.6's lock check reads "
            f"{len(rows) if isinstance(rows, list | tuple) else rows!r} rows of §9.2(e) for the "
            f"threshold stage's {n_replicates!r} replicates"
        )
    try:
        k, n = level_share_region_rate(rows if isinstance(rows, list | tuple) else [])
    except ValueError as exc:
        return (
            f"{EVENT_SET_CONTROL_ID}: §7.6's lock check cannot be read from §9.2(e) "
            f"(level_mmds_per_replicate: {exc})"
        )
    if k < LEVEL_SHARE_LOCK_MIN_RATE * n:
        return (
            f"{EVENT_SET_CONTROL_ID}: §7.6's lock check failed — {k} of {n} generator-(ii) "
            f"replicates at rho* lie in the level-share region at c = 0.5, below "
            f"{LEVEL_SHARE_LOCK_MIN_RATE:.0%}; the cuts are not re-set by this, an amendment "
            "diagnoses the mechanism first (amendment 2026-10-06)"
        )
    return None


def _check_blocking_gates(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Return content-gate failure reasons; empty iff all gates passed.

    Entries are bare (no severity prefix); the caller prepends
    ``"BLOCKING: "``.
    """
    failures: list[str] = []

    # The Phase-3 calibrations block lock-in (§6.8 preamble and §10, amendment 2026-09-25, fourth
    # entry): Test A is the primary test, and a miscalibrated or underpowered Test A supports
    # neither a confirmatory rejection nor a confirmatory null. §9.3, which blocked until K2, is
    # retired (fifth 2026-09-25 entry).
    for control_id in (PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID):
        envelope = verdicts.get(control_id)
        if envelope is None:
            failures.append(f"{control_id} verdict missing (a Phase-3 calibration)")
            continue
        passed = envelope["result"].get("passed", _MISSING)
        if passed is False:
            failures.append(
                f"{control_id} Test-A arm failed (passed=False): Test A's null p-values are not "
                "uniform, a Phase-3 calibration failure"
            )
        elif passed is not True:
            # A missing or non-boolean field fails closed, but it is not a measured failure: the
            # message said "not uniform" of a verdict that recorded nothing (review C2).
            failures.append(
                f"{control_id} Test-A arm not recorded (passed={passed!r}): a Phase-3 calibration "
                "without a verdict"
            )
        # The arms are re-derived from the stored replicates (each stream's K–S and rate conjunct
        # at its split level, amendment 2026-11-26, fourth entry); a verdict they do not give
        # blocks, whatever its flags read, since neither arm could then be trusted.
        failures.extend(
            f"{control_id}: {failure}"
            for failure in null_control_verdict_failures(envelope, control_id=control_id)
        )

    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    if event_set is None:
        failures.append(
            f"{EVENT_SET_CONTROL_ID} verdict missing: §9.1's selection, §9.2's threshold and "
            "§6.8.3's set-level power gate are all read from it"
        )
    else:
        result = event_set["result"]
        selection = result.get("selection")
        # ``selection_failed`` is judged by the re-derivation below, which names it; this operand
        # changed no decision in 168 records and printed "selected_c=0.5 is not a c of the
        # registered grid" for a selection whose only fault was that field (linear lens L3).
        if (
            not isinstance(selection, dict)
            and _field(result.get("pass1_curve"), "rho_star") is None
        ):
            # A failure record from a pass 1 that never reached the target (S5).
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: the §9.1 selection is undefined (pass 1 never reached "
                "the target power on the bracket, so it has no rho*)"
            )
        elif not isinstance(selection, dict) or _selected_c(verdicts) is None:
            reason = _field(selection, "selection_failure_reason")
            if reason is _MISSING or reason is None:
                reason = (
                    f"selected_c={_field(selection, 'selected_c')!r} is not a c of the registered "
                    "grid"
                )
            failures.append(f"{EVENT_SET_CONTROL_ID}: the §9.1 selection failed ({reason})")
        # The threshold's value is what §9.2 gates on; presence alone passed ``{}``, ``False`` and a
        # negative median, which every effect size clears (review finding I7, 2026-09-25).
        threshold = result.get("threshold")
        median = _number(_field(threshold, "median_mmd"))
        if median is None or median <= 0:
            failures.append(
                f"{EVENT_SET_CONTROL_ID}: no usable §9.2 effect-size threshold (median_mmd="
                f"{_field(threshold, 'median_mmd')!r})"
            )
        # §6.8.3's gate is decided from the final curve alone. The orchestrator's stored
        # ``gate_power_at_rho_w_passed`` is a report: the gate read it too and ANDed the two, so a
        # verdict assembled from the driver's checkpoints, which carry no such field, was blocked
        # as a Phase-3 failure nobody measured, and an amendment made in one copy of the rule was
        # held back by the other (reuse lens R1, 2026-09-25).
        test_a = _event_set_test_a_failure(result)
        if test_a is not None:
            failures.append(test_a)
        if isinstance(threshold, dict):
            lock = _level_share_lock_failure(threshold)
            if lock is not None:
                failures.append(lock)
        rederived = _event_set_selection_failure(selection)
        if rederived is not None:
            failures.append(rederived)

    failures.extend(_directional_cells_failures(verdicts))
    failures.extend(_period_floors_failures(verdicts))
    return failures


def _period_floors_failures(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """§9.2's period floors: a missing verdict, a failing one or one that did not pass blocks.

    K registers the four floors from it (``registered_writer._period_floor``), and the Phase-3 and
    Phase-5 runs read them; a floor that did not pass its check after its one refinement is §10's
    "any other calibration failure", which refuses lock-in until an amendment resolves it
    (amendment 2026-11-30, first entry). Its c and N are read against the event-set verdict's
    selected c and N_cal (:func:`~gcpsig.controls.runners.period_floors.
    period_floors_verdict_failures`, which re-derives the rest from its runs); its echo is the
    config audit's.
    """
    envelope = verdicts.get(PERIOD_FLOORS_CONTROL_ID)
    if envelope is None:
        return [
            f"{PERIOD_FLOORS_CONTROL_ID} verdict missing: K registers §9.2's period floors from it "
            "(s1-period-rule-floors)"
        ]
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    result = event_set.get("result") if isinstance(event_set, Mapping) else None
    c_phi = n_eggs = None
    if isinstance(result, Mapping):
        selection, echo = result.get("selection"), result.get("config_echo")
        c_phi = selection.get("selected_c") if isinstance(selection, Mapping) else None
        n_eggs = echo.get("n_eggs") if isinstance(echo, Mapping) else None
    failures = [
        f"{PERIOD_FLOORS_CONTROL_ID}: {failure}"
        for failure in period_floors_verdict_failures(envelope, c_phi=c_phi, n_eggs=n_eggs)
    ]
    if not failures and envelope["result"].get("passed") is not True:
        failures.append(
            f"{PERIOD_FLOORS_CONTROL_ID}: a floor did not pass its check after its one refinement "
            "(§10: any other calibration failure; lock-in is refused until an amendment resolves it)"
        )
    return failures


def _directional_cells_failures(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """§10's Test B trigger needs §7.6's directional cells: a missing or failing verdict blocks.

    The trigger reads the event-set curve and each directional cell (amendment 2026-11-14, third
    entry), and K registers Test B's family-wise control from both, so without a verdict that reads
    K cannot be composed: the writer refuses ``test_b_family_wise`` on the same verdict
    (``registered_writer._directional_cell_readings``). §10 names no demotion for it, so it blocks
    rather than demotes. The echo is audited against the registered construction by the config
    audit (:data:`PREREGISTERED_DEFAULTS`); this reads the rest
    (:func:`~gcpsig.controls.runners.directional_cells_trigger.directional_cells_verdict_failures`).
    """
    envelope = verdicts.get(DIRECTIONAL_CELLS_CONTROL_ID)
    if envelope is None:
        return [
            f"{DIRECTIONAL_CELLS_CONTROL_ID} verdict missing: §10's Test B trigger reads §7.6's "
            "directional cells beside the event-set curve, and K registers Test B's family-wise "
            "control from both (s1-test-b-fwer-fallback)"
        ]
    return [
        f"{DIRECTIONAL_CELLS_CONTROL_ID}: {failure}"
        for failure in directional_cells_verdict_failures(envelope)
    ]


def _evaluate_outcome_reachability(
    verdicts: Mapping[str, dict[str, Any]],
) -> tuple[dict[int, bool], dict[int, list[str]], dict[int, tuple[str, ...]]]:
    """Compute the §7.4 outcome reachability map.

    Outcomes in :data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES` (none since 2026-12-06) are marked
    unreachable with their reason, and every outcome, those included, is read against every
    pass-through gate in :data:`_OUTCOMES_DEPENDING_ON` (§10's map): a failing row that names one
    adds its reason and its key to :attr:`LockInVerdict.demoted_by`.
    """
    failing_gates = _collect_pass_through_failures(verdicts)

    reachable: dict[int, bool] = {}
    unreachable: dict[int, list[str]] = {}
    demoted_by: dict[int, tuple[str, ...]] = {}

    for outcome in range(1, 14):
        keys = tuple(
            gate_key
            for gate_key in failing_gates
            if outcome in _OUTCOMES_DEPENDING_ON.get(gate_key, frozenset())
        )
        if keys:
            demoted_by[outcome] = keys
        if outcome in _NOT_YET_IMPLEMENTABLE_OUTCOMES:
            # Read the gates for these too (2026-11-28): §6.8.6's validation row names 7, and the
            # loop skipped 7 before reading it, so a failed validation never named 7 as demoted.
            unreachable[outcome] = list(_NOT_YET_IMPLEMENTABLE_OUTCOMES[outcome]) + [
                failing_gates[key] for key in keys
            ]
        elif keys:
            unreachable[outcome] = [failing_gates[key] for key in keys]
        else:
            reachable[outcome] = True

    return reachable, unreachable, demoted_by


def _phase_demotions(
    verdicts: Mapping[str, dict[str, Any]],
) -> tuple[dict[str, tuple[str, ...]], dict[str, list[str]]]:
    """Return the phases §10 demotes at lock-in: each one's gate keys and their reasons.

    A phase is demoted where a row of :data:`PHASES_DEMOTED_BY` fails, read from the same failing
    gates the outcomes are (:func:`_collect_pass_through_failures`), so a phase's keys are always
    among those its row's outcomes are demoted by. The result is :attr:`LockInVerdict.
    demoted_phases` and :attr:`LockInVerdict.demoted_phase_reasons`, Phase 4 first, each phase's
    keys in the gate's order.
    """
    failing = _collect_pass_through_failures(verdicts)
    demoted: dict[str, tuple[str, ...]] = {}
    reasons: dict[str, list[str]] = {}
    for phase in (PHASE_4, PHASE_5):
        keys = tuple(key for key in failing if PHASES_DEMOTED_BY.get(key) == phase)
        if keys:
            demoted[phase] = keys
            reasons[phase] = [failing[key] for key in keys]
    return demoted, reasons


def _mask_family_validation_failure(envelope: Mapping[str, Any] | None) -> str | None:
    """Return why §6.9.9's validation does not clear §10, or ``None`` if it does.

    §10 demotes a primary battery test that fails its §9.4 power target, and §9.4 makes §6.9.9's
    own validation that target (amendment 2026-12-03, first and second entries). A missing verdict
    never scores better than a failed one (amendment 2026-09-25, sixth entry), and a verdict whose
    records do not compose to it measured nothing the gate can read
    (:func:`~gcpsig.controls.runners.mask_family_validation.validation_verdict_failures`): each
    demotes as a failure does, as §6.8.6's validation rows do. Its echo is the config audit's.
    """
    if envelope is None:
        return f"{MASK_FAMILY_VALIDATION_CONTROL_ID} verdict missing: §6.9.9's power is unmeasured"
    failures = validation_verdict_failures(envelope)
    if failures:
        return f"{MASK_FAMILY_VALIDATION_CONTROL_ID} does not read: " + "; ".join(failures[:5])
    result = envelope["result"]
    if result.get("passed") is not True:
        return f"{MASK_FAMILY_VALIDATION_CONTROL_ID} failed: " + "; ".join(
            str(reason) for reason in result.get("reasons") or ()
        )
    return None


def battery_test_key(section: str) -> str:
    """Return the gate key under which §9.4's battery verdict demotes ``section``: one a test.

    Each of §6.9.1-§6.9.4 is calibrated on its own (§9.4: its power target, and §6.9.3's κ after its
    one recode), so each demotion is its own failing calibration, and is drafted as one
    (:mod:`gcpsig.supervised.demotion_drafts`), though one verdict file records all four.
    """
    return f"{BATTERY_LOCKIN_CONTROL_ID}.{section}"


def _battery_verdict_failures(
    verdicts: Mapping[str, dict[str, Any]],
    read: Iterable[tuple[Path, Mapping[str, Any]]],
    verdict_dir: Path,
) -> list[str]:
    """Return why §9.4's battery verdict is not the one its deposit gives; ``[]`` if it is.

    The verdict records each step's summary, not what decides it; its driver deposits
    :func:`~gcpsig.controls.runners.battery_lockin.decide`'s inputs beside it, in the verdict
    directory's ``battery_deposit/``, each file named by its sha256 (option A, the owner's decision
    of 2026-12-06). The gate re-runs the one construction of the verdict on that deposit and
    compares it with the verdict field by field
    (:func:`~gcpsig.controls.runners.battery_lockin.verdict_failures`): an outcome, a count or a
    rate the deposit does not give, a deposit file that is not the bytes its name says, a rule
    constant that is not this code's, a §6.9.9 validation that is not the directory's (by the
    sha256 of its file, which the battery's lock recorded), or a central plan drawn at another seed
    than the registered one is refused. The echoed seeds are the config audit's
    (:data:`PREREGISTERED_DEFAULTS`, review round 4, K1). And a battery sized at values other than
    those K registers is refused (:func:`_battery_reference_failures`, review round 4, I1). The
    decision itself is ``decide``'s; nothing here re-implements it. Without a battery verdict there
    is nothing to read: its absence demotes (:func:`_battery_outcome_demotions`), and K's writer
    refuses it.
    """
    battery = verdicts.get(BATTERY_LOCKIN_CONTROL_ID)
    if battery is None:
        return []
    validation = next(
        (path for path, env in read if env["control_id"] == MASK_FAMILY_VALIDATION_CONTROL_ID),
        None,
    )
    sha256 = None if validation is None else hashlib.sha256(validation.read_bytes()).hexdigest()
    failures = battery_lockin.verdict_failures(battery, verdict_dir, mask_family_sha256=sha256)
    failures.extend(_battery_reference_failures(battery, verdicts))
    return [f"{BATTERY_LOCKIN_CONTROL_ID}: {failure}" for failure in failures]


def _battery_reference_failures(
    battery: Mapping[str, Any], verdicts: Mapping[str, dict[str, Any]]
) -> list[str]:
    """Return why §9.4's battery was not sized at the values K registers; ``[]`` if it was.

    §9.4 sizes the battery's injections to §9.2's reference, whose "numeric value is locked at
    §9-time": the central cells to the §9.2 threshold at the selected c and N_cal, and the period
    half to the keep floor. Its lock plan reads them from the event-set and period-floors verdicts
    given to it as files, and its verdict echoes them
    (:func:`~gcpsig.controls.runners.battery_lockin.verdict_echo`). Each echoed value is held to
    the one K takes from this directory, exactly, as §6.8.6's validation is held to the threshold
    and c (:func:`_genuineness_validation_failure`): ``effect_threshold``, ``c_phi`` and
    ``geometry.n_cal`` from the event-set verdict, and ``floors.period_keep`` and, since amendment
    2026-12-09, first entry sized the sign-flipping half too, ``floors.period_flip`` from the period
    floors'. Until 2026-12-08 the gate read none of them and K's writer only (c, N): a battery
    planned before either verdict was re-made locked four values sized at the old reference (review
    round 4, I1). A reference its verdict does not record is that verdict's own failure, and its
    comparison is skipped.
    """
    result = battery.get("result")
    echo = result.get("config_echo") if isinstance(result, Mapping) else None
    echo = echo if isinstance(echo, Mapping) else {}
    registered: dict[str, Any] = {}
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    event_result = event_set.get("result") if isinstance(event_set, Mapping) else None
    if isinstance(event_result, Mapping):
        selection = event_result.get("selection")
        threshold = event_result.get("threshold")
        event_echo = event_result.get("config_echo")
        if isinstance(selection, Mapping):
            registered["c_phi"] = selection.get("selected_c")
        if isinstance(threshold, Mapping):
            registered["threshold"] = threshold.get("median_mmd")
        if isinstance(event_echo, Mapping):
            registered["n_cal"] = event_echo.get("n_eggs")
    floors_envelope = verdicts.get(PERIOD_FLOORS_CONTROL_ID)
    floors_result = floors_envelope.get("result") if isinstance(floors_envelope, Mapping) else None
    floors = floors_result.get("floors") if isinstance(floors_result, Mapping) else None
    if isinstance(floors, Mapping):
        registered["keep_floor"] = floors.get("period_keep")
        # Each period half is sized to its own floor (amendment 2026-12-09, first entry).
        registered["flip_floor"] = floors.get("period_flip")
    return [
        f"it was sized at {name} {echo.get(name)!r}, not the {value!r} K registers (§9.4)"
        for name, value in registered.items()
        if value is not None and echo.get(name) != value
    ]


def _battery_outcome_demotions(
    battery: Mapping[str, Any] | None, unread: Sequence[str] = ()
) -> dict[str, str]:
    """Return each of §6.9.1-§6.9.4 that §9.4's battery verdict demotes, with why.

    :func:`~gcpsig.controls.runners.battery_lockin.decide` records each test's outcome:
    ``"survives"``, or ``"demoted: …"`` for a power shortfall at α or under the fallback, an
    underpowered composition, or §6.9.3's final κ below 0.6 (§10). A missing verdict leaves every
    test's power unmeasured, as does one that does not re-derive from its deposit or was sized at
    values other than K's (``unread``, its failures, which refuse lock-in), and an outcome that is not recorded leaves that test's; each
    demotes as a shortfall does (amendment 2026-09-25, sixth entry: missing is no better than
    failed). K cannot be written without the verdict (``registered_writer``), so the first case is
    the gate's alone.
    """
    if battery is None:
        return dict.fromkeys(
            SECTIONS.values(),
            f"{BATTERY_LOCKIN_CONTROL_ID} verdict missing: the battery's power is unmeasured",
        )
    if unread:
        return dict.fromkeys(
            SECTIONS.values(),
            f"{BATTERY_LOCKIN_CONTROL_ID} does not read: {unread[0]}",
        )
    result = battery.get("result")
    outcomes = result.get("outcomes") if isinstance(result, Mapping) else None
    if not isinstance(outcomes, Mapping):
        outcomes = {}
    demoted: dict[str, str] = {}
    for section in SECTIONS.values():
        outcome = outcomes.get(section)
        if outcome == "survives":
            continue
        if isinstance(outcome, str) and outcome.startswith("demoted"):
            demoted[section] = f"{BATTERY_LOCKIN_CONTROL_ID}: {section} {outcome}"
        else:
            demoted[section] = (
                f"{BATTERY_LOCKIN_CONTROL_ID} records no outcome for {section} ({outcome!r})"
            )
    return demoted


def _battery_test_demotions(
    verdicts: Mapping[str, dict[str, Any]], battery_failures: Sequence[str] = ()
) -> tuple[dict[str, tuple[str, ...]], dict[str, list[str]]]:
    """Return the primary battery tests §10 demotes at lock-in: each one's gate keys and reasons.

    §6.9.1-§6.9.4 are demoted by §9.4's battery verdict (:func:`_battery_outcome_demotions`, each
    under :func:`battery_test_key`; all four where it does not re-derive, ``battery_failures``,
    :func:`_battery_verdict_failures`), and §6.9.9 by its own validation
    (:func:`_mask_family_validation_failure`), which the gate reads itself where the battery's
    driver read only its stored ``passed``. The result is :attr:`LockInVerdict.demoted_tests` and
    :attr:`LockInVerdict.demoted_test_reasons`, in section order.
    """
    demoted: dict[str, tuple[str, ...]] = {}
    reasons: dict[str, list[str]] = {}
    battery = verdicts.get(BATTERY_LOCKIN_CONTROL_ID)
    for section, reason in _battery_outcome_demotions(battery, battery_failures).items():
        demoted[section] = (battery_test_key(section),)
        reasons[section] = [reason]
    mask = _mask_family_validation_failure(verdicts.get(MASK_FAMILY_VALIDATION_CONTROL_ID))
    if mask is not None:
        demoted[MASK_SECTION] = (MASK_FAMILY_VALIDATION_CONTROL_ID,)
        reasons[MASK_SECTION] = [mask]
    return demoted, reasons


def _battery_survivors_failures(
    verdicts: Mapping[str, dict[str, Any]], demoted_tests: Mapping[str, tuple[str, ...]]
) -> list[str]:
    """Return why §9.4's battery verdict's surviving tests disagree with the gate's demotions.

    K locks ``battery.surviving_tests`` from the battery's lock-in verdict
    (``registered_writer._battery``), and writes the gate's demotions beside it
    (:mod:`gcpsig.supervised.lock_in_demotions`): each primary test must be in the one exactly when
    it is not in the other, or K would hold two readings of one test. For §6.9.1-§6.9.4 the two are
    the battery verdict's own surviving tests and outcomes; for §6.9.9 its driver read the
    validation's ``passed`` into its lock (``scripts/study1_battery_lockin.py``) while the gate
    reads the validation itself. Without the battery's verdict there is nothing to compare, and K's
    writer refuses that itself. Read only on a verdict that re-derives from its deposit
    (:func:`_battery_verdict_failures`), whose lock read the directory's validation: there a §6.9.9
    disagreement is a lock whose ``passed`` is not what the validation's records compose to.
    """
    battery = verdicts.get(BATTERY_LOCKIN_CONTROL_ID)
    if battery is None:
        return []
    result = battery.get("result")
    surviving = result.get("surviving_tests") if isinstance(result, Mapping) else None
    if not isinstance(surviving, list):
        return [f"{BATTERY_LOCKIN_CONTROL_ID}: its surviving tests are not a list: {surviving!r}"]
    failures: list[str] = []
    for section in BATTERY_PRIMARY_TESTS:
        if section in surviving and section in demoted_tests:
            failures.append(
                f"{BATTERY_LOCKIN_CONTROL_ID} keeps {section} among its surviving tests, which "
                f"registered.yaml would lock, while the gate demotes it by "
                f"{', '.join(demoted_tests[section])}"
            )
        elif section not in surviving and section not in demoted_tests:
            failures.append(
                f"{BATTERY_LOCKIN_CONTROL_ID} leaves {section} out of its surviving tests, while "
                "the gate demotes it by nothing"
            )
    return failures


def _warning_entries_for_demoted_tests(reasons: Mapping[str, list[str]]) -> list[str]:
    """One ``WARNING:`` line per primary battery test §10 demotes, with what it then means.

    Until 2026-12-06 every run warned that §6.9.9 was unbuilt, so that a reachable Outcome 8 routed
    to §7.5 (§7.7: "Until §6.9.9 is built"). It is built and its validation read, so that caveat
    now follows §6.9.9's demotion, here, and a run whose validation passes carries none.
    """
    entries: list[str] = []
    for section in [t for t in BATTERY_PRIMARY_TESTS if t in reasons]:
        consequence = "reported descriptively and left out of §7.7's attribution rules (§10)"
        if section == MASK_SECTION:
            consequence += (
                "; a base Outcome 8 then has no engaged test, so §7.7's rule 4 reports it under "
                "§7.5 with the caveat that the battery could not have attributed it"
            )
        entries.append(
            f"{SEVERITY_WARNING}: {section} demoted to exploratory — "
            f"{'; '.join(reasons[section])}; {consequence}"
        )
    return entries


def _genuineness_validation_failure(
    envelope: Mapping[str, Any] | None, event_set: Mapping[str, Any] | None
) -> str | None:
    """Return why §6.8.6's gate-validation does not clear §10's row, or ``None`` if it does.

    The decision is re-derived from each arm's replicates under the registered two-stage count
    (:func:`~gcpsig.controls.runners.genuineness_validation.read_half`; amendment 2026-11-30, third
    entry); the stored counts, readings and ``passed`` are reports, and one disagreeing with the
    replicates fails. An arm holds the first stage's 200 replicates, or 1,900 when its first 200
    fell between the cuts: one between them and not run on has its second stage due and is not
    read, and one run on past a decided first stage is not the registered run. A value is recorded
    for each replicate, read on the stream and not its echo, or 500 of 200 passed (the
    ``controls/`` round, chunk 3, lens 3, I5). The floor and c are §9's, so a verdict read at
    another of either than the event-set verdict's fails: the control validates the gate at the
    floor it will run at. A missing event-set threshold is that gate's own failure.
    """
    if envelope is None:
        return f"{GENUINENESS_VALIDATION_CONTROL_ID} verdict missing"
    result = envelope["result"]
    verdicts, holds = result.get("uniform_verdicts"), result.get("carrier_holds")
    known = {v.value for v in GateVerdict}
    if not (
        isinstance(verdicts, list)
        and all(isinstance(v, str) and v in known for v in verdicts)
        and isinstance(holds, list)
        and all(type(h) is bool for h in holds)
    ):
        return f"{GENUINENESS_VALIDATION_CONTROL_ID} replicates not recorded"
    by_arm = {"uniform": [v == GateVerdict.SURVIVED.value for v in verdicts], "carrier": holds}
    readings: dict[str, HalfReading] = {}
    for arm, arm_holds in by_arm.items():
        try:
            readings[arm] = read_half(arm_holds, TWO_STAGE)
        except ValueError as off:
            return f"{GENUINENESS_VALIDATION_CONTROL_ID} is not the registered run: its {arm} arm {off}"
    due = [arm for arm, reading in readings.items() if reading is HalfReading.RUN_ON]
    if due:
        return (
            f"{GENUINENESS_VALIDATION_CONTROL_ID}: the {' and '.join(due)} arm's first stage lies "
            f"between its cuts ({TWO_STAGE.fail_at} < count < {TWO_STAGE.pass_at}), and its "
            f"second stage of {TWO_STAGE.second} is due and not run"
        )
    derived_counts = {
        "uniform_replicates": len(verdicts),
        "carrier_replicates": len(holds),
        "uniform_survived": verdicts.count(GateVerdict.SURVIVED.value),
        "uniform_triggered": verdicts.count(GateVerdict.TRIGGERED.value),
        "uniform_not_applicable": verdicts.count(GateVerdict.NOT_APPLICABLE.value),
        "carrier_held": sum(holds),
        "uniform_reading": readings["uniform"].value,
        "carrier_reading": readings["carrier"].value,
    }
    stored = {key: result.get(key) for key in derived_counts}
    streams = (result.get("uniform_es_full"), result.get("carrier_es_full"))
    lengths = [len(s) if isinstance(s, list) else None for s in streams]
    if any(
        type(stored[k]) is not type(v) or stored[k] != v for k, v in derived_counts.items()
    ) or lengths != [len(verdicts), len(holds)]:
        return (
            f"{GENUINENESS_VALIDATION_CONTROL_ID} is not what its replicates give: stored "
            f"{stored!r}, derived {derived_counts!r}, streams of {lengths!r}"
        )
    derived = all(reading is HalfReading.PASSED for reading in readings.values())
    if result.get("passed") is not derived:
        return (
            f"{GENUINENESS_VALIDATION_CONTROL_ID}: passed={result.get('passed')!r}, but its "
            f"replicates give {derived}"
        )
    if not derived:
        return (
            f"{GENUINENESS_VALIDATION_CONTROL_ID} failed: the uniform arm survived in "
            f"{derived_counts['uniform_survived']} of {len(verdicts)} "
            f"({readings['uniform'].value}) and the carrier held in {sum(holds)} of {len(holds)} "
            f"({readings['carrier'].value}), by the two-stage count"
        )
    threshold = event_set["result"].get("threshold") if event_set is not None else None
    if isinstance(threshold, dict):
        echo = result.get("config_echo")
        echo = echo if isinstance(echo, Mapping) else {}
        read = (echo.get("es_floor"), echo.get("c_phi"))
        if read != (threshold.get("median_mmd"), threshold.get("c_phi")):
            return (
                f"{GENUINENESS_VALIDATION_CONTROL_ID} was read at floor and c {read!r}, not the "
                f"§9.2 threshold's {threshold.get('median_mmd')!r}, {threshold.get('c_phi')!r}"
            )
    return None


def _genuineness_period_failure(verdicts: Mapping[str, dict[str, Any]]) -> str | None:
    """Return why §6.8.6's period arm does not clear §10's row, or ``None`` if it does.

    §10's row reads both arms: "a failure of either half of either arm, or either arm's verdict
    missing" demotes Outcomes 1, 4, 6, 7 and 12 (amendment 2026-11-30, third entry). A missing,
    failing or unreadable verdict demotes. Its records are read again and recomposed by the
    two-stage count (:func:`~gcpsig.controls.runners.genuineness_validation_period.
    period_validation_verdict_failures`); its c and N are read against the event-set verdict's, and
    its floors, event count, registry snapshot (or calendar) and the events left to the central
    rule against the period floors' verdict, the floors the gate reads on the archive. A verdict either of those lacks is that gate's own failure, and the
    comparison is skipped. Its echo is the config audit's.
    """
    envelope = verdicts.get(GENUINENESS_PERIOD_CONTROL_ID)
    if envelope is None:
        return f"{GENUINENESS_PERIOD_CONTROL_ID} verdict missing"
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    event_result = event_set.get("result") if isinstance(event_set, Mapping) else None
    c_phi = n_eggs = None
    if isinstance(event_result, Mapping):
        selection, echo = event_result.get("selection"), event_result.get("config_echo")
        c_phi = selection.get("selected_c") if isinstance(selection, Mapping) else None
        n_eggs = echo.get("n_eggs") if isinstance(echo, Mapping) else None
    floors_envelope = verdicts.get(PERIOD_FLOORS_CONTROL_ID)
    floors_result = floors_envelope.get("result") if isinstance(floors_envelope, Mapping) else None
    floors = m_events = registry = calendar = left = None
    if isinstance(floors_result, Mapping):
        floors_echo = floors_result.get("config_echo")
        raw_floors = floors_result.get("floors")
        floors = raw_floors if isinstance(raw_floors, Mapping) else None
        if isinstance(floors_echo, Mapping):
            m_events = floors_echo.get("m_events")
            # The registry snapshot the floors' events were read from (amendment 2026-12-08,
            # twenty-ninth entry); a verdict drawn on the calendar before it states the calendar's.
            registry = floors_echo.get("registry_sha256")
            calendar = floors_echo.get("calendar_sha256")
            raw_left = floors_echo.get("left")
            left = raw_left if isinstance(raw_left, Mapping) else None
    failures = period_validation_verdict_failures(
        envelope,
        c_phi=c_phi,
        n_eggs=n_eggs,
        floors=floors,
        m_events=m_events,
        registry_sha256=registry,
        calendar_sha256=calendar,
        left=left,
    )
    if failures:
        return f"{GENUINENESS_PERIOD_CONTROL_ID} does not read: " + "; ".join(failures[:5])
    result = envelope["result"]
    if result.get("passed") is not True:
        halves = result.get("halves")
        readings = (
            {h: v.get("reading") for h, v in halves.items() if isinstance(v, Mapping)}
            if isinstance(halves, Mapping)
            else {}
        )
        return (
            f"{GENUINENESS_PERIOD_CONTROL_ID} failed: its halves read {readings!r} by the "
            "two-stage count"
        )
    return None


def _collect_pass_through_failures(
    verdicts: Mapping[str, dict[str, Any]],
) -> dict[str, str]:
    """Return ``{gate_key → human-readable failure reason}`` for failing gates.

    A gate fails if its verdict is missing or its pass criterion is not ``True``, so a missing
    verdict never scores better than a failed one: since amendment 2026-09-25, sixth entry, that
    holds for §6.8(v)'s set-level control and §6.8.5 too, whose missing verdicts had only warned
    (review finding C1). A missing field is reported as "not recorded", not as a measured failure.
    Gate keys match those in :data:`_OUTCOMES_DEPENDING_ON`.
    """
    failures: dict[str, str] = {}

    for control_id in (PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID):
        envelope = verdicts.get(control_id)
        phase5_key = control_id + ".phase5"
        if envelope is None:
            failures[phase5_key] = f"{control_id} verdict missing"
            continue
        # The Test-A arm is a Phase-3 calibration and blocks lock-in (_check_blocking_gates).
        # The Phase-5 arm gate. ``phase5_passed`` is absent on a pre-extension verdict; absence is
        # not-yet-run, so the Phase-5 outcomes stay demoted rather than passing on a missing arm.
        phase5_passed = envelope["result"].get("phase5_passed", _MISSING)
        if phase5_passed is False:
            failures[phase5_key] = (
                f"{control_id} Phase-5 arm failed (phase5_passed=False): the central joint "
                "headline's or the period reading's null stream fails the K-S test or the rate "
                "conjunct at alpha/2 (amendment 2026-11-26, fourth entry; D⁽²⁾ is reported and gates "
                "nothing, amendment 2026-09-26, fifth entry)"
            )
        elif phase5_passed is not True:
            failures[phase5_key] = (
                f"{control_id} Phase-5 arm not recorded (phase5_passed={phase5_passed!r})"
            )
        # The arm's K–S and rate conjunct on both of Phase 5's readings are re-derived from the
        # stored replicates by the blocking gate (null_control_verdict_failures), which refuses a
        # verdict whose phase5_passed they do not give; so phase5_passed is read here as it stands.

    event_set_phase5 = _event_set_phase5_failure(verdicts.get(EVENT_SET_CONTROL_ID))
    if event_set_phase5 is not None:
        failures[EVENT_SET_CONTROL_ID + ".phase5"] = event_set_phase5
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    if event_set is not None and _phase5_floor_undefined(event_set["result"]):
        failures[EVENT_SET_CONTROL_ID + ".phase5_floor"] = (
            f"{EVENT_SET_CONTROL_ID}: §6.7's Phase-5 floor is undefined (Phase 5 never reaches "
            "0.80 on the final curve), so a Phase 5 the central reading carries has no "
            "clean-rejection zone and Outcomes 1 and 4 are not reached; a Phase 5 the period "
            "reading carries is read against the period floor (§6.8, 'Replicate counts'; "
            "amendments 2026-11-10, sixth entry, and 2026-12-08, seventeenth entry)"
        )

    outcome8 = _outcome8_set_failure(verdicts.get(OUTCOME8_SET_CONTROL_ID))
    if outcome8 is not None:
        failures[OUTCOME8_SET_CONTROL_ID] = outcome8

    separation, monotone = _generator_iii_failures(verdicts.get(GENERATOR_III_CONTROL_ID))
    if separation is not None:
        failures[GENERATOR_III_CONTROL_ID] = separation
    if monotone is not None:
        failures[GENERATOR_III_CONTROL_ID + ".monotone"] = monotone

    genuineness = _genuineness_validation_failure(
        verdicts.get(GENUINENESS_VALIDATION_CONTROL_ID), verdicts.get(EVENT_SET_CONTROL_ID)
    )
    if genuineness is not None:
        failures[GENUINENESS_VALIDATION_CONTROL_ID] = genuineness
    period_arm = _genuineness_period_failure(verdicts)
    if period_arm is not None:
        failures[GENUINENESS_PERIOD_CONTROL_ID] = period_arm

    xor_envelope = verdicts.get(XOR_ABLATION_CONTROL_ID)
    if xor_envelope is None:
        failures[XOR_ABLATION_CONTROL_ID] = f"{XOR_ABLATION_CONTROL_ID} verdict missing"
    elif (xor_passed := xor_envelope["result"].get("passed", _MISSING)) is False:
        failures[XOR_ABLATION_CONTROL_ID] = (
            f"{XOR_ABLATION_CONTROL_ID} failed (passed=False); "
            "level-decomposition interpretation rule §7.6 cannot be relied on"
        )
    elif xor_passed is not True:
        # C2's split, which never reached this gate: an absent field read "failed (passed=False)"
        # (linear lens, carried item, 2026-09-26).
        failures[XOR_ABLATION_CONTROL_ID] = (
            f"{XOR_ABLATION_CONTROL_ID} verdict not recorded (passed={xor_passed!r}); "
            "level-decomposition interpretation rule §7.6 cannot be relied on"
        )

    phase4_control = verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)
    type_i_key = PHASE4_ENRICHMENT_CONTROL_ID + ".type_i"
    if phase4_control is not None:
        # The worse of the producer's (a) and the gate's re-derivation demotes; a disagreement
        # is also refused, in the run-integrity audit (review, chunk 6, S2).
        # A missing or malformed producer field reads as not recorded: never better than a failure.
        producer = (phase4_control["result"].get("type_i") or {}).get("passed")
        producer = producer if isinstance(producer, bool) else None
        derived = _rederive_phase4_type_i(phase4_control["result"])
        rank = {False: 0, None: 1, True: 2}
        worse = min((producer, derived), key=lambda v: rank[v])
        phase4_control = {
            **phase4_control,
            "result": {**phase4_control["result"], "type_i": {"passed": worse}},
        }
    if phase4_control is None:
        failures[type_i_key] = (
            f"{PHASE4_ENRICHMENT_CONTROL_ID} verdict missing: §6.8.5(a)'s Type-I is unmeasured, so "
            "the enrichment p is not known to be calibrated under the null"
        )
    else:
        type_i = phase4_control["result"].get("type_i")
        type_i_passed = type_i.get("passed", _MISSING) if isinstance(type_i, dict) else _MISSING
        if type_i_passed is False:
            failures[type_i_key] = (
                f"{PHASE4_ENRICHMENT_CONTROL_ID}: §6.8.5(a) Type-I failed (the enrichment p is "
                "not calibrated under the null)"
            )
        elif type_i_passed is not True:
            failures[type_i_key] = (
                f"{PHASE4_ENRICHMENT_CONTROL_ID}: §6.8.5(a) Type-I not recorded "
                f"(type_i.passed={type_i_passed!r})"
            )

    return failures


def _power_at_rho_w(points: list[Any], powers: list[float]) -> float | None:
    """Return the power at the curve's ρ_w point, by the producer's exact-grid-point rule."""
    at = [
        power
        for pt, power in zip(points, powers, strict=True)
        if (rho := _number(_field(pt, "rho"))) is not None and abs(rho - RHO_W) <= 1e-12 * RHO_W
    ]
    return at[0] if at else None


def _event_set_test_a_failure(result: Mapping[str, Any]) -> str | None:
    """§6.8.3's Test-A gate, recomputed from the final curve; ``None`` if it passes.

    The gate read ``gate_power_at_rho_w_passed``, a boolean only the orchestrator computes, and
    never checked it against the curve whose Phase-5 sibling it re-reads point by point: a True
    over a curve at 0.10 power everywhere, not monotone, was accepted (review finding S3). This
    recomputation is the only rule since reuse lens R1 (2026-09-25); the stored boolean is a
    report.
    """
    curve = result.get("final_curve")
    if not isinstance(curve, dict):
        return f"{EVENT_SET_CONTROL_ID}: no final curve recorded for §6.8.3's gate"
    points = curve.get("points") or []
    raw = [_number(_field(pt, "test_a_power")) for pt in points]
    powers = [p for p in raw if p is not None]
    if not points or len(powers) != len(points):
        return f"{EVENT_SET_CONTROL_ID}: the final curve records no Test-A power at some point"
    at_rho_w = _power_at_rho_w(points, powers)
    target = _number(curve.get("target_power"))
    if at_rho_w is None:
        return f"{EVENT_SET_CONTROL_ID}: the final curve has no point at rho_w = {RHO_W:.4e}"
    if target is None or not at_rho_w >= target:
        return (
            f"{EVENT_SET_CONTROL_ID}: §6.8.3's set-level power gate, recomputed from the final "
            f"curve: Test-A power at rho_w is {at_rho_w}, below the {curve.get('target_power')!r} "
            "target"
        )
    n = _count(_field(curve.get("config_echo"), "n_replicates"))
    if not monotone_within(powers, tolerance=MONOTONE_TOLERANCE, n=n):
        return f"{EVENT_SET_CONTROL_ID}: Test-A power on the final curve is not monotone"
    return None


def _event_set_phase5_failure(envelope: Mapping[str, Any] | None) -> str | None:
    """§6.8.3's Phase-5 arm at set scale, from the final curve; ``None`` if it passed.

    The arm passes when Phase-5 joint power on generator (ii) at ρ_w reaches the target — the
    magnitude the Test-A gate is read at — and power rises monotonically by the registered §6.8.3
    rule (amendment 2026-09-25, eighth entry; the owner's decision on review finding I5). Round 1
    read "reaches the target anywhere on the curve", whose grid runs to 3ρ_w, without saying so.
    """
    if envelope is None:
        return f"{EVENT_SET_CONTROL_ID} verdict missing"
    curve = envelope["result"].get("final_curve")
    if not isinstance(curve, dict):
        return f"{EVENT_SET_CONTROL_ID}: no final curve recorded"
    raw_echo = curve.get("config_echo")
    echo: dict[str, Any] = raw_echo if isinstance(raw_echo, dict) else {}
    with_phase5 = echo.get("with_phase5", _MISSING)
    if with_phase5 is not True:
        # A curve run without its Phase-5 arm has no Phase-5 power either; the message said the
        # power "never reaches the target" of a power nobody measured (review C2).
        return (
            f"{EVENT_SET_CONTROL_ID}: the final curve recorded no Phase-5 arm "
            f"(with_phase5={with_phase5!r})"
        )
    points = curve.get("points") or []
    # The Test-A arm's readers: this one admitted NaN and inf, and reported a NaN as a measured
    # power "below the target" (reuse lens R8, 2026-09-25).
    raw = [_number(_field(pt, "phase5_joint_power")) for pt in points]
    powers = [p for p in raw if p is not None]
    if not points or len(powers) != len(points):
        return f"{EVENT_SET_CONTROL_ID}: the final curve records no Phase-5 power at some point"
    # The producer's grid-point rule (``BracketCurveResult.power_at``): an exact grid point.
    at_rho_w = _power_at_rho_w(points, powers)
    target = _number(curve.get("target_power"))
    if at_rho_w is None:
        return f"{EVENT_SET_CONTROL_ID}: the final curve has no point at rho_w = {RHO_W:.4e}"
    if target is None or not at_rho_w >= target:
        return (
            f"{EVENT_SET_CONTROL_ID}: Phase-5 power at rho_w = {RHO_W:.4e} is {at_rho_w}, "
            f"below the {curve.get('target_power')!r} target"
        )
    if not monotone_within(
        powers, tolerance=MONOTONE_TOLERANCE, n=_count(echo.get("n_replicates"))
    ):
        return f"{EVENT_SET_CONTROL_ID}: Phase-5 power is not monotone in the magnitude"
    return None


def _outcome8_set_failure(envelope: Mapping[str, Any] | None) -> str | None:
    """Why the set-level §6.8(v) control demotes Outcome 8, or ``None`` if it does not.

    A missing verdict, or a harness with no grid point's Phase-5 rate significantly above α (the
    exact binomial reading of amendment 2026-09-28), measured nothing: Outcome 8 is unreachable as a confirmatory outcome and lock-in proceeds (§6.8(v);
    amendment 2026-09-25, sixth entry). A live harness's shortfalls are reported findings,
    surfaced by :func:`_warning_entries_for_outcome8_power_control`.
    """
    if envelope is None:
        return (
            f"{OUTCOME8_SET_CONTROL_ID} verdict missing: Outcome 8's positive-detection control "
            "has not been run"
        )
    window = _outcome8_window(envelope["result"])
    if window is None:
        return (
            f"{OUTCOME8_SET_CONTROL_ID}: its curve does not record a positive rho, Test-A power "
            "and Phase-5 power at every point, so whether the harness ever rejected is not "
            "recorded"
        )
    if not window.harness_informative:
        return (
            f"{OUTCOME8_SET_CONTROL_ID}: the harness never rejected (no grid point's Phase-5 rate is "
            "significantly above alpha), so the control measured nothing"
        )
    return None


def _outcome8_window(result: Mapping[str, Any]) -> Outcome8Window | None:
    """§6.8(v)'s window flags, re-derived from the recorded curve; ``None`` if it is unreadable.

    The gate read ``harness_informative``, ``phase5_monotonic``, ``clean_window_exists`` and
    ``detection_at_grid_floor`` as stored, beside the curve the producer computes them from: a dead
    curve stored as informative left Outcome 8 reachable, and a non-monotone one stored as monotone
    reported nothing (linear lens L1, 2026-09-26). The rule is the producer's own
    (:func:`~gcpsig.controls.runners.event_set_calibration.derive_outcome8_window`) at the
    registered α, target, deflation bar and tolerance, as §6.8.3's gate and §9.1's selection are
    re-derived; the stored flags are reports.
    """
    curve = result.get("curve")
    if not isinstance(curve, dict):
        return None
    points = curve.get("points") or []
    rhos = [_number(_field(pt, "rho")) for pt in points]
    test_a = [_number(_field(pt, "test_a_power")) for pt in points]
    phase5 = [_number(_field(pt, "phase5_joint_power")) for pt in points]
    grid = [v for v in rhos if v is not None]
    a_powers = [v for v in test_a if v is not None]
    p5_powers = [v for v in phase5 if v is not None]
    if not points or not len(grid) == len(a_powers) == len(p5_powers) == len(points):
        return None
    if any(r <= 0 for r in grid):
        return None
    try:
        return derive_outcome8_window(
            grid,
            a_powers,
            p5_powers,
            alpha=float(DEFAULT_ALPHA_REJECTION),
            target_power=float(DEFAULT_TARGET_POWER),
            deflation_visibility=float(DEFAULT_OUTCOME8_DEFLATION_VISIBILITY),
            monotonic_tolerance=float(MONOTONE_TOLERANCE),
            n_replicates=_count(_curve_replicates(curve)),
        )
    except ValueError:
        return None


def _outcome8_grid_failures(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse a set-level §6.8(v) curve whose points are not its registered grid.

    The flags are read off ``curve.points`` since linear lens L1; only the echo's grid was audited,
    and the fixture carried two points beside a seven-point echo (2026-09-26).
    """
    envelope = verdicts.get(OUTCOME8_SET_CONTROL_ID)
    if envelope is None:
        return []
    failures: list[str] = []
    for name, registered in (("curve", OUTCOME8_GRID), ("dual_c1", OUTCOME8_DUAL_C1_GRID)):
        curve = envelope["result"].get(name)
        if not isinstance(curve, dict):
            continue
        rhos = [_field(pt, "rho") for pt in (curve.get("points") or [])]
        if not _values_equal(rhos, registered):
            failures.append(
                f"{OUTCOME8_SET_CONTROL_ID}: its {name}'s points are at {rhos!r}, not the "
                f"registered {len(registered)}-point grid"
            )
    return failures


def _generator_grid_failures(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse a (i), (iii) or (iv) curve whose points are not its registered (for (i), built) grid.

    The flags are re-derived from ``curve.points``, so the points, not only the echo, must be the
    registered grid (as for §6.8(v), :func:`_outcome8_grid_failures`).
    """
    failures: list[str] = []
    for control_id, (_, registered, _) in _GENERATOR_BATTERIES.items():
        envelope = verdicts.get(control_id)
        curve = envelope["result"].get("curve") if envelope is not None else None
        if not isinstance(curve, dict):
            continue
        points = [_field(pt, "rho") for pt in (curve.get("points") or [])]
        if not _values_equal(points, registered):
            failures.append(
                f"{control_id}: its curve's points are at {points!r}, not the registered "
                f"{len(registered)}-point grid"
            )
        if control_id == GENERATOR_IV_CONTROL_ID and _d2_powers(curve) is None:
            # §6.7 calibrates D⁽²⁾ on (iv), and the gate reports it on every (iv) verdict (S4).
            failures.append(
                f"{control_id}: its curve does not record D⁽²⁾ power at every point, so §6.7's "
                "(iv) calibration of D⁽²⁾ is not measured"
            )
    return failures


def _d2_powers(curve: Mapping[str, Any]) -> list[float] | None:
    """D⁽²⁾'s power at each point of a recorded curve, or ``None`` unless every point has one."""
    points = curve.get("points") or []
    values = [_number(_field(pt, "phase5_d2_power")) for pt in points]
    powers = [v for v in values if v is not None and 0.0 <= v <= 1.0]
    return powers if points and len(powers) == len(points) else None


def _generator_battery_flags(
    control_id: str, result: Mapping[str, Any]
) -> GeneratorBatteryFlags | None:
    """Re-derive a (i), (iii) or (iv) verdict's flags from its recorded curve; ``None`` if unreadable.

    The producer's own rule (:func:`derive_generator_battery`) at the registered α, tolerance and
    separation bar, on the curve's points; the stored flags are reports, as for §6.8(v).
    """
    curve = result.get("curve")
    if not isinstance(curve, dict):
        return None
    points = curve.get("points") or []
    test_a = [_number(_field(pt, "test_a_power")) for pt in points]
    phase5 = [_number(_field(pt, "phase5_joint_power")) for pt in points]
    a_powers = [v for v in test_a if v is not None]
    p5_powers = [v for v in phase5 if v is not None]
    if not points or not len(a_powers) == len(p5_powers) == len(points):
        return None
    try:
        return derive_generator_battery(
            _GENERATOR_BATTERIES[control_id][0],
            a_powers,
            p5_powers,
            alpha=float(DEFAULT_ALPHA_REJECTION),
            monotonic_tolerance=float(MONOTONE_TOLERANCE),
            n_replicates=_count(_curve_replicates(curve)),
            phase5_null_bar=float(GENERATOR_III_PHASE5_NULL_BAR),
            target_power=float(DEFAULT_TARGET_POWER),
            phase5_positive_power=_phase5_positive_power(
                result.get("phase5_positive_control"), n_curve=_count(_curve_replicates(curve))
            ),
            phase5_d2_powers=_d2_powers(curve),
        )
    except ValueError:
        # A power that is not a count over the recorded n: the curve is unreadable.
        return None


def _phase5_positive_power(curve: Any, *, n_curve: int | None) -> float | None:
    """(iii)'s Phase-5 power on generator (ii) at ρ_w, or ``None`` unless recorded as registered.

    One point, at the registered ρ_w, drawn from generator (ii), at no fewer than (iii)'s replicate
    floor (amendment 2026-09-28, fourth entry) and at ``n_curve``, the count of the (iii) curve it
    sits beside: §6.8 item 3 measures it "at the same count, geometry and c". Anything else reads
    as not measured, so Phase 5 is not shown live: a positive control at a larger ρ, or on (iii)
    itself, could pass where the registered one fails. The count was checked against the floor
    alone, so a positive control at 900 passed beside a curve at 2,000; the producer runs both at
    one count, so only a hand-assembled verdict could differ (§6.8 reconciliation, 2026-10-07, V2).
    """
    if not isinstance(curve, dict):
        return None
    points = curve.get("points") or []
    if len(points) != 1 or not isinstance(points[0], dict):
        return None
    injection = _field(_field(curve, "config_echo"), "injection")
    n = _count(_curve_replicates(curve))
    if (
        not _values_equal(_field(points[0], "rho"), RHO_W)
        or injection != EVENT_SET_INJECTION
        or n is None
        or n < GENERATOR_III_REPLICATE_FLOOR
        or n != n_curve
    ):
        return None
    return _number(_field(points[0], "phase5_joint_power"))


def _generator_iii_failures(
    envelope: Mapping[str, Any] | None,
) -> tuple[str | None, str | None]:
    """Why generator (iii) demotes {1, 4, 6}, and why it demotes 6: ``(separation, monotone)``.

    The separation key covers a missing verdict, an unreadable curve, a Test A that never reached
    the 0.80 target on (iii)'s grid (amendment 2026-09-28: it read "never rejected above α", which a
    blind Test A almost never satisfies), a Phase 5 not shown live by its generator-(ii) positive
    control at ρ_w (amendment 2026-09-28, fourth entry) and a Phase 5 above the bar: each leaves
    "Phase 5 null while Test A sees it" unshown. The
    monotone key covers either curve stepping down past the registered allowance (amendment
    2026-09-27, third entry; §6.8 item 3).
    """
    if envelope is None:
        return (
            f"{GENERATOR_III_CONTROL_ID} verdict missing: §6.8 item 3's (ii)-against-(iii) "
            "separation that Outcome 6 rests on is unmeasured",
            None,
        )
    flags = _generator_battery_flags(GENERATOR_III_CONTROL_ID, envelope.get("result", {}))
    if flags is None:
        return (
            f"{GENERATOR_III_CONTROL_ID}: its curve does not record Test-A and Phase-5 power at "
            "every point, so the separation is not recorded",
            None,
        )
    separation: str | None = None
    if not flags.harness_informative:
        separation = (
            f"{GENERATOR_III_CONTROL_ID}: Test A never reached the {DEFAULT_TARGET_POWER} target "
            "on (iii)'s grid, so Phase 5's null there says nothing about the separation"
        )
    elif flags.phase5_live is not True:
        # A Phase 5 that never rejects has power 0 on (iii) and passed the bar (review, chunk 4, I4).
        separation = (
            f"{GENERATOR_III_CONTROL_ID}: Phase 5 is not shown live in the same run (its "
            f"generator-(ii) positive control at rho_w did not reach {DEFAULT_TARGET_POWER}, or is "
            "not recorded as registered), so its null on (iii) says nothing about the separation"
        )
    elif flags.separation_passed is not True:
        separation = (
            f"{GENERATOR_III_CONTROL_ID}: Phase-5 joint power on (iii) reached "
            f"{flags.phase5_max_power!r}, above the {GENERATOR_III_PHASE5_NULL_BAR} separation bar: "
            "Phase 5 reads non-relational variance as relational"
        )
    monotone = _not_monotone(flags)
    return separation, (
        f"{GENERATOR_III_CONTROL_ID}: {monotone} (§6.8 item 3)" if monotone is not None else None
    )


def _not_monotone(flags: GeneratorBatteryFlags) -> str | None:
    """Name the curves of a (i), (iii) or (iv) verdict that step down past the allowance.

    The one reading of §6.8 item 3's "power monotone in each generator's magnitude" for the three
    batteries: both curves, Test A's and Phase 5's (the owner's decision of 2026-09-27), each read
    by :func:`~gcpsig.controls.calibration_utils.monotone_within` inside
    :func:`derive_generator_battery`. ``None`` when both are monotone. What the failure does is
    each generator's own row of §10: (iii) demotes 6, (i) and (iv) are reported.
    """
    curves = [
        name
        for name, ok in (("Test A", flags.test_a_monotonic), ("Phase 5", flags.phase5_monotonic))
        if not ok
    ]
    return f"{' and '.join(curves)} power not monotone in the magnitude" if curves else None


def _warning_entries_for_generator_i(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Report generator (i)'s §6.8 item 3 findings; they demote nothing (§10's map).

    §10: "§6.8.3 generators (i) and (iv) | none: (i) is a reference" (amendment 2026-09-25, fourth
    entry). So a (i) curve not monotone is acted on as (iv)'s is: a reported finding in the lock-in
    record, beside a missing verdict, an unreadable curve, and a harness that never rejected, since
    a dead harness's flat curves pass the monotone rule and would leave the check vacuous. Phase 5's
    M_b joint detecting (i) is reported too. The flags are re-derived from the recorded curve by
    :func:`derive_generator_battery`. A clean, live, monotone (i) verdict adds nothing.

    Built 2026-12-05 (``s1-synthetic-injection-monotone-each-generator``): until then (i) had no
    set-level curve, and nothing read its monotonicity.
    """
    envelope = verdicts.get(GENERATOR_I_CONTROL_ID)
    parts: list[str] = []
    if envelope is None:
        parts.append(
            "the set-level (i) verdict is missing, so its monotone measurement is unrecorded"
        )
    else:
        flags = _generator_battery_flags(GENERATOR_I_CONTROL_ID, envelope.get("result", {}))
        if flags is None:
            parts.append("its curve does not record Test-A and Phase-5 power at every point")
        else:
            if not flags.harness_informative:
                parts.append(
                    "no point of Test A's or Phase 5's curve is significantly above alpha on (i), "
                    "so the harness measured nothing"
                )
            monotone = _not_monotone(flags)
            if monotone is not None:
                parts.append(monotone)
            if flags.phase5_detects:
                parts.append("Phase 5's M_b joint detects (i)")
    if not parts:
        return []
    return [
        f"{SEVERITY_WARNING}: {GENERATOR_I_CONTROL_ID} — reported finding of §6.8 item 3, "
        f"demoting nothing: {'; '.join(parts)}"
    ]


def _warning_entries_for_generator_iv(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Report generator (iv)'s §6.8 item 3 findings; they demote nothing (amendment 2026-09-25).

    A missing verdict, an unreadable curve, a harness that never rejected, either curve not
    monotone, or Phase 5's M_b joint detecting (iv) is a reported finding. The last contradicted
    §6.7's former "null in the linear primary M_b by construction" (the owner's decision on review
    finding K1, amendment 2026-09-28); since amendment 2026-11-28 (fifth entry), settled on the
    registered run, §6.7 expects it at larger magnitudes, and it is still reported. D⁽²⁾'s power by magnitude, and whether it detects (iv), is
    reported on every readable (iv) verdict: §6.7 calibrates D⁽²⁾ on (iv), and it was printed only
    beside an M_b detection, so the case §6.7 expects left no record (the owner's decision on
    review finding S4, amendment 2026-09-28, sixth entry). The flags are re-derived from the
    recorded curve.
    """
    envelope = verdicts.get(GENERATOR_IV_CONTROL_ID)
    if envelope is None:
        finding = "the set-level (iv) verdict is missing, so its monotone measurement is unrecorded"
    else:
        flags = _generator_battery_flags(GENERATOR_IV_CONTROL_ID, envelope.get("result", {}))
        if flags is None:
            finding = "its curve does not record Test-A and Phase-5 power at every point"
        else:
            parts: list[str] = []
            if not flags.harness_informative:
                parts.append(
                    "no point of Test A's or Phase 5's curve is significantly above alpha on (iv), "
                    "so the harness measured nothing"
                )
            monotone = _not_monotone(flags)
            if monotone is not None:
                parts.append(monotone)
            if flags.phase5_detects:
                parts.append(
                    "Phase 5's M_b joint detects (iv), as §6.7 expects at larger magnitudes "
                    "(amendment 2026-11-28, fifth entry)"
                )
            d2 = _d2_powers(envelope["result"]["curve"])
            if d2 is None or flags.d2_detects is None:
                parts.append("D⁽²⁾ is not recorded at every point")
            else:
                verdict = "detects" if flags.d2_detects else "does not detect"
                parts.append(
                    f"D⁽²⁾ {verdict} (iv) (power by magnitude: {d2!r}; significance against "
                    "Binomial(n, alpha) at some point, Bonferroni over its points)"
                )
            finding = "; ".join(parts)
    return [
        f"{SEVERITY_WARNING}: {GENERATOR_IV_CONTROL_ID} — reported finding of §6.8 item 3, "
        f"demoting nothing: {finding}"
    ]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class _Missing:
    """Sentinel for an absent field, with a stable repr for the lock-in record.

    A bare ``object()`` rendered as ``<object object at 0x…>``, so the refusal text written into
    the record differed between two runs on identical input (review finding C2, 2026-09-25).
    """

    def __repr__(self) -> str:
        return "<absent>"


_MISSING: Final[_Missing] = _Missing()


def _audit_config_for(control_id: str, result: Mapping[str, Any]) -> dict[str, Any]:
    """Extract the audit-relevant config values from a runner's result.

    Most runners carry a ``config_echo`` mapping on the result; the two event-set verdicts carry
    some audited values outside their echo. The three paths are kept here so each runner's on-disk
    shape is the single source of truth and the audit follows automatically when a runner is
    updated. (A fourth, for the §9.3 block-length verdict's ``criterion``, retired with §9.3.)
    """
    if control_id == EVENT_SET_CONTROL_ID:
        # The orchestrator's own echo holds the geometry; α, the power target and the monotone
        # tolerance are the final curve's.
        echo = result.get("config_echo")
        pass1 = result.get("pass1_curve")
        # A failure record has no final curve (S5); its α, target and tolerance are pass 1's.
        final = result.get("final_curve")
        curve = final if isinstance(final, dict) else pass1
        if not isinstance(echo, dict) or not isinstance(curve, dict):
            return {}
        raw_echo = curve.get("config_echo")
        curve_echo: dict[str, Any] = raw_echo if isinstance(raw_echo, dict) else {}
        selection = result.get("selection")
        threshold = result.get("threshold")
        return {
            **echo,
            "alpha": curve.get("alpha", _MISSING),
            "target_power": curve.get("target_power", _MISSING),
            "monotonic_tolerance": curve_echo.get("monotonic_tolerance", _MISSING),
            **_sub_result_geometry("pass1_curve", pass1),
            "pass1_curve.c_phi": _field(pass1, "c_phi"),
            "pass1_curve.alpha": _field(pass1, "alpha"),
            "pass1_curve.target_power": _field(pass1, "target_power"),
            "pass1_curve.grid": _field(_field(pass1, "config_echo"), "grid"),
            # The final curve's own keys read the final curve only: a missing one is audited as
            # absent, never as pass 1.
            **_sub_result_geometry("final_curve", final),
            "final_curve.grid": _field(_field(final, "config_echo"), "grid"),
            **_sub_result_geometry("selection", selection),
            "selection.c_grid": _field(selection, "c_grid"),
            "selection.alpha": _field(_field(selection, "config_echo"), "alpha"),
            "selection.alpha_type_i": _field(_field(selection, "config_echo"), "alpha_type_i"),
            **_sub_result_geometry("threshold", threshold),
            "threshold.alpha": _field(_field(threshold, "config_echo"), "alpha"),
            **_sub_result_geometry("phase5_floor", result.get("phase5_floor")),
            **_sub_result_geometry("testc_floor", result.get("testc_floor"), _STAGE_GEOMETRY),
            "pass1_curve.injection": _field(_field(pass1, "config_echo"), "injection"),
            "final_curve.injection": _field(_field(final, "config_echo"), "injection"),
            "phase5_floor.injection": _field(
                _field(result.get("phase5_floor"), "config_echo"), "injection"
            ),
            "phase5_floor.c_phi": _field(result.get("phase5_floor"), "c_phi"),
            "testc_floor.n_outer_folds": _field(
                _field(result.get("testc_floor"), "config_echo"), "n_outer_folds"
            ),
            "testc_floor.n_inner_folds": _field(
                _field(result.get("testc_floor"), "config_echo"), "n_inner_folds"
            ),
        }
    if control_id == OUTCOME8_SET_CONTROL_ID:
        echo = result.get("config_echo")
        if not isinstance(echo, dict):
            return {}
        return {
            **echo,
            "deflation_visibility": result.get("deflation_visibility", _MISSING),
            **_sub_result_geometry("curve", result.get("curve")),
            "curve.grid": _field(_field(result.get("curve"), "config_echo"), "grid"),
            "curve.alpha": _field(result.get("curve"), "alpha"),
            "curve.target_power": _field(result.get("curve"), "target_power"),
            **_sub_result_geometry("dual_c1", result.get("dual_c1")),
            "dual_c1.grid": _field(_field(result.get("dual_c1"), "config_echo"), "grid"),
            "dual_c1.c_phi": _field(result.get("dual_c1"), "c_phi"),
            "dual_c1.alpha": _field(result.get("dual_c1"), "alpha"),
            "dual_c1.target_power": _field(result.get("dual_c1"), "target_power"),
            "curve.injection": _field(_field(result.get("curve"), "config_echo"), "injection"),
            "dual_c1.injection": _field(_field(result.get("dual_c1"), "config_echo"), "injection"),
        }
    if control_id in _GENERATOR_BATTERIES:
        echo = result.get("config_echo")
        if not isinstance(echo, dict):
            return {}
        curve = result.get("curve")
        control = result.get("phase5_positive_control")
        positive = (
            {
                **_sub_result_geometry("phase5_positive_control", control),
                "phase5_positive_control.alpha": _field(control, "alpha"),
            }
            if control_id == GENERATOR_III_CONTROL_ID
            else {}
        )
        return {
            **echo,
            **positive,
            **_sub_result_geometry("curve", curve),
            "curve.grid": _field(_field(curve, "config_echo"), "grid"),
            "curve.injection": _field(_field(curve, "config_echo"), "injection"),
            "curve.alpha": _field(curve, "alpha"),
            "curve.target_power": _field(curve, "target_power"),
            "curve.monotonic_tolerance": _field(
                _field(curve, "config_echo"), "monotonic_tolerance"
            ),
            "curve.with_d2": _field(_field(curve, "config_echo"), "with_d2"),
        }
    config_echo = result.get("config_echo")
    if not isinstance(config_echo, dict):
        return {}
    return dict(config_echo)


def _field(container: Any, key: str) -> Any:
    """``container[key]`` if ``container`` is a mapping holding it, else :data:`_MISSING`."""
    return container.get(key, _MISSING) if isinstance(container, dict) else _MISSING


def _sub_result_geometry(
    prefix: str, sub: Any, keys: tuple[str, ...] = _CURVE_GEOMETRY
) -> dict[str, Any]:
    """Return a sub-result's geometry under ``prefix``: B from it, the rest from its echo."""
    raw = sub.get("config_echo") if isinstance(sub, dict) else None
    echo: dict[str, Any] = raw if isinstance(raw, dict) else {}
    values = {f"{prefix}.{key}": echo.get(key, _MISSING) for key in keys if key != "B"}
    if "B" in keys:
        values[f"{prefix}.B"] = _field(sub, "B")
    return values


def _values_equal(actual: Any, expected: Any) -> bool:
    """Lenient equality for JSON-decoded config values.

    Floats compare with a tight relative tolerance, so a value computed from its registered
    definition (``RHO_W · 0.2``, a grid point) matches the same value computed another way to
    the last few ulps. Sequences compare element-wise under the same rule so a list-of-floats
    from JSON matches a tuple-of-floats from a runner constant. Anything else falls back to
    ``==``.

    The relative tolerance's *digits* are incidental and deliberately unpinned: any value in a
    wide band does the same job, so a test asserting ``1e-9`` rather than ``1.1e-9`` would fix an
    arbitrary number. What is not incidental is the band itself, which
    ``TestValuesEqualToleranceBand`` pins — the tolerance must sit far **above** the ~1 ulp
    (~1e-16 relative) noise it exists to absorb, and far **below** any difference that could
    distinguish two pre-registered values, or the audit would start reporting phantom deviations
    at one end and waving through a substituted hyperparameter at the other. Both mutation chunks
    that reached this line flagged it as their least confident equivalence; the band is the answer
    to why it is one.

    There is **no absolute tolerance**. It was ``1e-12``, which the band never probed below 0.01:
    for the Phase-4 row's registered ``zero_tolerance`` (1e-15) and ``svd_rcond_factor`` (machine
    epsilon) it accepted every value in [0, 1e-12] — 0.0 and 450× the registered value alike
    (vacuity lens F3, 2026-09-26). JSON round-trips a float exactly, so a registered value needs
    none, and none is registered as 0.0.
    """
    if actual is _MISSING:
        return False
    # ``True == 1``: a boolean stood in for c = 1.0 in a grid and for a c_phi, and was accepted
    # (review finding I6, 2026-09-25). A bool matches only a bool.
    if isinstance(actual, bool) is not isinstance(expected, bool):
        return False
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        return math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=0.0)
    if isinstance(expected, (list, tuple)) and isinstance(actual, (list, tuple)):
        if len(actual) != len(expected):
            return False
        return all(_values_equal(a, e) for a, e in zip(actual, expected, strict=False))
    return bool(actual == expected)


def _prefix(strings: Iterable[str], prefix: str) -> list[str]:
    """Return each string with ``"<prefix>: "`` prepended.

    Used both for plain narrative prefixes (e.g. ``"config audit: "``)
    and for severity tags (e.g. ``"REFUSAL"`` becomes ``"REFUSAL: ..."``).
    The trailing ``": "`` is supplied here so callers pass the bare tag.
    """
    return [f"{prefix}: {s}" for s in strings]


def _warning_entries_for_demoted_outcomes(
    unreachable: Mapping[int, list[str]],
) -> list[str]:
    """One ``WARNING:`` line per demoted §7.4 outcome.

    Multiple per-outcome reasons (e.g. an outcome blocked by both §6.8.1
    and §6.8.2 failures) are joined with ``"; "`` so each outcome
    contributes a single entry. This keeps the failure list scannable
    while still preserving every reason.
    """
    entries: list[str] = []
    for outcome in sorted(unreachable):
        reasons = unreachable[outcome]
        if not reasons:
            continue
        name = _OUTCOME_NAMES.get(outcome, "unknown")
        joined = "; ".join(reasons)
        entries.append(f"{SEVERITY_WARNING}: outcome {outcome} ({name}) demoted — {joined}")
    return entries


def _warning_entries_for_demoted_phases(reasons: Mapping[str, list[str]]) -> list[str]:
    """One ``WARNING:`` line per phase §10 demotes, with what it then means.

    §10's first bullet for both; for Phase 4, its bullet "Phase 4's null fails calibration" too.
    """
    entries: list[str] = []
    for phase in [p for p in (PHASE_4, PHASE_5) if p in reasons]:
        consequence = (
            "reported descriptively rather than inferentially, in its own tables, with the "
            "failure stated beside it, and its tests are not ledger entries (§10)"
        )
        if phase == PHASE_4:
            consequence += (
                "; its p-values are reported with an explicit calibration caveat and are "
                "descriptive only, and lock-in proceeds for Phases 3 and 5 (§10, 'Phase 4's null "
                "fails calibration')"
            )
        entries.append(
            f"{SEVERITY_WARNING}: {phase} demoted to exploratory supplementary analysis — "
            f"{'; '.join(reasons[phase])}; {consequence}"
        )
    return entries


def _warning_entries_for_owed_phase5_control(
    reachable: Mapping[int, bool],
) -> list[str]:
    """One ``WARNING:`` per reachable outcome whose Phase-5 *null-side* control is owed.

    2026-06-15: closed — :data:`_OUTCOMES_OWED_PHASE5_CONTROL` is now empty
    (§6.8.1/§6.8.2 gained Phase-5 arms; see the ".phase5" gate keys), so this
    emits nothing. Retained as a no-op guard so the closed debt is documented
    and a regression that re-introduced the gap would resurface here.
    Informational only — does not block lock-in.
    """
    entries: list[str] = []
    for outcome in sorted(_OUTCOMES_OWED_PHASE5_CONTROL):
        if reachable.get(outcome):
            name = _OUTCOME_NAMES.get(outcome, "unknown")
            entries.append(
                f"{SEVERITY_WARNING}: outcome {outcome} ({name}) reachable, but its "
                "Phase-5 null-side calibration control is not yet implemented"
            )
    return entries


def _warning_entries_for_outcome8_power_control(
    reachable: Mapping[int, bool],
    verdicts: Mapping[str, dict[str, Any]],
) -> list[str]:
    """Surface the reported findings of Outcome 8's §6.8(v) control, non-blockingly.

    The evidence is the **set-level** control (``OUTCOME8_SET_CONTROL_ID``; amendment 2026-09-25,
    second entry). It read the per-window construction check, whose triad routes on a proxy, and
    labelled every failure from its prose (review findings F1, S2, L5, K4). Labels now come from the
    structured fields:

    - absent, an unreadable curve, or a harness that never rejected → Outcome 8 is demoted
      (:func:`_outcome8_set_failure`), so it is not reachable here and nothing is added;
    - Phase 5 not monotone, never reaching the target, or no clean window → a **reported
      finding** (§6.8(v), §7.4), with §7.4's binding scope for an Outcome-8 call only when a
      measured window is absent;
    - otherwise → no warning.

    Every flag is re-derived from the recorded curve (:func:`_outcome8_window`), not read as stored
    (linear lens L1, 2026-09-26).

    Never blocks lock-in: generator (v) "imposes no new lock-in gate".
    """
    envelope = verdicts.get(OUTCOME8_SET_CONTROL_ID)
    if not reachable.get(8) or envelope is None:
        return []
    name = _OUTCOME_NAMES.get(8, "unknown")
    window = _outcome8_window(envelope.get("result", {}))
    if window is None:
        # Unreadable: _outcome8_set_failure demotes 8, so it is not reachable here.
        return []
    findings: list[str] = []
    if not window.phase5_monotonic:
        findings.append("Phase-5 power on (v) is not monotone in the magnitude (§6.8(v)(a))")
    if window.clean_window_exists:
        pass
    elif window.detection_rho is None:
        # No detection bound at all: §6.8(v)(a)'s reach fails, and there is no band for §7.4's
        # scope to confine a call to (linear lens L4, 2026-09-26).
        findings.append(
            "Phase-5 power on (v) never reaches the target on the grid (§6.8(v)(a)), so there is "
            "no detection band"
        )
    elif window.detection_at_grid_floor:
        # The per-window twin calls this case unresolved (chunk 1, L2); written as a measured
        # absence it would carry §7.4's binding scope for a window nobody resolved (review I8).
        findings.append(
            "the Outcome-8 detection window is unresolved below the grid (detection at the grid "
            "floor): the grid does not reach low enough to say whether a clean window exists"
        )
    else:
        findings.append(
            "no clean Outcome-8 detection window at set scale (detection "
            f"{window.detection_rho!r}, deflation {window.deflation_rho!r}); per §7.4 an Outcome-8 "
            "call is confined to a narrow, impure band and reported with that scope"
        )
    if not findings:
        return []
    return [
        f"{SEVERITY_WARNING}: outcome 8 ({name}) — reported finding of the §6.8(v) control, not "
        "a calibration failure: " + "; ".join(findings)
    ]


def _outcome8_summary_powers(curve: Any) -> list[tuple[float, tuple[float, ...]]] | None:
    """Each point's ρ and its per-summary Phase-5 powers, or ``None`` unless every point has them.

    The powers are in :data:`~gcpsig.network.phase5.SUMMARY_NAMES` order, as the set-level control
    records them (``BracketPoint.phase5_summary_powers``).
    """
    if not isinstance(curve, dict):
        return None
    rows: list[tuple[float, tuple[float, ...]]] = []
    for point in curve.get("points") or []:
        rho = _number(_field(point, "rho"))
        raw = _field(point, "phase5_summary_powers")
        if rho is None or not isinstance(raw, list | tuple) or len(raw) != len(SUMMARY_NAMES):
            return None
        powers = [_number(v) for v in raw]
        readable = [v for v in powers if v is not None and 0.0 <= v <= 1.0]
        if len(readable) != len(powers):
            return None
        rows.append((rho, tuple(readable)))
    return rows or None


def _warning_entries_for_outcome8_summary_breakdown(
    verdicts: Mapping[str, dict[str, Any]],
) -> list[str]:
    """Report §6.8(v)(a)'s per-summary breakdown off the set-level verdict; it decides nothing.

    Each summary's Phase-5 power at every grid point (amendment 2026-10-07, the owner's decision on
    the §6.8 reconciliation's finding V1). The set-level verdict recorded them and nothing read them,
    while (a)'s text said all three coordinates detect (v): true at per-window magnitudes, and at set
    scale only from 27ρ_w, since (v)'s off-diagonal mean is (N − 1)× weaker than (ii)'s and its
    detection rides on the spectral pair (``docs/phase6_diagnostics.md`` 2026-07-18). A missing
    verdict adds nothing here: it demotes Outcome 8 (:func:`_outcome8_set_failure`).
    """
    envelope = verdicts.get(OUTCOME8_SET_CONTROL_ID)
    if envelope is None:
        return []
    result = envelope.get("result")
    rows = _outcome8_summary_powers(result.get("curve") if isinstance(result, dict) else None)
    if rows is None:
        breakdown = "not recorded at every point of the curve"
    else:
        breakdown = "; ".join(
            f"rho {rho:.3e}: "
            + ", ".join(
                f"{name} {power:.3f}" for name, power in zip(SUMMARY_NAMES, powers, strict=True)
            )
            for rho, powers in rows
        )
    return [
        f"{SEVERITY_WARNING}: {OUTCOME8_SET_CONTROL_ID} — §6.8(v)(a)'s per-summary breakdown, "
        f"reported and gating nothing: {breakdown}"
    ]


def _warning_entries_for_phase4_control(
    reachable: Mapping[int, bool],
    verdicts: Mapping[str, dict[str, Any]],
) -> list[str]:
    """Surface §6.8.5(b)'s reported finding, non-blockingly.

    The control (``PHASE4_ENRICHMENT_CONTROL_ID``; amendment 2026-07-08) is the
    null-path (Type-I) + positive two-generator control that makes the Phase-4
    enrichment verdict interpretable — event-aligned injection detects,
    event-independent stays null (licensing an enrichment null as Outcome 5,
    did-not-occur, rather than a power failure). The outcomes that consume that verdict are
    :data:`_OUTCOMES_MISSING_PHASE4_CONTROL` = {1, 4, 5, 13}. **Outcome 6 (a Phase-5 outcome)
    is deliberately not among them.**

    A missing verdict or a failed (a) arm demotes them (:func:`_collect_pass_through_failures`),
    so nothing is added here. A (b) shortfall, or a (b) arm not recorded, is a reported finding
    for whichever of them remain reachable; both arms passing adds nothing. Never blocks lock-in;
    the real-scan requirement is enforced by :func:`_audit_synthetic_stand_in` (REFUSAL until
    ``synthetic_stand_in=False``).
    """
    owed = sorted(o for o in _OUTCOMES_MISSING_PHASE4_CONTROL if reachable.get(o))
    envelope = verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)
    if not owed or envelope is None:
        return []
    owed_str = ", ".join(str(o) for o in owed)
    result = envelope.get("result", {})
    positive = result.get("positive")
    discriminated = (
        positive.get("discrimination_passed", _MISSING) if isinstance(positive, dict) else _MISSING
    )
    # (a), the Type-I arm, demotes through _OUTCOMES_DEPENDING_ON; only (b)'s shortfall is the
    # reported finding (§6.8.5). Every failure was labelled one (review finding K5).
    if discriminated is False:
        return [
            f"{SEVERITY_WARNING}: §6.8.5(b) positive control did not discriminate — reported "
            f"finding for outcomes {{{owed_str}}}, not a calibration failure"
        ]
    if discriminated is not True:
        return [
            f"{SEVERITY_WARNING}: §6.8.5(b) positive control not recorded "
            f"(discrimination_passed={discriminated!r}) — outcomes {{{owed_str}}} carry no "
            "detectability record"
        ]
    return []


def _warning_entries_for_period_reading(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """§6.8.7's period reading: reported, gating nothing, so every entry is a ``WARNING``.

    The replication "also reports, gating nothing, the power of Test A's decision p" at ξ₀, ρ* and
    ρ_w on the window placement and at ξ₀ on the field placement, and "writes a verdict of its own"
    (§6.8.7, amendment 2026-11-30, third entry). §10 has no row for it, so a missing verdict, one
    that does not read, and one off the registered construction each warn and demote nothing; one
    that reads is reported with each point's decision power. It is read again whole
    (:func:`~gcpsig.controls.runners.period_reading.period_reading_verdict_failures`): every
    point's power re-derived from each replicate's central p and two halves' p by production's
    ``pair_p`` and ``combined_p``; its c, N, ρ* and M against the event-set verdict's selected c,
    N_cal, final ρ* and M; its period events, registry snapshot (or calendar) and the events left
    against the period floors' verdict's; and its echo against the registered construction
    (:data:`~gcpsig.controls.runners.period_reading.REGISTERED_ECHO`). A comparison whose verdict
    is absent is skipped: that verdict's own gate reads its absence. Warning-only by the owner's
    decision of 2026-12-03, which kept it so (``s1-calibration-period-reading``).
    """
    envelope = verdicts.get(PERIOD_READING_CONTROL_ID)
    if envelope is None:
        return [
            f"{SEVERITY_WARNING}: {PERIOD_READING_CONTROL_ID} verdict missing: §6.8.7's report of "
            "Test A's decision power beside the central curve is not read (amendment 2026-11-30, "
            "third entry); it gates nothing"
        ]
    event_set = verdicts.get(EVENT_SET_CONTROL_ID)
    event_result = event_set.get("result") if isinstance(event_set, Mapping) else None
    c_phi = n_eggs = rho_star = m_events = None
    if isinstance(event_result, Mapping):
        selection, echo = event_result.get("selection"), event_result.get("config_echo")
        c_phi = selection.get("selected_c") if isinstance(selection, Mapping) else None
        if isinstance(echo, Mapping):
            n_eggs, m_events = echo.get("n_eggs"), echo.get("m_events")
        rho_star = event_result.get("rho_star_final")
    floors = verdicts.get(PERIOD_FLOORS_CONTROL_ID)
    floors_result = floors.get("result") if isinstance(floors, Mapping) else None
    floors_echo = floors_result.get("config_echo") if isinstance(floors_result, Mapping) else None
    period_events = registry = calendar = left = None
    if isinstance(floors_echo, Mapping):
        period_events = floors_echo.get("m_events")
        registry, calendar = floors_echo.get("registry_sha256"), floors_echo.get("calendar_sha256")
        raw_left = floors_echo.get("left")
        left = raw_left if isinstance(raw_left, Mapping) else None
    failures = period_reading_verdict_failures(
        envelope,
        c_phi=c_phi,
        n_eggs=n_eggs,
        rho_star=rho_star,
        m_events=m_events,
        period_events=period_events,
        registry_sha256=registry,
        calendar_sha256=calendar,
        left=left,
    )
    result = envelope.get("result")
    echo = result.get("config_echo") if isinstance(result, Mapping) else None
    if isinstance(echo, Mapping):
        failures.extend(
            f"its echo is off the registered construction, {deviation}"
            for deviation in period_reading_echo_deviations(echo)
        )
    if failures:
        return [
            f"{SEVERITY_WARNING}: {PERIOD_READING_CONTROL_ID} does not read, and is not reported "
            f"(it gates nothing): {'; '.join(failures[:5])}"
        ]
    assert isinstance(result, Mapping)
    points = result["points"]
    read = "; ".join(
        f"{name} {point['decision_rejections']}/{point['replicates']}"
        for name, point in points.items()
    )
    return [
        f"{SEVERITY_WARNING}: {PERIOD_READING_CONTROL_ID} reported, gating nothing (§6.8.7): "
        f"Test A's decision p rejects at {read}"
    ]


def _warning_entries_for_ignored_verdicts(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Say which recognised verdicts gate nothing, so their presence is not read as evidence."""
    entries: list[str] = []
    if POWER_SWEEP_CONTROL_ID in verdicts:
        entries.append(
            f"{SEVERITY_WARNING}: {POWER_SWEEP_CONTROL_ID} verdict ignored — the legacy "
            "per-small-set sweep gates nothing since the 2026-07-10 amendment; §9.1, §9.2 and "
            f"§6.8.3 are read from {EVENT_SET_CONTROL_ID}"
        )
    if OUTCOME8_CONTROL_ID in verdicts:
        entries.append(
            f"{SEVERITY_WARNING}: {OUTCOME8_CONTROL_ID} verdict ignored — the per-window check is "
            "a construction check, not §6.8(v)(c)'s evidence (amendment 2026-09-25, second "
            f"entry); the set-level {OUTCOME8_SET_CONTROL_ID} verdict is"
        )
    return entries
