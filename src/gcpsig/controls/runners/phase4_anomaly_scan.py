r"""Phase 6 sibling runner for the §6.6 anomaly scan (Phase 4 chunk 6).

Wires the Phase 4 library (chunks 1–5b) into a single end-to-end
pipeline producing a verdict file with the established envelope shape
(:mod:`gcpsig.controls.runners._verdict`), the
``synthetic_stand_in`` discipline established by
:func:`gcpsig.controls.runners.run_shuffled_event_control`, and the
twelve-constant ``config_echo`` audit table that the lock-in
aggregator (:func:`gcpsig.controls.runners.aggregate_verdicts`)
consumes.

Pipeline (executed by :func:`run_phase4_anomaly_scan`)
------------------------------------------------------
1. **Validate the archive path and date range.** ``archive_dir``
   must exist; ``start_date < end_date``; both UTC-aware.
2. **Read the §9.3 block-length calibration verdict.** Parse the
   envelope at ``block_length_calibration_path``; refuse if the
   ``control_id`` is wrong, ``result["passed"]`` is False (or the
   verdict missed §9.3's calibration criterion), or the file does
   not exist. Record the §9.3 verdict's ``git_commit``,
   ``timestamp``, and ``synthetic_stand_in`` flag in the chunk-6
   verdict's notes-equivalent provenance dict.
3. **Fit the holdout scorer.**
   (:func:`gcpsig.anomaly.fit_holdout_scorer`)
4. **Run the sliding-window scan.**
   (:func:`gcpsig.anomaly.run_scan`)
5. **Compute the enrichment verdict.** Pass the §9.3-sourced block
   length explicitly to
   :func:`gcpsig.anomaly.compute_enrichment_verdict`; the
   calibration-pending path is unreachable here because step 2
   already validated the verdict.
6. **Pack the result.** :class:`Phase4AnomalyScanResult` carries
   the chunk-5b :class:`EnrichmentVerdict`, the
   ``synthetic_stand_in`` flag, the §9.3 provenance, the
   twelve-constant ``config_echo``, a convenience ``passed``
   boolean (``verdict_zone == "enriched"``), and the severity tier
   for the lock-in aggregator.

Severity tier mapping (per chunk-6 diagnostics)
-----------------------------------------------
- ``enriched`` → no severity (the §6.6 success case).
- ``not_enriched_low_p`` → no severity (clean negative).
- ``not_enriched_low_precision`` → ``WARNING`` (statistically
  detectable but below the pre-reg precision bar).
- ``descriptive_only`` → ``WARNING``: §10's contingency demotes the consumers of the
  enrichment verdict (1, 3, 4, 5, 13); lock-in proceeds (amendment 2026-09-25, fourth
  entry). It was ``BLOCKING``.
- ``calibration_pending`` → ``REFUSAL`` (raised as
  :class:`gcpsig.anomaly.CalibrationPendingError`; never reaches
  this runner — step 2 enforces the §9.3 precondition).

Production-defaults discipline (per ``phase6_diagnostics.md`` 2026-05-14)
------------------------------------------------------------------------
Every runner kwarg has a pre-reg-locked default. Production calls
must pass only ``archive_dir``, the date range, ``events``,
``block_length_calibration_path``, ``holdout_cache_dir``, and
``synthetic_stand_in``. Any other override surfaces in
``config_echo`` and is caught by the lock-in audit's per-control
:data:`gcpsig.controls.runners.PREREGISTERED_DEFAULTS` table.

References
----------
- ``docs/pre_registration.md`` §6.6 (Phase 4 protocol),
  §9.3 (block-length calibration), §10 (calibration-failure
  contingency), Appendix A (the twelve locked constants).
- ``docs/phase4_diagnostics.md`` chunk-6 entry (this runner's
  design notes and the production-scale performance discussion).
- ``docs/phase6_diagnostics.md`` 2026-05-14 entry
  (``synthetic_stand_in`` discipline and lock-in audit).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.runners.block_length import CONTROL_ID as BLOCK_LENGTH_CONTROL_ID

if TYPE_CHECKING:
    # Type-checking-only imports of the chunks 1–5b symbols. These would
    # form a circular import at runtime because ``gcpsig.anomaly.enrichment``
    # imports :func:`gcpsig.controls.runners._verdict.write_verdict`, which
    # triggers the ``gcpsig.controls.runners.__init__`` to run, which
    # eagerly imports this runner — and at that point ``enrichment`` is
    # still mid-load. Runtime imports are deferred to the function bodies
    # below; see the chunk-6 diagnostics' "Circular-import resolution"
    # paragraph for the full trace.
    from collections.abc import Sequence
    from datetime import datetime

    from gcpsig.anomaly.enrichment import EnrichmentVerdict, EventWindow


# Pre-reg-locked defaults, hardcoded here to break the circular import
# trace described in the TYPE_CHECKING block above. Each value's
# canonical source in chunks 1–5b is named in the comment; the
# ``TestPreregConstantsInSync`` test pins each redeclaration against
# its canonical source so drift surfaces as a test failure rather
# than a silent divergence.
_DEFAULT_TOP_K: Final[int] = 500  # gcpsig.anomaly.TOP_K_WINDOWS
_DEFAULT_N_BOOTSTRAP_RESAMPLES: Final[int] = 10_000  # gcpsig.anomaly.N_BOOTSTRAP_RESAMPLES
_DEFAULT_WINDOW_SECONDS: Final[int] = 900  # gcpsig.anomaly.WINDOW_SECONDS
_DEFAULT_STRIDE_SECONDS: Final[int] = 300  # gcpsig.anomaly.STRIDE_SECONDS
_DEFAULT_HOLDOUT_FRACTION: Final[float] = 0.10  # gcpsig.anomaly.HOLDOUT_FRACTION
_DEFAULT_K_NEIGHBORS: Final[int] = 50  # gcpsig.anomaly.K_NEIGHBORS

# Audit-table constants (those not also runner kwargs), hardcoded here
# for the same reason. The numerical values mirror chunks 1–5b's
# locked constants. The ``np.finfo`` call avoids hardcoding a literal
# for the float64 machine epsilon, which is the most fragile of these.
_ZERO_TOLERANCE: Final[float] = 1e-15  # gcpsig.anomaly.ZERO_TOLERANCE
_SUBSPACE_THRESHOLD: Final[float] = 1e-3  # gcpsig.anomaly.SUBSPACE_THRESHOLD
_SVD_RCOND_FACTOR: Final[float] = float(np.finfo(np.float64).eps)  # SVD_RCOND_FACTOR
_BOOTSTRAP_P_THRESHOLD: Final[float] = 0.01  # gcpsig.anomaly.BOOTSTRAP_P_THRESHOLD
_EVENT_ODDS_RATIO_THRESHOLD: Final[float] = 10.0  # EVENT_ODDS_RATIO_THRESHOLD
_BLOCK_LENGTH_CAP_SECONDS: Final[int] = 23 * 3600  # gcpsig.anomaly.BLOCK_LENGTH_CAP_SECONDS

# The severity-tier strings used by the lock-in aggregator
# (:mod:`gcpsig.controls.runners.aggregator`). Hard-coded here rather than
# imported, on the chunk-6 diagnostics' one-directional-dependency rationale
# ("Aggregator integration: severity-tier constants"). Neither module imports
# the other: this said "the aggregator imports this module", which is false
# (review finding C4, 2026-09-25); whether to import it is the reuse lens's.
_SEVERITY_WARNING: Final[str] = "WARNING"

#: Verdict-file control identifier for the Phase 4 anomaly scan.
#:
#: Distinct from the §-prefixed Phase 6 control IDs (``"§6.8.1"``,
#: ``"§9.3"``, …): Phase 4 is the §6.6 protocol, not a §6.8 control,
#: and the unique name keeps the audit table unambiguous.
CONTROL_ID: Final[str] = "phase4_anomaly_scan"

#: Maps a chunk-5b :class:`gcpsig.anomaly.VerdictZone` to the
#: corresponding lock-in aggregator severity tier. ``None`` means
#: "clean — emit no finding"; the ``"calibration_pending"`` zone
#: never appears here because the runner raises before reaching
#: classification.
VERDICT_ZONE_SEVERITY: Final[dict[str, str | None]] = {
    "enriched": None,
    "not_enriched_low_p": None,
    "not_enriched_low_precision": _SEVERITY_WARNING,
    # A demotion, not a block: §10's contingency makes the consumers of the enrichment verdict
    # unreachable as confirmatory outcomes, and lock-in proceeds for Phases 3 and 5 (amendment
    # 2026-09-25, fourth entry). It was BLOCKING, here and in the aggregator (review finding K2).
    "descriptive_only": _SEVERITY_WARNING,
    "calibration_pending": None,  # never reached; recorded for completeness
}


@dataclass(frozen=True)
class Phase4AnomalyScanResult:
    """Output of :func:`run_phase4_anomaly_scan`.

    Designed to flow through :func:`dataclasses.asdict` into the
    verdict envelope's ``result`` field. The composed
    :class:`EnrichmentVerdict` expands recursively; ``config_echo``
    and ``block_length_calibration`` are plain dicts.

    Attributes
    ----------
    enrichment_verdict
        The chunk-5b :class:`EnrichmentVerdict` — observation +
        bootstrap p-value + verdict zone + chunk-5b's own
        ``config_echo``. Reused verbatim, no rewriting.
    synthetic_stand_in
        ``True`` if the runner consumed a synthetic pseudo-archive
        (e.g. :class:`gcpsig.controls.synthetic.PseudoArchiveEmitter`
        output during tests / dry runs); ``False`` if the runner
        consumed the real GCP archive. Production lock-in requires
        this to be ``False``; the lock-in audit refuses to lock
        Phase 4 with ``synthetic_stand_in=True``.
    block_length_calibration
        Provenance dict for the §9.3 block-length calibration the
        runner consumed: ``{control_id, timestamp, git_commit,
        verdict_path, block_length_seconds, autocorrelation_at_block,
        max_lag_evaluated, synthetic_stand_in}``. Recorded so the
        lock-in audit can trace the input chain — chunk 6's output
        is itself a lock-in artefact, and its inputs need to be
        auditable too.
    config_echo
        Twelve-constant audit table plus every consumed runner
        keyword argument and the ``synthetic_stand_in`` flag. The
        lock-in aggregator's
        :data:`gcpsig.controls.runners.PREREGISTERED_DEFAULTS` is
        the cross-check against this echo.
    passed
        ``True`` iff ``enrichment_verdict.verdict_zone == "enriched"``
        — the §6.6 success case. Convenience for callers that only
        need a binary outcome; the zone-level detail is in
        :attr:`enrichment_verdict`.
    severity
        Mapped via :data:`VERDICT_ZONE_SEVERITY`. ``None`` for the
        two clean zones (``enriched`` and ``not_enriched_low_p``);
        ``"WARNING"`` for ``not_enriched_low_precision`` and for
        ``descriptive_only`` (a demotion since 2026-09-25). Recorded for the
        lock-in audit's severity-tagging step.
    """

    enrichment_verdict: EnrichmentVerdict
    synthetic_stand_in: bool
    block_length_calibration: dict[str, Any] = field(default_factory=dict)
    config_echo: dict[str, Any] = field(default_factory=dict)
    passed: bool = False
    severity: str | None = None


def run_phase4_anomaly_scan(
    *,
    archive_dir: Path | str,
    start_date: datetime,
    end_date: datetime,
    events: Sequence[EventWindow],
    block_length_calibration_path: Path | str,
    holdout_cache_dir: Path | str,
    synthetic_stand_in: bool,
    top_k: int = _DEFAULT_TOP_K,
    n_bootstrap_resamples: int = _DEFAULT_N_BOOTSTRAP_RESAMPLES,
    window_seconds: int = _DEFAULT_WINDOW_SECONDS,
    stride_seconds: int = _DEFAULT_STRIDE_SECONDS,
    holdout_fraction: float = _DEFAULT_HOLDOUT_FRACTION,
    k_neighbors: int = _DEFAULT_K_NEIGHBORS,
    seed: int = RNG_SEED,
) -> Phase4AnomalyScanResult:
    r"""Run the Phase 4 anomaly-scan pipeline end-to-end and produce a verdict.

    See the module docstring for the full pipeline description and
    severity-tier mapping. ``synthetic_stand_in`` is the only kwarg
    without a default: production calls must pass ``False``; tests /
    dry runs pass ``True``. The lock-in audit refuses to lock until
    a Phase 4 verdict with ``synthetic_stand_in=False`` exists.

    Parameters
    ----------
    archive_dir
        Directory containing the ``{YYYY}.parquet`` files (real
        cleaned archive or synthetic pseudo-archive).
    start_date, end_date
        UTC-aware datetimes bounding the scan. Half-open
        ``[start_date, end_date)``.
    events
        Sequence of :class:`EventWindow`. Use
        :func:`gcpsig.anomaly.from_event_registry` to build this
        from a loaded registry, or write a caller-supplied adapter.
    block_length_calibration_path
        Path to the §9.3 verdict file (control_id ``"§9.3"``,
        produced by :func:`gcpsig.controls.runners.calibrate_block_length`).
        The runner reads ``result.block_length_seconds`` and
        records the verdict's git_commit / timestamp /
        synthetic_stand_in flag in the provenance dict.
    holdout_cache_dir
        Directory for the chunk-3 holdout-cache. Created if
        absent. Production runs commit the cache alongside the
        verdict so the holdout draw is byte-reproducible.
    synthetic_stand_in
        ``True`` for synthetic / dry-run; ``False`` for the real
        archive. **Required**, no default — explicit at the call site.
    top_k, n_bootstrap_resamples, window_seconds, stride_seconds,
    holdout_fraction, k_neighbors, seed
        Pre-reg defaults; production calls don't override these.
        Any override surfaces in ``config_echo`` and the lock-in
        audit catches it.

    Returns
    -------
    Phase4AnomalyScanResult

    Raises
    ------
    FileNotFoundError
        If ``archive_dir`` does not exist.
    CalibrationPendingError
        If ``block_length_calibration_path`` does not exist, has
        the wrong ``control_id``, is malformed, or carries
        ``passed=False``.
    ValueError
        If the date range is empty / inverted, or any kwarg violates
        chunk-1–5b's validation.
    """
    # Runtime imports of the chunks 1–5b symbols. See the TYPE_CHECKING
    # block at module top for the circular-import rationale.
    from gcpsig.anomaly.enrichment import compute_enrichment_verdict
    from gcpsig.anomaly.scan import fit_holdout_scorer, run_scan

    archive_path = Path(archive_dir)
    if not archive_path.is_dir():
        raise FileNotFoundError(
            f"archive_dir does not exist: {archive_path}; pass a path to "
            f"a directory containing {{YYYY}}.parquet files"
        )

    block_length_seconds, calibration_provenance = _load_block_length_calibration(
        Path(block_length_calibration_path)
    )

    # Pipeline: fit holdout scorer → run scan → compute enrichment verdict.
    fit = fit_holdout_scorer(
        archive_path,
        start_date,
        end_date,
        holdout_cache_dir=holdout_cache_dir,
        seed=seed,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
    )
    scan = run_scan(
        archive_path,
        start_date,
        end_date,
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
    )
    enrichment_verdict = compute_enrichment_verdict(
        scan.scores,
        events,
        block_length_seconds=block_length_seconds,
        top_k=top_k,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        n_resamples=n_bootstrap_resamples,
        seed=seed,
    )

    config_echo = _build_config_echo(
        archive_dir=str(archive_path),
        start_date=start_date,
        end_date=end_date,
        synthetic_stand_in=synthetic_stand_in,
        block_length_calibration_path=str(Path(block_length_calibration_path)),
        block_length_seconds=block_length_seconds,
        top_k=top_k,
        n_bootstrap_resamples=n_bootstrap_resamples,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
        seed=seed,
        holdout_size=len(fit.holdout_window_starts),
        n_scored=len(scan.scores),
        n_skipped=scan.n_skipped_windows,
    )

    zone = enrichment_verdict.verdict_zone
    severity = VERDICT_ZONE_SEVERITY.get(zone)
    passed = zone == "enriched"

    return Phase4AnomalyScanResult(
        enrichment_verdict=enrichment_verdict,
        synthetic_stand_in=synthetic_stand_in,
        block_length_calibration=calibration_provenance,
        config_echo=config_echo,
        passed=passed,
        severity=severity,
    )


def write_phase4_anomaly_scan_verdict(
    result: Phase4AnomalyScanResult,
    path: Path | str,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    timestamp: datetime | None = None,
    git_commit: str | None = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    r"""Write a :class:`Phase4AnomalyScanResult` to disk via the Phase 6 envelope.

    Thin wrapper around
    :func:`gcpsig.controls.runners._verdict.write_verdict` with
    ``control_id = :data:`CONTROL_ID`` (= ``"phase4_anomaly_scan"``).
    Mirrors :func:`gcpsig.anomaly.write_enrichment_verdict` and the
    §6.8 / §9.3 verdict writers.

    Parameters
    ----------
    result
        :class:`Phase4AnomalyScanResult` from
        :func:`run_phase4_anomaly_scan`.
    path
        Destination file path; parent directory must exist.
    allow_overwrite
        Forwarded to :func:`write_verdict`. Refuses to overwrite
        unless ``True``. Production runs against the real archive
        should leave this at ``False`` so the verdict file's git
        diff is a deliberate operator action.
    notes
        Free-text human-readable context recorded verbatim in the
        envelope.
    timestamp, git_commit, repo_root
        Test injection hooks forwarded to :func:`write_verdict`.

    Returns
    -------
    VerdictPayload
        The on-disk envelope (also returned so the caller can log
        it without re-reading).
    """
    return write_verdict(
        result,
        Path(path),
        control_id=CONTROL_ID,
        notes=notes,
        allow_overwrite=allow_overwrite,
        git_commit=git_commit,
        timestamp=timestamp,
        repo_root=repo_root,
    )


def _load_block_length_calibration(
    path: Path,
) -> tuple[int, dict[str, Any]]:
    """Read the §9.3 verdict envelope and extract ``block_length_seconds`` + provenance.

    Strictly enforces:

    1. The file exists at ``path``.
    2. The envelope has ``control_id == BLOCK_LENGTH_CONTROL_ID`` (= ``"§9.3"``).
    3. ``result.passed`` is truthy (the §9.3 calibration succeeded
       inside the 24-hour cap; per pre-reg §10, a capped result
       means the §9.3 contingency triggers and Phase 4 cannot lock
       in production).

    Runtime imports the :class:`gcpsig.anomaly.CalibrationPendingError`
    inside the function to keep the module-level import graph free
    of the back-reference into ``gcpsig.anomaly`` (see TYPE_CHECKING
    block at module top).

    Raises :class:`CalibrationPendingError` on any failure, with a
    message pointing the operator at the §9.3 runner. The chunk-6
    runner's input chain is the lock-in artefact's audit trail, so
    the validation here is intentionally stricter than chunk-5b's
    raw-integer block-length path.
    """
    from gcpsig.anomaly.enrichment import CalibrationPendingError

    if not path.is_file():
        raise CalibrationPendingError(
            f"§9.3 block-length calibration verdict not found at {path}; "
            "run gcpsig.controls.runners.calibrate_block_length on the "
            "tuning-set scan output and commit the verdict before invoking "
            "the Phase 4 anomaly-scan runner in production."
        )
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CalibrationPendingError(
            f"§9.3 block-length calibration verdict at {path} is not valid JSON ({exc})"
        ) from exc
    if not isinstance(envelope, dict):
        raise CalibrationPendingError(
            f"§9.3 verdict at {path} is not a JSON object (got {type(envelope).__name__})"
        )
    actual_control_id = envelope.get("control_id")
    if actual_control_id != BLOCK_LENGTH_CONTROL_ID:
        raise CalibrationPendingError(
            f"§9.3 verdict at {path} has control_id={actual_control_id!r}, "
            f"expected {BLOCK_LENGTH_CONTROL_ID!r}. Pass the path to a "
            "calibrate_block_length verdict, not another runner's output."
        )
    result = envelope.get("result")
    if not isinstance(result, dict):
        raise CalibrationPendingError(
            f"§9.3 verdict at {path} has malformed 'result' field "
            f"(got {type(result).__name__}); cannot extract block_length_seconds."
        )
    passed = result.get("passed")
    if not bool(passed):
        raise CalibrationPendingError(
            f"§9.3 verdict at {path} has passed={passed!r}; per pre-reg §10 "
            "a failed §9.3 calibration triggers the 'Phase 4 block bootstrap "
            "fails calibration' contingency and Phase 4 cannot lock in "
            "production. Re-run the §9.3 calibration on the tuning set or "
            "amend the protocol per docs/amendments.md before continuing."
        )
    block_length_seconds = result.get("block_length_seconds")
    if not isinstance(block_length_seconds, int) or block_length_seconds <= 0:
        raise CalibrationPendingError(
            f"§9.3 verdict at {path} has block_length_seconds={block_length_seconds!r}; "
            "expected a positive integer."
        )
    provenance: dict[str, Any] = {
        "control_id": envelope["control_id"],
        "timestamp": envelope.get("timestamp"),
        "git_commit": envelope.get("git_commit"),
        "verdict_path": str(path),
        "block_length_seconds": int(block_length_seconds),
        "autocorrelation_at_block": result.get("autocorrelation_at_block"),
        "max_lag_evaluated": result.get("max_lag_evaluated"),
        "series_length": result.get("series_length"),
        "passed": True,
    }
    return int(block_length_seconds), provenance


def _build_config_echo(
    *,
    archive_dir: str,
    start_date: datetime,
    end_date: datetime,
    synthetic_stand_in: bool,
    block_length_calibration_path: str,
    block_length_seconds: int,
    top_k: int,
    n_bootstrap_resamples: int,
    window_seconds: int,
    stride_seconds: int,
    holdout_fraction: float,
    k_neighbors: int,
    seed: int,
    holdout_size: int,
    n_scored: int,
    n_skipped: int,
) -> dict[str, Any]:
    """Assemble the runner's ``config_echo`` dict.

    Includes the twelve pre-reg-locked constants from chunks 1–5b
    (the audit table), every runner kwarg the call consumed, and
    summary counts from the pipeline (holdout size, scored window
    count, skipped count). The lock-in aggregator's
    :data:`PREREGISTERED_DEFAULTS` cross-checks the constant rows.
    """
    return {
        # Inputs and execution metadata.
        "archive_dir": archive_dir,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "synthetic_stand_in": bool(synthetic_stand_in),
        "block_length_calibration_path": block_length_calibration_path,
        "block_length_seconds": int(block_length_seconds),
        "seed": int(seed),
        # Pipeline summary counts.
        "holdout_size": int(holdout_size),
        "n_scored": int(n_scored),
        "n_skipped": int(n_skipped),
        # Twelve-constant audit table (chunks 1–5b, in audit order).
        "zero_tolerance": float(_ZERO_TOLERANCE),
        "subspace_threshold": float(_SUBSPACE_THRESHOLD),
        "svd_rcond_factor": float(_SVD_RCOND_FACTOR),
        "k_neighbors": int(k_neighbors),  # K_NEIGHBORS default
        "window_seconds": int(window_seconds),  # WINDOW_SECONDS default
        "stride_seconds": int(stride_seconds),  # STRIDE_SECONDS default
        "holdout_fraction": float(holdout_fraction),  # HOLDOUT_FRACTION default
        "top_k": int(top_k),  # TOP_K_WINDOWS default
        "n_bootstrap_resamples": int(n_bootstrap_resamples),  # N_BOOTSTRAP_RESAMPLES default
        "bootstrap_p_threshold": float(_BOOTSTRAP_P_THRESHOLD),
        "event_odds_ratio_threshold": float(_EVENT_ODDS_RATIO_THRESHOLD),
        "block_length_cap_seconds": int(_BLOCK_LENGTH_CAP_SECONDS),
    }
