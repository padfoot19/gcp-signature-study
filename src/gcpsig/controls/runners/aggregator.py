"""Lock-in verdict aggregator.

Reads every verdict JSON file produced by the Phase 6 / §9 calibration
runners and assembles a single :class:`LockInVerdict` describing whether
OSF lock-in is permitted, which §7.4 named outcomes remain confirmatory,
and — if lock-in is refused — exactly why.

The aggregator is the structural counterpart to the runner-kwarg
discipline noted in ``docs/phase6_diagnostics.md`` 2026-05-14: each
runner exposes tunable kwargs whose defaults match the pre-registration,
and each runner's verdict file echoes the kwargs it actually consumed.
This module compares those echoes against the runners' own
``DEFAULT_*`` constants and the documented per-control success
predicates, so the lock-in gate is a single deterministic function of
the committed verdict files plus the locked config's mtime.

Scope of this chunk
-------------------
* Aggregation logic only. A future ``gcpsig calibrate-aggregate`` CLI
  may wrap :func:`aggregate_verdicts` thinly; this module deliberately
  contains no CLI surface.
* Operates on already-written verdict files. The aggregator does not
  itself run any calibration.

Decision-flow summary
---------------------
``aggregate_verdicts`` evaluates four refusal conditions, three
content-based blocking gates, and four pass-through (outcome-demoting)
gates, in that order. Each finding is emitted into
:attr:`LockInVerdict.lock_in_failure_reasons` with a severity prefix:

* ``"REFUSAL: ..."`` — blocks lock-in (refusal condition).
* ``"BLOCKING: ..."`` — blocks lock-in (content gate).
* ``"WARNING: ..."`` — does **not** block lock-in; informs the operator
  that a §7.4 outcome has been demoted (either by a pass-through gate
  failure or because the outcome depends on Phase 4 / Phase 5 / post-hoc
  diagnostics infrastructure not yet implemented).

``lock_in_permitted`` is the conjunction of "no ``REFUSAL:``" and
"no ``BLOCKING:``" — ``WARNING:`` entries are informational only.
Surfacing demotions in the same list means an all-pass-but-everything-
demoted run no longer looks deceptively clean: ``lock_in_permitted`` may
be ``True`` while ``lock_in_failure_reasons`` carries explicit per-
outcome WARNING entries the operator must reckon with.

1. **Refusal conditions** — any of these forces
   ``lock_in_permitted = False`` regardless of the rest:

   - any verdict's ``git_commit`` equals
     :data:`gcpsig.controls.runners._verdict.GIT_COMMIT_UNAVAILABLE`;
   - any verdict's audited config values deviate from the runner's
     pre-registered ``DEFAULT_*`` (see :data:`PREREGISTERED_DEFAULTS`);
   - the §6.8.2 verdict (if present) lacks ``synthetic_stand_in: false``
     in its ``config_echo`` (i.e. it was generated against the
     :class:`gcpsig.controls.synthetic.BinomialNullGenerator` stand-in
     rather than the real archive);
   - any verdict file's mtime is older than ``config_path``'s mtime.

2. **Lock-in-blocking gates** — outcome-independent: lock-in requires
   that the three calibration-of-record steps have actually passed.

   - §9.3 verdict missing or ``passed = False``;
   - §9.1+§9.2+§6.8.3 verdict missing, or
     ``phi_scaling_passed = False``, or ``selected_c is None``;
   - §9.1+§9.2+§6.8.3 verdict's ``effect_size_threshold_passed = False``.

3. **Pass-through gates** — lock-in may still be permitted, but the
   §7.4 named outcomes whose preconditions include the failed control
   are demoted to unreachable with a human-readable reason.

Outcome reachability follows the named-outcome table in
``docs/pre_registration.md`` §7.4 (the amended twelve-outcome list).
Outcomes whose analysis infrastructure is not yet built are flagged as
**not yet implementable** rather than failing the audit: outcomes
7 / 9 / 10 are unreachable today (7 needs the post-hoc Phase 6
instrumental diagnostics; 9 / 10 need the §6.9 alternative-mechanism
battery). Phase 4 became library-complete in chunks 5b and 6
(2026-05-15 / 2026-05-16) and Phase 5 on 2026-06-14, at which point
outcomes 1 / 6 / 8 — which depend on a Phase-5 verdict — left the
unreachable set; their Phase-5 *calibration* debt (§6.8.1 / §6.8.2 do
not yet run through Phase 5) is tracked in
:data:`_OUTCOMES_OWED_PHASE5_CONTROL` and surfaced as a ``WARNING:``.

References
----------
- ``docs/pre_registration.md`` §7.4 (named outcomes), §9 (calibration
  steps), §10 (contingencies for calibration failure).
- ``docs/phase6_diagnostics.md`` 2026-05-14 (runner kwarg discipline,
  lock-in audit step, §6.8.2 synthetic-stand-in caveat).
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    REQUIRED_VERDICT_FIELDS,
)
from gcpsig.controls.runners.block_length import (
    CONTROL_ID as BLOCK_LENGTH_CONTROL_ID,
)
from gcpsig.controls.runners.block_length import (
    DEFAULT_MAX_LAG_SECONDS,
    DEFAULT_THRESHOLD,
)

# Phase 4 chunk-6 control identifier. Defined as a module-level
# constant a few lines below, alongside the other CONTROL_ID
# constants — hardcoded (rather than imported from
# :mod:`gcpsig.controls.runners.phase4_anomaly_scan`) to break a
# circular import; see the chunk-6 diagnostics' "Circular-import
# resolution" paragraph for the full trace. A test pins the two
# constants in sync.
from gcpsig.controls.runners.power_sweep import (
    CONTROL_ID as POWER_SWEEP_CONTROL_ID,
)
from gcpsig.controls.runners.power_sweep import (
    DEFAULT_ALPHA_REJECTION,
    DEFAULT_ALPHA_TYPE_I,
    DEFAULT_C_GRID,
    DEFAULT_INJECTION,
    DEFAULT_MAGNITUDE_GRID,
    DEFAULT_MONOTONIC_TOLERANCE,
    DEFAULT_N_EGGS_PER_WINDOW,
    DEFAULT_OUTCOME8_AGGREGATE_INVISIBLE_RATIO,
    DEFAULT_OUTCOME8_AGGREGATE_VISIBLE_RATIO,
    DEFAULT_OUTCOME8_DEFLATION_VISIBILITY,
    DEFAULT_OUTCOME8_SPECTRAL_STRUCTURE_MIN,
    DEFAULT_SELECTION_MAGNITUDE,
    DEFAULT_TARGET_MAGNITUDE,
    DEFAULT_TARGET_POWER,
    OUTCOME8_CONTROL_ID,
)
from gcpsig.controls.runners.uniformity import (
    DEFAULT_KS_ALPHA,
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
    DEFAULT_REJECTION_RATE_THRESHOLD,
)

#: Phase 4 chunk-6 control identifier. Hardcoded literal to break the
#: ``aggregator`` ↔ ``phase4_anomaly_scan`` ↔ ``gcpsig.anomaly.enrichment``
#: ↔ ``gcpsig.controls.runners._verdict`` import cycle; the runner
#: module is the authoritative source and
#: ``test_aggregator_and_runner_control_id_in_sync`` pins the two
#: declarations against each other.
PHASE4_ANOMALY_SCAN_CONTROL_ID: Final[str] = "phase4_anomaly_scan"

#: §6.8.5 Phase-4 enrichment control identifier (null-path Type-I + positive
#: two-generator + diurnality; amendment 2026-07-08). Hardcoded literal for the
#: same cycle-breaking reason as ``PHASE4_ANOMALY_SCAN_CONTROL_ID`` — the runner
#: module imports ``gcpsig.anomaly.enrichment`` and ``_verdict`` (which reach
#: this module via ``controls.runners.__init__``). The runner is the
#: authoritative source; ``test_phase4_enrichment_control_id_in_sync`` pins the
#: two declarations against each other.
PHASE4_ENRICHMENT_CONTROL_ID: Final[str] = "phase4_enrichment_control"

#: §6.9.4 timing/archive-integrity battery test identifier. Hardcoded literal
#: for the same cycle-breaking reason as ``PHASE4_ANOMALY_SCAN_CONTROL_ID``:
#: ``gcpsig.alternatives.timing_archive`` imports ``controls.runners._verdict``
#: (which triggers ``controls.runners.__init__`` → this module), so importing
#: its ``CONTROL_ID`` here would close a cycle. The runner module is the
#: authoritative source; ``test_timing_archive_control_id_in_sync`` pins the two.
#: This is a §6.9 **battery** test, not a §6.8 control — its verdict is
#: recognised and provenance-audited if present, but it enters no gating set
#: (no blocking gate, no demotion in ``_OUTCOMES_DEPENDING_ON``); it feeds the
#: (later) §7.7 attribution rule, not lock-in.
TIMING_ARCHIVE_CONTROL_ID: Final[str] = "§6.9.4"

#: Severity prefix for lock-in-blocking refusal conditions (git commit
#: sentinel, config-echo deviation, synthetic-stand-in caveat, temporal
#: consistency). Entries with this prefix flip ``lock_in_permitted`` to
#: ``False``.
SEVERITY_REFUSAL: Final[str] = "REFUSAL"

#: Severity prefix for lock-in-blocking content-gate failures (the §9
#: calibration steps did not pass). Entries with this prefix flip
#: ``lock_in_permitted`` to ``False``.
SEVERITY_BLOCKING: Final[str] = "BLOCKING"

#: Severity prefix for informational entries: §7.4 outcomes demoted by
#: pass-through gate failures or by not-yet-implementable phases.
#: Entries with this prefix do **not** affect ``lock_in_permitted``.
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
}

#: Canonical control-id strings used elsewhere in this module. Re-exported
#: for tests that want to assemble synthetic verdict directories without
#: depending on the underlying runner modules.
KNOWN_CONTROL_IDS: Final[frozenset[str]] = frozenset(
    {
        BLOCK_LENGTH_CONTROL_ID,
        POWER_SWEEP_CONTROL_ID,
        OUTCOME8_CONTROL_ID,
        PSEUDORANDOM_CONTROL_ID,
        SHUFFLED_EVENT_CONTROL_ID,
        XOR_ABLATION_CONTROL_ID,
        PHASE4_ANOMALY_SCAN_CONTROL_ID,
        PHASE4_ENRICHMENT_CONTROL_ID,
        # §6.9 battery: recognised + provenance-audited if present, but gates
        # nothing (see TIMING_ARCHIVE_CONTROL_ID). Exploratory §6.9.5/§6.9.6
        # are deliberately absent — they emit no verdict and gate nothing.
        TIMING_ARCHIVE_CONTROL_ID,
    }
)


#: Per-control audit map of ``{config_key → expected_default}``. Built
#: from each runner's ``DEFAULT_*`` constants so a runner's default
#: change is automatically reflected in the audit. Lists are stored
#: rather than tuples so the comparison against the JSON-decoded
#: ``config_echo`` (which contains lists, not tuples) is symmetric.
PREREGISTERED_DEFAULTS: Final[dict[str, dict[str, Any]]] = {
    BLOCK_LENGTH_CONTROL_ID: {
        "threshold": float(DEFAULT_THRESHOLD),
        "max_lag_seconds": int(DEFAULT_MAX_LAG_SECONDS),
    },
    POWER_SWEEP_CONTROL_ID: {
        "injection": str(DEFAULT_INJECTION),
        "c_grid": [float(c) for c in DEFAULT_C_GRID],
        "magnitude_grid": sorted(float(d) for d in DEFAULT_MAGNITUDE_GRID),
        "alpha_type_i": float(DEFAULT_ALPHA_TYPE_I),
        "alpha_rejection": float(DEFAULT_ALPHA_REJECTION),
        "selection_magnitude": float(DEFAULT_SELECTION_MAGNITUDE),
        "target_power": float(DEFAULT_TARGET_POWER),
        "target_magnitude": float(DEFAULT_TARGET_MAGNITUDE),
        "monotonic_tolerance": float(DEFAULT_MONOTONIC_TOLERANCE),
        "n_eggs_per_window": int(DEFAULT_N_EGGS_PER_WINDOW),
    },
    # §6.8(v) Outcome-8 positive-detection control (amendments 2026-06-24/25).
    # Audit only the **locked decision thresholds** — the power target and the
    # discrimination cut-points — not the Monte-Carlo budget (B, n_eggs, paths,
    # T) or the egg count, which legitimately vary between the test fixtures and
    # the GCP-scale production run.
    OUTCOME8_CONTROL_ID: {
        "target_power": float(DEFAULT_TARGET_POWER),
        "aggregate_visible_ratio": float(DEFAULT_OUTCOME8_AGGREGATE_VISIBLE_RATIO),
        "aggregate_invisible_ratio": float(DEFAULT_OUTCOME8_AGGREGATE_INVISIBLE_RATIO),
        "spectral_structure_min": float(DEFAULT_OUTCOME8_SPECTRAL_STRUCTURE_MIN),
        "deflation_visibility": float(DEFAULT_OUTCOME8_DEFLATION_VISIBILITY),
    },
    PSEUDORANDOM_CONTROL_ID: {
        "alpha": float(DEFAULT_KS_ALPHA),
        "n_eggs_per_window": int(DEFAULT_N_EGGS_PER_WINDOW),
    },
    SHUFFLED_EVENT_CONTROL_ID: {
        "alpha": float(DEFAULT_KS_ALPHA),
        "n_eggs_per_window": int(DEFAULT_N_EGGS_PER_WINDOW),
    },
    XOR_ABLATION_CONTROL_ID: {
        "alpha": float(XOR_DEFAULT_ALPHA),
        "marginal_bias_p_offset": float(DEFAULT_MARGINAL_BIAS_P_OFFSET),
        "ar_rho": float(DEFAULT_AR_RHO),
        "rejection_rate_threshold": float(DEFAULT_REJECTION_RATE_THRESHOLD),
        "n_eggs_per_window": int(DEFAULT_N_EGGS_PER_WINDOW),
    },
    # §6.9.4 battery test (audit-only). Locked B (Appendix A) and per-test α
    # (§6.9 / §7.7). Literal values, not imports, for the cycle-breaking reason
    # documented on TIMING_ARCHIVE_CONTROL_ID. Audited if a verdict is present;
    # never required (the test runs post-lock on the main set).
    TIMING_ARCHIVE_CONTROL_ID: {
        "alpha": 0.05,
        "B": 10_000,
    },
}


#: Reasons each currently-unimplementable §7.4 outcome cannot be
#: evaluated. Recorded explicitly so the aggregator's output is
#: meaningful at the current state of the project; when Phases 4 / 5
#: and the post-hoc diagnostics infrastructure land, the corresponding
#: entries are removed and these outcomes become evaluable through the
#: normal gate logic.
_NOT_YET_IMPLEMENTABLE_OUTCOMES: Final[dict[int, list[str]]] = {
    # 2026-06-14: Phase 5 (network correlation) became library-complete, so
    # outcomes 1, 6 and 8 — which depend on a Phase-5 verdict — left this set
    # and are now reachable. 2026-06-15: §6.8.1/§6.8.2 were extended through
    # Phase 5 and §6.8.3 retargeted to generator (ii), so their Phase-5
    # *null-side* calibration debt is closed (see _OUTCOMES_DEPENDING_ON's
    # ".phase5" keys); outcome 8's residual *positive-detection* gap is tracked
    # in _OUTCOMES_MISSING_PHASE5_POWER_CONTROL, not here. What remains depends
    # on infrastructure still to land. 2026-06-15 (§6.9 archive-only tier): the
    # §6.9.4 trigger coordinate for Outcome 10 is now built (and emits an
    # audited verdict), but Outcome 10's *selection* is a §7.7 rule-1
    # conjunction needing §6.9.1/2/3 too — so 10 stays here with a refined
    # reason rather than clearing. Each reason records the specific inputs owed:
    7: [
        "Outcome 10's sibling: needs §6.9.1 (device-family) consistent + a "
        "post-hoc Phase-6 hardware-characteristic window-subset diagnostic + "
        "§7.7 rule 3 — all not yet implemented"
    ],
    9: [
        "needs §6.9.2 (population-density) AND §6.9.3 (event-category) both "
        "consistent + §7.7 rule 2 — not yet implemented (await the GPW raster "
        "and the locked event-category coding)"
    ],
    10: [
        "§6.9.4 (archive-handling) is built and emits a verdict, but the named "
        "Outcome 10 is a §7.7 rule-1 conjunction — §6.9.4 consistent AND "
        "§6.9.1/§6.9.2/§6.9.3 all not-supported — and §6.9.1/2/3 plus the §7.7 "
        "attribution rule are not yet implemented; the standalone §6.9.4 verdict "
        "is reportable as an input but does not by itself select Outcome 10"
    ],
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
#: §6.8(v) **sign-balanced generator** + the :func:`...power_sweep.run_outcome8_control`
#: control now provide it (on the M_b Phase-5 primary; amendments 2026-06-24/25),
#: so the set is empty. Kept (empty) + pinned by a test, like
#: :data:`_OUTCOMES_OWED_PHASE5_CONTROL`; the control's per-run status is surfaced
#: by :func:`_warning_entries_for_outcome8_power_control`. See
#: ``docs/phase5_diagnostics.md``.
_OUTCOMES_MISSING_PHASE5_POWER_CONTROL: Final[frozenset[int]] = frozenset()


#: Outcomes that consume the **Phase-4 enrichment verdict** and therefore owe
#: the §6.8.5 Phase-4 enrichment control (null-path Type-I + positive
#: two-generator; amendment 2026-07-08). Unlike the two Phase-5 markers above,
#: this is an **open** debt (non-empty): the control exists as a synthetic
#: stand-in but the pseudorandom / real-scan wiring is archive-gated. The set is
#: {1, 3, 4, 5} — Outcome 1's "Phase 4 enrichment significant" conjunct, Outcome 3's
#: "fails Phase 4 enrichment" arm, Outcome 4's "fails Phase 4 enrichment" conjunct (since
#: amendment 2026-09-18, third entry — a Phase-4 verdict that is wrong in either direction
#: moves a result between Outcomes 1 and 4), and Outcome 5 (event-independent anomaly).
#: **Outcome 6 is deliberately absent — it is the Phase-5 "aggregate deviation
#: without coordination" outcome and is not gated by any Phase-4 control** (the
#: canonical §7.4 numbering; a stale 8-outcome schema once called
#: event-independent anomaly "Outcome 6"). Surfaced as a non-blocking WARNING by
#: :func:`_warning_entries_for_phase4_control` (the generator-(v) precedent); the
#: real-scan / pseudorandom requirement is separately enforced by
#: :func:`_audit_synthetic_stand_in`. Pinned by a constant-assertion test.
_OUTCOMES_MISSING_PHASE4_CONTROL: Final[frozenset[int]] = frozenset({1, 3, 4, 5})

#: Outcomes whose §7.7 **mundane-mechanism attribution route** does not exist yet.
#:
#: §7.7: "Mechanism attribution for a base Outcome 8 routes through the §6.9.9
#: mask-family-resolved coordinate … **Until §6.9.9 is built**, a base Outcome 8 with a
#: mundane-mechanism question routes to §7.5 with this caveat explicitly recorded (the
#: battery could not have attributed it)." §6.9.9 is registered `absent`.
#:
#: Outcome 8 is genuinely *reachable* — it is not in
#: :data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES` and should not be, since the §6.9.1–4 battery
#: cannot see an aggregate-invisible signal at all. What is missing is the record that its
#: only attribution route is unbuilt. Until 2026-09-02 the aggregator contained no
#: occurrence of "6.9.9" and emitted nothing here, so a lock-in run could report Outcome 8
#: as confirmatory with no note that §7.7 requires it to route to §7.5. Outcomes 7, 9 and
#: 10 each carry an explicit reason naming their missing §6.9 coordinate; this one did not.
_OUTCOMES_MISSING_BATTERY_ATTRIBUTION: Final[dict[int, str]] = {
    8: (
        "§6.9.9 (mask-family-resolved pairwise structure) is not built, and §7.7 makes it "
        "the sole mundane-mechanism attribution route for a base Outcome 8 — the "
        "§6.9.1-§6.9.4 battery stratifies the aggregate statistic and is uninformative "
        "for an aggregate-invisible signal. Per §7.7 this outcome routes to §7.5 with the "
        "caveat that the battery could not have attributed it"
    ),
}


#: Outcomes whose preconditions per §7.4 require each calibration
#: gate. Ordered identically to the named outcomes in
#: ``docs/pre_registration.md`` §7.4. Outcomes preempted by
#: :data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES` are deliberately omitted from
#: the dependency lists below; once those phases land, they slot in
#: here without restructuring the table.
_OUTCOMES_DEPENDING_ON: Final[dict[str, frozenset[int]]] = {
    # Re-derived from the amended §7.4 (the pre-amendment sets referenced the
    # since-removed experimenter outcome and the old numbering — see
    # ``docs/phase5_diagnostics.md`` 2026-06-14). The ".phase5" keys are the
    # 2026-06-15 control-battery completion (this chunk).
    #
    # §6.8.1 failure (Type-I calibration uncertain) demotes outcomes that rest
    # on a Phase-3 supervised *rejection*: 1 (network reject), 3 (supervised
    # reject), 4 (level-2 reject), 6 (network reject), 7 (network reject),
    # 12 (network reject).
    PSEUDORANDOM_CONTROL_ID: frozenset({1, 3, 4, 6, 7, 12}),
    # §6.8.1 Phase-5 arm (the null substrate through the M_b primary + D⁽²⁾,
    # asserted null) calibrates the Type-I of the *Phase-5* rejection side:
    # 1 (inter-egg confirmation), 4 (inter-egg correlation without Phase-4
    # corroboration — it needs the Phase-5 relational resolution since
    # amendment 2026-09-18, third entry), 6 (Phase-5 null), 8 (Phase-5-only
    # rejection — this is where 8's null-side control finally lives).
    PSEUDORANDOM_CONTROL_ID + ".phase5": frozenset({1, 4, 6, 8}),
    # §6.8.2 failure (matching may introduce spurious signal) demotes the same
    # Phase-3 rejection-side set; its Phase-5 arm the same Phase-5 set.
    SHUFFLED_EVENT_CONTROL_ID: frozenset({1, 3, 4, 6, 7, 12}),
    SHUFFLED_EVENT_CONTROL_ID + ".phase5": frozenset({1, 4, 6, 8}),
    # §6.8.3 failure (Phase-3 network-path power inadequate) demotes the
    # positive-detection outcomes. Retargeted to generator (ii) per amendment
    # item 4 (2026-06-15), so this now rests on the correct level-2 injection.
    POWER_SWEEP_CONTROL_ID + ".synthetic_injection": frozenset({1, 4, 6}),
    # §6.8.3 Phase-5 arm (generator (ii) through the M_b primary) is the
    # positive-detection gate for the Phase-5 primary: 1, 4 and 6 (4 since
    # amendment 2026-09-18, third entry: it now requires the Phase-5 relational
    # resolution, as 1 does). NOT 8 — (ii) is uniform linear coupling the
    # aggregate also catches, so it does not exercise 8's
    # structured/nonlinear-invisible-to-aggregate content; that gap is in
    # _OUTCOMES_MISSING_PHASE5_POWER_CONTROL.
    POWER_SWEEP_CONTROL_ID + ".phase5": frozenset({1, 4, 6}),
    # §6.8.4 failure (level-decomposition §7.6 interpretation invalid) demotes
    # the two level-interpretation outcomes: 4 (level-2 dominant) and 12
    # (level-1 dominant).
    XOR_ABLATION_CONTROL_ID: frozenset({4, 12}),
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
        without blocking lock-in. The list is empty iff lock-in is
        permitted **and** every §7.4 outcome is reachable, which today
        is impossible because outcomes 1 / 6 / 7 / 8 always emit
        WARNING entries against Phases 4 / 5 / post-hoc diagnostics.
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
        ``True`` iff no verdict carries
        :data:`gcpsig.controls.runners._verdict.GIT_COMMIT_UNAVAILABLE`.
    temporal_consistency_passed
        ``True`` iff no verdict file's mtime is strictly older than the
        configs file's mtime.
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
    temporal_consistency_passed: bool
    aggregation_timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))


def aggregate_verdicts(verdict_dir: Path, config_path: Path) -> LockInVerdict:
    """Aggregate every verdict file under ``verdict_dir`` into one decision.

    Parameters
    ----------
    verdict_dir
        Directory containing the calibration verdict JSON files. Every
        ``*.json`` file directly inside (non-recursive) is read; files
        whose ``control_id`` does not appear in
        :data:`KNOWN_CONTROL_IDS` are kept in :attr:`verdicts` for the
        audit trail but contribute nothing to the gate logic.
    config_path
        Path to ``configs/registered.yaml`` (or any locked-config
        equivalent). Its mtime is the reference point for the temporal
        consistency check.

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
        decision the aggregator should silently make for the operator).
    """
    verdict_dir = Path(verdict_dir)
    config_path = Path(config_path)
    if not verdict_dir.is_dir():
        raise FileNotFoundError(f"verdict directory does not exist: {verdict_dir}")
    if not config_path.is_file():
        raise FileNotFoundError(f"config file does not exist: {config_path}")

    files = sorted(verdict_dir.glob("*.json"))
    verdicts: dict[str, dict[str, Any]] = {}
    file_by_control: dict[str, Path] = {}
    for file_path in files:
        envelope = _read_verdict_envelope(file_path)
        control_id = envelope["control_id"]
        if control_id in verdicts:
            raise ValueError(
                f"duplicate verdict for control_id {control_id!r}: "
                f"{file_by_control[control_id]} and {file_path}"
            )
        verdicts[control_id] = envelope
        file_by_control[control_id] = file_path

    findings: list[str] = []

    git_commit_audit_passed, git_failures = _audit_git_commits(verdicts)
    findings.extend(_prefix(git_failures, SEVERITY_REFUSAL))

    config_audit_passed, config_failures = _audit_config_echoes(verdicts)
    findings.extend(_prefix(_prefix(config_failures, "config audit: "), SEVERITY_REFUSAL))

    stand_in_failures = _audit_synthetic_stand_in(verdicts)
    findings.extend(_prefix(stand_in_failures, SEVERITY_REFUSAL))

    temporal_consistency_passed, temporal_failures = _audit_temporal_consistency(
        verdicts, file_by_control, config_path
    )
    findings.extend(_prefix(temporal_failures, SEVERITY_REFUSAL))

    blocking_failures = _check_blocking_gates(verdicts)
    findings.extend(_prefix(blocking_failures, SEVERITY_BLOCKING))

    phase4_blocking, phase4_warning = _audit_phase4_anomaly_scan(verdicts)
    findings.extend(_prefix(phase4_blocking, SEVERITY_BLOCKING))
    findings.extend(_prefix(phase4_warning, SEVERITY_WARNING))

    reachable, unreachable = _evaluate_outcome_reachability(verdicts)
    findings.extend(_warning_entries_for_demoted_outcomes(unreachable))
    findings.extend(_warning_entries_for_owed_phase5_control(reachable))
    findings.extend(_warning_entries_for_outcome8_power_control(reachable, verdicts))
    findings.extend(_warning_entries_for_phase4_control(reachable, verdicts))
    findings.extend(_warning_entries_for_battery_attribution(reachable))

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
        temporal_consistency_passed=temporal_consistency_passed,
    )


# ---------------------------------------------------------------------------
# File reading
# ---------------------------------------------------------------------------


def _read_verdict_envelope(path: Path) -> dict[str, Any]:
    """Parse one verdict JSON file and validate its top-level shape."""
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ValueError(f"verdict file is not valid JSON: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"verdict file's top level is not an object: {path}")
    missing = REQUIRED_VERDICT_FIELDS - payload.keys()
    if missing:
        raise ValueError(f"verdict file is missing required fields {sorted(missing)}: {path}")
    if not isinstance(payload.get("result"), dict):
        raise ValueError(f"verdict file's 'result' is not an object: {path}")
    return payload


# ---------------------------------------------------------------------------
# Audits
# ---------------------------------------------------------------------------


def _audit_git_commits(verdicts: Mapping[str, dict[str, Any]]) -> tuple[bool, list[str]]:
    """Check that no verdict carries the ``unknown`` commit sentinel."""
    failures: list[str] = []
    for control_id, envelope in verdicts.items():
        if envelope.get("git_commit") == GIT_COMMIT_UNAVAILABLE:
            failures.append(
                f"git commit audit: verdict {control_id!r} has "
                f"git_commit={GIT_COMMIT_UNAVAILABLE!r} (calibration was run "
                "outside a git repository or with corrupted git state)"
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
        actual = _audit_config_for(control_id, envelope["result"])
        for key, expected_value in expected.items():
            actual_value = actual.get(key, _MISSING)
            if not _values_equal(actual_value, expected_value):
                failures.append(
                    f"{control_id}.{key}: expected {expected_value!r}, got {actual_value!r}"
                )
    return (not failures), failures


def _audit_synthetic_stand_in(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Refuse if §6.8.2 or phase4_anomaly_scan verdict lacks a real-archive marker.

    Both runners' :data:`gcpsig.controls.synthetic` and real-archive
    paths produce structurally identical verdict envelopes; only the
    ``synthetic_stand_in`` flag distinguishes them. The lock-in audit
    refuses to lock until both runners have been re-executed against
    the real archive with ``synthetic_stand_in=False``.
    """
    failures: list[str] = []
    for control_id in (
        SHUFFLED_EVENT_CONTROL_ID,
        PHASE4_ANOMALY_SCAN_CONTROL_ID,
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
                "config_echo does not declare synthetic_stand_in=False; the "
                "real-archive integration has not been performed (see "
                "docs/phase6_diagnostics.md 2026-05-14)"
            )
    return failures


def _audit_phase4_anomaly_scan(
    verdicts: Mapping[str, dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Map the Phase 4 ``verdict_zone`` to severity-tier findings.

    Returns ``(blocking_findings, warning_findings)``. The
    ``synthetic_stand_in`` check happens in
    :func:`_audit_synthetic_stand_in`; this function only handles
    the content-side mapping of the five-zone verdict taxonomy:

    - ``descriptive_only`` → ``BLOCKING``: §10 calibration-failure
      contingency. The block length is at or beyond the **23-hour
      downgrade threshold** (1 h below the §9.3 **24-hour** cap), so the
      bootstrap p-value is reported as descriptive only and Phase 4
      cannot lock.
    - ``not_enriched_low_precision`` → ``WARNING``: the bootstrap
      rejected the null but the event-hit odds ratio sits below the
      §6.6 10× effect-size bar (a precision multiplier until amendment
      2026-09-19; the zone keeps its name).
    - ``enriched`` and ``not_enriched_low_p`` → no finding.
    - ``calibration_pending`` → no finding (the runner raises
      :class:`gcpsig.anomaly.CalibrationPendingError` before
      producing a verdict; if a malformed envelope still carries
      that zone, the runner-side validation is the right place to
      surface that, not this audit).

    Verdict envelope absent: no findings. The lock-in audit's other
    layers (outcome reachability, missing-verdict gates) own that.
    """
    envelope = verdicts.get(PHASE4_ANOMALY_SCAN_CONTROL_ID)
    if envelope is None:
        return ([], [])
    result = envelope.get("result")
    if not isinstance(result, dict):
        return ([], [])
    enrichment = result.get("enrichment_verdict")
    zone: Any = None
    if isinstance(enrichment, dict):
        zone = enrichment.get("verdict_zone")
    if zone == "descriptive_only":
        return (
            [
                f"{PHASE4_ANOMALY_SCAN_CONTROL_ID} verdict_zone="
                f"'descriptive_only' (§10 contingency — block length at or "
                f"beyond the 23-h downgrade threshold, 1 h below the §9.3 "
                f"24-h cap; bootstrap p reported descriptively only)"
            ],
            [],
        )
    if zone == "not_enriched_low_precision":
        return (
            [],
            [
                f"{PHASE4_ANOMALY_SCAN_CONTROL_ID} verdict_zone="
                f"'not_enriched_low_precision' (bootstrap rejected null but "
                f"event-hit odds ratio below the §6.6 10x effect-size bar)"
            ],
        )
    return ([], [])


def _audit_temporal_consistency(
    verdicts: Mapping[str, dict[str, Any]],
    file_by_control: Mapping[str, Path],
    config_path: Path,
) -> tuple[bool, list[str]]:
    """Check no verdict file is older than the locked-config file."""
    config_mtime = config_path.stat().st_mtime
    failures: list[str] = []
    for control_id in verdicts:
        verdict_path = file_by_control[control_id]
        verdict_mtime = verdict_path.stat().st_mtime
        if verdict_mtime < config_mtime:
            failures.append(
                f"temporal consistency: verdict {control_id!r} "
                f"(mtime {verdict_mtime}) predates {config_path.name} "
                f"(mtime {config_mtime})"
            )
    return (not failures), failures


# ---------------------------------------------------------------------------
# Blocking and pass-through gates
# ---------------------------------------------------------------------------


def _check_blocking_gates(verdicts: Mapping[str, dict[str, Any]]) -> list[str]:
    """Return content-gate failure reasons; empty iff all gates passed.

    Entries are bare (no severity prefix); the caller prepends
    ``"BLOCKING: "``.
    """
    failures: list[str] = []

    block_length_envelope = verdicts.get(BLOCK_LENGTH_CONTROL_ID)
    if block_length_envelope is None:
        failures.append(f"{BLOCK_LENGTH_CONTROL_ID} verdict missing")
    elif not bool(block_length_envelope["result"].get("passed")):
        failures.append(f"{BLOCK_LENGTH_CONTROL_ID} verdict has passed=False")

    power_sweep_envelope = verdicts.get(POWER_SWEEP_CONTROL_ID)
    if power_sweep_envelope is None:
        failures.append(f"{POWER_SWEEP_CONTROL_ID} verdict missing")
    else:
        result = power_sweep_envelope["result"]
        if not bool(result.get("phi_scaling_passed")):
            failures.append(
                f"{POWER_SWEEP_CONTROL_ID} has phi_scaling_passed=False (§9.1 selection failed)"
            )
        if result.get("selected_c") is None:
            failures.append(f"{POWER_SWEEP_CONTROL_ID} has selected_c=None (§9.1 selection failed)")
        if not bool(result.get("effect_size_threshold_passed")):
            failures.append(
                f"{POWER_SWEEP_CONTROL_ID} has effect_size_threshold_passed=False "
                "(§9.2 threshold not found inside δ grid)"
            )

    return failures


def _evaluate_outcome_reachability(
    verdicts: Mapping[str, dict[str, Any]],
) -> tuple[dict[int, bool], dict[int, list[str]]]:
    """Compute the §7.4 outcome reachability map.

    Outcomes preempted by :data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES` are
    marked unreachable with the phase-N reason. The remaining outcomes
    are evaluated against the four pass-through gates per the demotion
    table.
    """
    failing_gates = _collect_pass_through_failures(verdicts)

    reachable: dict[int, bool] = {}
    unreachable: dict[int, list[str]] = {}

    for outcome in range(1, 13):
        if outcome in _NOT_YET_IMPLEMENTABLE_OUTCOMES:
            unreachable[outcome] = list(_NOT_YET_IMPLEMENTABLE_OUTCOMES[outcome])
            continue
        reasons = [
            failure_reason
            for gate_key, failure_reason in failing_gates.items()
            if outcome in _OUTCOMES_DEPENDING_ON.get(gate_key, frozenset())
        ]
        if reasons:
            unreachable[outcome] = reasons
        else:
            reachable[outcome] = True

    return reachable, unreachable


def _collect_pass_through_failures(
    verdicts: Mapping[str, dict[str, Any]],
) -> dict[str, str]:
    """Return ``{gate_key → human-readable failure reason}`` for failing gates.

    A gate fails if its verdict is missing or its pass criterion is
    ``False``. Gate keys match those in :data:`_OUTCOMES_DEPENDING_ON`.
    """
    failures: dict[str, str] = {}

    for control_id in (PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID):
        envelope = verdicts.get(control_id)
        phase5_key = control_id + ".phase5"
        if envelope is None:
            failures[control_id] = f"{control_id} verdict missing"
            failures[phase5_key] = f"{control_id} verdict missing"
            continue
        ks_result = envelope["result"]
        if not bool(ks_result.get("passed")):
            failures[control_id] = f"{control_id} failed (passed=False)"
        # The Phase-5 arm gate. ``phase5_passed`` is absent on a pre-extension
        # verdict; treat absence as not-yet-run so the Phase-5 outcomes stay
        # demoted rather than silently passing on a missing arm.
        if not bool(ks_result.get("phase5_passed")):
            failures[phase5_key] = (
                f"{control_id} phase5_passed=False (Phase-5 M_b/D⁽²⁾ "
                "uniformity arm absent or not null)"
            )

    power_sweep_envelope = verdicts.get(POWER_SWEEP_CONTROL_ID)
    syn_key = POWER_SWEEP_CONTROL_ID + ".synthetic_injection"
    phase5_inj_key = POWER_SWEEP_CONTROL_ID + ".phase5"
    if power_sweep_envelope is None:
        failures[syn_key] = f"{POWER_SWEEP_CONTROL_ID} verdict missing"
        failures[phase5_inj_key] = f"{POWER_SWEEP_CONTROL_ID} verdict missing"
    else:
        ps_result = power_sweep_envelope["result"]
        if not bool(ps_result.get("synthetic_injection_passed")):
            failures[syn_key] = (
                f"{POWER_SWEEP_CONTROL_ID} synthetic_injection_passed=False "
                "(§6.8.3 Phase-3 power criterion not met)"
            )
        if not bool(ps_result.get("phase5_injection_passed")):
            failures[phase5_inj_key] = (
                f"{POWER_SWEEP_CONTROL_ID} phase5_injection_passed=False "
                "(§6.8.3 Phase-5 M_b power criterion not met)"
            )

    xor_envelope = verdicts.get(XOR_ABLATION_CONTROL_ID)
    if xor_envelope is None:
        failures[XOR_ABLATION_CONTROL_ID] = f"{XOR_ABLATION_CONTROL_ID} verdict missing"
    elif not bool(xor_envelope["result"].get("passed")):
        failures[XOR_ABLATION_CONTROL_ID] = (
            f"{XOR_ABLATION_CONTROL_ID} failed (passed=False); "
            "level-decomposition interpretation rule §7.6 cannot be relied on"
        )

    return failures


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_MISSING: Final[object] = object()


def _audit_config_for(control_id: str, result: Mapping[str, Any]) -> dict[str, Any]:
    """Extract the audit-relevant config values from a runner's result.

    Most runners carry a ``config_echo`` mapping on the result; the
    block-length runner does not, so its audit values are pulled from
    ``criterion`` instead. The two paths are kept here so each runner's
    on-disk shape is the single source of truth and the audit follows
    automatically when a runner is updated.
    """
    if control_id == BLOCK_LENGTH_CONTROL_ID:
        criterion = result.get("criterion")
        if not isinstance(criterion, dict):
            return {}
        return {
            "threshold": criterion.get("threshold"),
            "max_lag_seconds": criterion.get("max_lag_seconds"),
        }
    config_echo = result.get("config_echo")
    if not isinstance(config_echo, dict):
        return {}
    return dict(config_echo)


def _values_equal(actual: Any, expected: Any) -> bool:
    """Lenient equality for JSON-decoded config values.

    Floats compare with a tight relative tolerance to absorb JSON
    round-trip noise (``0.05`` ↔ ``0.05000000000000001`` at extreme
    representations). Sequences compare element-wise under the same
    rule so a list-of-floats from JSON matches a tuple-of-floats from a
    runner constant. Anything else falls back to ``==``.

    The two tolerance *digits* are incidental and deliberately unpinned: any
    value in a wide band does the same job, so a test asserting ``1e-9`` rather
    than ``1.1e-9`` would fix an arbitrary number. What is not incidental is the
    band itself, which
    ``TestValuesEqualToleranceBand`` pins — the tolerance must sit far **above**
    the ~1 ulp (~1e-16 relative) noise it exists to absorb, and far **below** any
    difference that could distinguish two pre-registered values, or the audit
    would start reporting phantom deviations at one end and waving through a
    substituted hyperparameter at the other. Both mutation chunks that reached
    this line flagged it as their least confident equivalence; the band is the
    answer to why it is one.
    """
    if actual is _MISSING:
        return False
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        return math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-12)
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
    """Surface Outcome 8's generator-(v) positive-detection control, non-blockingly.

    The §6.8(v) control (``OUTCOME8_CONTROL_ID``; amendments 2026-06-24/25) is
    Outcome 8's positive-detection control — the sign-balanced generator (v) on
    the M_b primary. With it built, the historical gap (no §6.8 generator
    injected coupling invisible to the aggregate) is closed:
    :data:`_OUTCOMES_MISSING_PHASE5_POWER_CONTROL` is now empty. This entry keeps
    a reachable Outcome 8 from looking *fully* gated when the control has not run
    or did not pass — an absent ``§6.8(v)`` verdict → "not yet run"; a present
    verdict with ``passed: false`` → a **reported finding** (e.g. no clean
    detection window — per §6.8/§7.4 a reported finding, *not* a calibration
    failure). Present and passed → no warning. Never blocks lock-in.
    """
    if not reachable.get(8):
        return []
    name = _OUTCOME_NAMES.get(8, "unknown")
    envelope = verdicts.get(OUTCOME8_CONTROL_ID)
    if envelope is None:
        return [
            f"{SEVERITY_WARNING}: outcome 8 ({name}) reachable; its §6.8(v) "
            "generator-(v) positive-detection control has not been run"
        ]
    result = envelope.get("result", {})
    if not result.get("passed", False):
        reason = result.get("failure_reason") or "conjunction not demonstrated"
        return [
            f"{SEVERITY_WARNING}: outcome 8 ({name}) §6.8(v) control ran but did not "
            f"pass — reported finding (not a calibration failure, §6.8/§7.4): {reason}"
        ]
    return []


def _warning_entries_for_battery_attribution(reachable: Mapping[int, bool]) -> list[str]:
    """Record that a reachable outcome's §7.7 attribution route is unbuilt.

    A warning rather than an unreachability entry, because the outcome *is* reachable —
    see :data:`_OUTCOMES_MISSING_BATTERY_ATTRIBUTION`. Never blocks lock-in; the point is
    that §7.7 requires the caveat be "explicitly recorded", and an audit trail that omits
    it reads as a confirmed outcome rather than one the battery could not speak to.
    """
    return [
        f"{SEVERITY_WARNING}: outcome {outcome} — {reason}"
        for outcome, reason in sorted(_OUTCOMES_MISSING_BATTERY_ATTRIBUTION.items())
        if reachable.get(outcome)
    ]


def _warning_entries_for_phase4_control(
    reachable: Mapping[int, bool],
    verdicts: Mapping[str, dict[str, Any]],
) -> list[str]:
    """Surface the §6.8.5 Phase-4 enrichment control, non-blockingly.

    The control (``PHASE4_ENRICHMENT_CONTROL_ID``; amendment 2026-07-08) is the
    null-path (Type-I) + positive two-generator control that makes the Phase-4
    enrichment verdict interpretable — event-aligned injection detects,
    event-independent stays null (licensing an enrichment null as Outcome 5,
    did-not-occur, rather than a power failure). It is owed by the outcomes that
    consume that verdict, :data:`_OUTCOMES_MISSING_PHASE4_CONTROL` = {1, 3, 4, 5}.
    **Outcome 6 (a Phase-5 outcome) is deliberately not among them.**

    Absent verdict → "not run"; present with ``passed: false`` → a reported
    finding; present and passed → cleared (no warning). Never blocks lock-in
    (the generator-(v) precedent); the real-scan / pseudorandom requirement is
    separately enforced by :func:`_audit_synthetic_stand_in` (REFUSAL until
    ``synthetic_stand_in=False``).
    """
    owed = sorted(o for o in _OUTCOMES_MISSING_PHASE4_CONTROL if reachable.get(o))
    if not owed:
        return []
    owed_str = ", ".join(str(o) for o in owed)
    envelope = verdicts.get(PHASE4_ENRICHMENT_CONTROL_ID)
    if envelope is None:
        return [
            f"{SEVERITY_WARNING}: outcomes {{{owed_str}}} consume the Phase-4 enrichment "
            "verdict; its §6.8.5 null-path + positive-detection control has not been run"
        ]
    result = envelope.get("result", {})
    if not result.get("passed", False):
        reason = result.get("failure_reason") or "control not demonstrated"
        return [
            f"{SEVERITY_WARNING}: §6.8.5 Phase-4 enrichment control ran but did not pass — "
            f"reported finding for outcomes {{{owed_str}}}: {reason}"
        ]
    return []
