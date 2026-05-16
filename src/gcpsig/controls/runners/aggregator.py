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
``docs/pre_registration.md`` §7.4. Outcomes whose preconditions
involve Phase 5 (or post-hoc diagnostics infrastructure) are flagged
as **not yet implementable** rather than failing the audit:
outcomes 1 / 7 / 8 are unreachable today because the analyses they
depend on are still to land; outcomes 2 / 3 / 4 / 5 / 6 are evaluated
against the gates above. Phase 4 became library-complete in chunks
5b and 6 (2026-05-15 / 2026-05-16), at which point outcome 6 —
which depends only on Phase 4 — transitioned out of the unreachable
set; see ``docs/phase4_diagnostics.md`` chunk-6 follow-up.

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
    DEFAULT_DELTA_GRID,
    DEFAULT_MONOTONIC_TOLERANCE,
    DEFAULT_N_EGGS_PER_WINDOW,
    DEFAULT_SELECTION_DELTA_SIGMA,
    DEFAULT_TARGET_DELTA_SIGMA,
    DEFAULT_TARGET_POWER,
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
    4: "Signal in higher-order structure (XOR-compatible)",
    5: "Experimenter-selection isolated",
    6: "Event-independent anomaly structure",
    7: "Individual-path signal without inter-egg coordination",
    8: "Apparent signal traced to instrumental confounds",
}

#: Canonical control-id strings used elsewhere in this module. Re-exported
#: for tests that want to assemble synthetic verdict directories without
#: depending on the underlying runner modules.
KNOWN_CONTROL_IDS: Final[frozenset[str]] = frozenset(
    {
        BLOCK_LENGTH_CONTROL_ID,
        POWER_SWEEP_CONTROL_ID,
        PSEUDORANDOM_CONTROL_ID,
        SHUFFLED_EVENT_CONTROL_ID,
        XOR_ABLATION_CONTROL_ID,
        PHASE4_ANOMALY_SCAN_CONTROL_ID,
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
        "c_grid": [float(c) for c in DEFAULT_C_GRID],
        "delta_grid": sorted(float(d) for d in DEFAULT_DELTA_GRID),
        "alpha_type_i": float(DEFAULT_ALPHA_TYPE_I),
        "alpha_rejection": float(DEFAULT_ALPHA_REJECTION),
        "selection_delta_sigma": float(DEFAULT_SELECTION_DELTA_SIGMA),
        "target_power": float(DEFAULT_TARGET_POWER),
        "target_delta_sigma": float(DEFAULT_TARGET_DELTA_SIGMA),
        "monotonic_tolerance": float(DEFAULT_MONOTONIC_TOLERANCE),
        "n_eggs_per_window": int(DEFAULT_N_EGGS_PER_WINDOW),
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
}


#: Reasons each currently-unimplementable §7.4 outcome cannot be
#: evaluated. Recorded explicitly so the aggregator's output is
#: meaningful at the current state of the project; when Phases 4 / 5
#: and the post-hoc diagnostics infrastructure land, the corresponding
#: entries are removed and these outcomes become evaluable through the
#: normal gate logic.
_NOT_YET_IMPLEMENTABLE_OUTCOMES: Final[dict[int, list[str]]] = {
    # 2026-05-16: Outcome 6 (Event-independent anomaly structure)
    # transitioned out of this set when Phase 4 became library-
    # complete (chunks 5b and 6); see
    # ``docs/phase4_diagnostics.md`` chunk-6 follow-up. Outcome 1
    # remains because it still depends on Phase 5; its reason list
    # lost the Phase 4 line on the same date.
    1: ["Phase 5 (network correlation) not yet implemented"],
    7: ["Phase 5 (network correlation) not yet implemented"],
    8: ["Post-hoc Phase 6 instrumental-confound diagnostics not yet implemented"],
}


#: Outcomes whose preconditions per §7.4 require each calibration
#: gate. Ordered identically to the named outcomes in
#: ``docs/pre_registration.md`` §7.4. Outcomes preempted by
#: :data:`_NOT_YET_IMPLEMENTABLE_OUTCOMES` are deliberately omitted from
#: the dependency lists below; once those phases land, they slot in
#: here without restructuring the table.
_OUTCOMES_DEPENDING_ON: Final[dict[str, frozenset[int]]] = {
    # Per spec: §6.8.1 failure (Type-I calibration uncertain) demotes
    # outcomes that rely on Test A *rejection* claims.
    PSEUDORANDOM_CONTROL_ID: frozenset({1, 3, 4, 5, 7}),
    # Per spec: §6.8.2 failure (matching procedure may introduce
    # spurious signal) demotes the same rejection-side outcomes.
    SHUFFLED_EVENT_CONTROL_ID: frozenset({1, 3, 4, 5, 7}),
    # Per spec: §6.8.3 failure (Test A power may be inadequate)
    # demotes the positive-detection outcomes.
    POWER_SWEEP_CONTROL_ID + ".synthetic_injection": frozenset({1, 4, 5}),
    # Per spec: §6.8.4 failure (level-decomposition interpretation
    # invalid) specifically demotes the XOR-compatible outcome that
    # §7.6 licenses.
    XOR_ABLATION_CONTROL_ID: frozenset({4}),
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
    for control_id in (SHUFFLED_EVENT_CONTROL_ID, PHASE4_ANOMALY_SCAN_CONTROL_ID):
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
      contingency. The §9.3 block length is at or beyond the
      23-hour cap, so the bootstrap p-value is reported as
      descriptive only and Phase 4 cannot lock.
    - ``not_enriched_low_precision`` → ``WARNING``: the bootstrap
      rejected the null but the precision multiplier sits below
      the §6.6 10× practical-significance bar.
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
                f"'descriptive_only' (§10 contingency — block length at "
                f"or beyond §9.3 cap; bootstrap p reported descriptively only)"
            ],
            [],
        )
    if zone == "not_enriched_low_precision":
        return (
            [],
            [
                f"{PHASE4_ANOMALY_SCAN_CONTROL_ID} verdict_zone="
                f"'not_enriched_low_precision' (bootstrap rejected null but "
                f"precision multiplier below §6.6 10x practical-significance bar)"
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

    for outcome in range(1, 9):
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
        if envelope is None:
            failures[control_id] = f"{control_id} verdict missing"
        elif not bool(envelope["result"].get("passed")):
            failures[control_id] = f"{control_id} failed (passed=False)"

    power_sweep_envelope = verdicts.get(POWER_SWEEP_CONTROL_ID)
    syn_key = POWER_SWEEP_CONTROL_ID + ".synthetic_injection"
    if power_sweep_envelope is None:
        failures[syn_key] = f"{POWER_SWEEP_CONTROL_ID} verdict missing"
    elif not bool(power_sweep_envelope["result"].get("synthetic_injection_passed")):
        failures[syn_key] = (
            f"{POWER_SWEEP_CONTROL_ID} synthetic_injection_passed=False "
            "(§6.8.3 power criterion not met)"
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
