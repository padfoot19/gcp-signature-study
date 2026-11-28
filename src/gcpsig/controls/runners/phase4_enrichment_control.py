r"""§6.8.5 Phase-4 enrichment control, for the §6.6 event-aggregated test.

Re-specified for the aggregate test (amendment 2026-09-25, fifth entry) and split by the
2026-09-26 entry, because a replicate of the whole main set through the real scan costs about 560
core-hours and (a) needs 9,900 (``docs/phase4_diagnostics.md`` 2026-09-26, third entry, which
corrected the 24–58 the split was first argued on). The control has three parts.

**(a) Null path (Type-I)** — all against the registered calendar's headline events:

- **(a-i) null substrate** and **(a-ii) seven structured models**: score-level fields on the scan's
  exact geometry (:mod:`gcpsig.controls.phase4_fields`) pushed through the production aggregate,
  9,900 replicates each. An arm fails when its count of p < 0.01 is significant under a one-sided
  exact binomial at a per-arm size of 0.005 / 8, so the eight arms' family-wise size is 0.005, as
  (a-iii)'s is over its seven (amendment 2026-10-02). :func:`phase4_type_i_block` computes a
  replicate block's p-values so an Atlas array can share the work; :func:`type_i_arm` reads an
  arm's p-values.
- **(a-iii) kNN cross-check**: every structured model read on 1,000 kNN archives, failing at 22
  or more headline rejections (:func:`knn_crosscheck`). The archives are produced outside this
  module.
- **(a-iv) scan fidelity**: three synthetic-null replicates of the whole main set through the real scan,
  whose pooled day-lag Box–Pierce Q must lie below 38.94 (:func:`scan_fidelity`).

**(b) Positive control**, a reported finding: effects planted in score units at event windows
(across each run, and in its central window) against the same effect at event-independent times and
at event-independent times keeping each event's time of day; scan-recall equality comes from a real
scan replicate (:class:`ScanRecall`). :func:`phase4_positive_block` computes a block.

**(c) Diurnality**, reported: the 24-h autocorrelation of a real scan replicate's normal scores
(:func:`diurnality_from_field`).

:func:`compose_phase4_enrichment_control` assembles the verdict the lock-in aggregator reads:
``type_i.passed``, ``positive.discrimination_passed`` and the echo's seed, α, replicate count and
``synthetic_stand_in``. A part that has not run leaves its verdict ``None`` — "not recorded", which
the gate demotes exactly as it demotes a failure. If the missing part is a real-scan one (every kNN
check, the scan fidelity, scan recall or (c)), it also marks the verdict a synthetic stand-in, which
the gate refuses. A failed part makes (a) ``False`` whatever else is missing. Composition refuses an
arm read at another α or size, and a fidelity check against another band, so the verdict's echo and
criterion describe what was read.
:func:`run_phase4_enrichment_control` runs the score-level parts in one process, for tests and small
grids.

References
----------
- ``docs/pre_registration.md`` §6.8 item 5 as amended 2026-09-26, 2026-09-28 (fifth entry) and
  2026-10-02; §6.6; §10.
- ``docs/amendments.md`` 2026-07-08, 2026-09-25 (fifth entry), 2026-09-26, 2026-09-28 (fifth
  entry: the recall plant and its clustered equality), 2026-10-02 ((a)'s exact binomial).
- ``docs/phase4_diagnostics.md`` 2026-09-20 (the placements and the kNN archives), 2026-09-26 (the
  split, the fidelity band; third entry, the cost), 2026-09-28 (second entry, the clustered SE),
  2026-10-02 ((a)'s pass rule).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    STRUCTURE_MAX_LAG_DAYS,
    STRUCTURE_Q_BAND,
    AggregateScoreField,
    EventWindow,
    aggregate_enrichment,
    aggregate_event_arms,
    box_pierce,
    build_aggregate_score_field,
    central_grid_position,
    daily_means,
    empty_days,
    median_second_window,
)
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls.calibration_utils import (
    MONOTONE_TOLERANCE,
    ks_uniformity_test,
    replicates_for_cut,
    replicates_for_step_allowance,
    validate_p_values,
)
from gcpsig.controls.phase4_fields import (
    STRUCTURED_MODELS,
    WINDOWS_PER_DAY,
    ControlGrid,
    StructureModel,
    StructureResponse,
    null_substrate_scores,
    production_keep_mask,
    score_frame,
    structure_covariates,
    structured_scores,
)
from gcpsig.controls.phase4_knn_archives import KNN_STREAMS, RESPONSE_STREAMS
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict

F64 = npt.NDArray[np.float64]

__all__ = [
    "CONTROL_ID",
    "DiurnalityResult",
    "KnnCrossCheck",
    "Phase4EnrichmentControlResult",
    "PositiveControlResult",
    "ScanFidelity",
    "ScanRecall",
    "TypeIArm",
    "TypeIResult",
    "binomial_fail_at",
    "commit_failures",
    "compose_phase4_enrichment_control",
    "diurnality_from_field",
    "events_digest",
    "knn_crosscheck",
    "main_set_events",
    "phase4_positive_block",
    "phase4_type_i_block",
    "present_parts",
    "recall_placements",
    "run_phase4_enrichment_control",
    "scan_fidelity",
    "type_i_arm",
    "write_phase4_enrichment_control_verdict",
]

#: Control identifier recorded in verdict files and read by the lock-in aggregator.
CONTROL_ID: Final[str] = "phase4_enrichment_control"

#: The Type-I nominal level: the §6.6 decision threshold, read from its one source.
_ALPHA_TYPE_I: Final[float] = AGGREGATE_P_THRESHOLD

#: (a-i) and each (a-ii) model: the resolution rule's floor for a rate against 0.01 (9,900).
TYPE_I_REPLICATES: Final[int] = replicates_for_cut(AGGREGATE_P_THRESHOLD)
#: (a-i) and the seven (a-ii) models are eight arms. Each fails when its count of p < 0.01 is
#: significant under a one-sided exact binomial at ``TYPE_I_FAMILY_SIZE / TYPE_I_ARMS``, so a
#: calibrated control fails (a-i)/(a-ii) with probability at most 0.005, the family-wise size (a-iii)
#: holds over its seven models (amendment 2026-10-02). (a) as a whole, with (a-iii) and (a-iv), fails
#: a calibrated control with probability about 0.010-0.011 under the adopted week-shift test, nearly
#: all of it (a-iv)'s 0.010; it was about 0.017 under the whole-day test it replaced (review, chunk 6,
#: C3; recomputed at the week lattice's size by the scripts/ round, lens 6, F4).
TYPE_I_ARMS: Final[int] = 1 + len(STRUCTURED_MODELS)
TYPE_I_FAMILY_SIZE: Final[float] = 0.005
TYPE_I_ARM_SIZE: Final[float] = TYPE_I_FAMILY_SIZE / TYPE_I_ARMS
#: (a-iii): kNN archives per structured model. The headline rejections at which a model fails,
#: :data:`KNN_CROSSCHECK_FAIL_AT`, is derived below from (a)'s binomial rule.
KNN_CROSSCHECK_REPLICATES: Final[int] = 1_000
#: (a-iv): real-scan replicates, the day lags read, and the pooled and single-replicate 99th
#: percentiles of Q on (a-i)'s field (``docs/phase4_diagnostics.md`` 2026-09-26). The single band is
#: read by the main-set clone's run after K (:func:`gcpsig.controls.phase4_run.compose_clone_run`).
FIDELITY_REPLICATES: Final[int] = 3
FIDELITY_MAX_LAG_DAYS: Final[int] = STRUCTURE_MAX_LAG_DAYS
FIDELITY_BAND: Final[float] = 38.94
FIDELITY_SINGLE_BAND: Final[float] = STRUCTURE_Q_BAND
#: (b)'s reading of a null placement, and scan recall's equality: each within this many standard
#: errors (amendments 2026-09-26, 2026-09-28 fifth entry). Named so the verdict's criterion text
#: follows the rule it describes (review, chunk 6, R5).
NULL_RATE_SE_MULTIPLE: Final[float] = 3.0
RECALL_SE_MULTIPLE: Final[float] = 3.0
#: (b): replicates per curve point, the power-curve floor (800), and the detection target.
POSITIVE_REPLICATES: Final[int] = replicates_for_step_allowance(MONOTONE_TOLERANCE)
TARGET_POWER: Final[float] = 0.80
#: (b)'s magnitude grids, in score-SD units, spanning null to saturation on the registered calendar.
#: An effect over every window of a run of n windows moves its z by about δ·n/√(3n). On the pinned
#: calendar's 411 headline events (median 74 windows, mean 144; the calendar of 2026-10-10, on
#: which the grids were set, 429 events since amendment 2026-11-15) T moves by about 120δ, so the run
#: grid's steps shift T by about 1.2, 2.4, 4.8 and 9.6: its rise is resolved between 0.01 and 0.04,
#: and 0.08 sits at saturation. An effect in the central window alone is diluted by the whole run's
#: standard deviation — T moves by about 1.6·g for the same events, g the planted window's
#: normal-score shift, which saturates near +4 — so its grid runs to saturation. Under the adopted
#: min-p its curve saturates sooner, at the first step above null (``docs/phase4_diagnostics.md``
#: 2026-10-16). (This read 58δ and
#: 2.4·g, for "409 events of ~24 windows", which the calendar does not have; review, chunk 6, C6.
#: Then 410 events, mean 177, 124δ and 1.7·g, the calendar before its 2026-10-10 re-registration;
#: the central figure is 1.64·g on both: the scripts/ round, lens 8, L7.) Whether it reaches
#: the target on long events is the reported finding the placement exists to show
#: (``docs/phase4_diagnostics.md`` 2026-09-20: the `full` rule's power depends on the placement).
RUN_MAGNITUDES: Final[tuple[float, ...]] = (0.0, 0.01, 0.02, 0.04, 0.08)
CENTRAL_MAGNITUDES: Final[tuple[float, ...]] = (0.0, 0.5, 1.0, 2.0, 4.0)

#: The streams the §6.6 design measurements read for their null and structured arms
#: (``docs/phase4_diagnostics.md``): the weekday profiles and their visibility in Q (2026-10-07,
#: second entry), M2 and M2b (2026-10-08, both entries), M4 and the build's conformance with it
#: (2026-10-09, both entries), all through ``scripts/study1_phase4_combined_design.py`` or the
#: weekday scripts. They were (a-i)'s and (a-ii)'s until 2026-10-21, so the gate's replicate r was
#: the field the adopted design was chosen on: the gate re-read its selection data, at p-value
#: correlations of 0.976-0.991 per arm (the ``scripts/`` round, lens 1, K1). A control that gates a
#: design chosen on its streams draws fresh ones, and a design measurement shares a control's
#: streams only to reproduce its records (§11, amendment 2026-10-21).
DESIGN_MEASUREMENT_STREAMS: Final[dict[str, int]] = {
    "null_substrate": 1,
    **{m.label: 10 + i for i, m in enumerate(STRUCTURED_MODELS)},
}

#: Random streams: replicate r of stream s draws from ``default_rng([seed, s, r])``; (b)'s
#: score-level blocks add the magnitude, ``default_rng([seed, s, round(magnitude·1e6), r])``.
#: (a-i)'s and (a-ii)'s are fresh as of amendment 2026-10-21, fixed before any replicate was drawn
#: from them; no measurement read them before.
_STREAMS: Final[dict[str, int]] = {
    "null_substrate": 101,
    **{m.label: 110 + i for i, m in enumerate(STRUCTURED_MODELS)},
    "aligned_run": 30,
    "aligned_central": 31,
    "independent_run": 32,
    "tod_matched": 33,
    "recall": 34,
}
PLACEMENTS: Final[tuple[str, ...]] = (
    "aligned_run",
    "aligned_central",
    "independent_run",
    "tod_matched",
)
#: (a-i)'s and (a-ii)'s streams, by arm: every Type-I task record states its own, each arm carries
#: it (:attr:`TypeIArm.stream`), the verdict echoes the arms' streams, and the lock-in gate reads the
#: echo against this table, so a verdict whose arms drew the design measurements' streams, or do not
#: say which, is refused (amendment 2026-10-21).
TYPE_I_STREAMS: Final[dict[str, int]] = {
    label: _STREAMS[label] for label in ("null_substrate", *(m.label for m in STRUCTURED_MODELS))
}
#: The other parts' streams, which the verdict echoes and the lock-in gate audits as it does the
#: Type-I arms' (§11, amendment 2026-10-21): (b)'s placements, the recall plant's positions, and the
#: real-scan replicates' archives, beside the kNN and response archives'
#: (:data:`~gcpsig.controls.phase4_knn_archives.KNN_STREAMS`, ``RESPONSE_STREAMS``). Until
#: 2026-10-30 only the Type-I arms' were echoed (the ``controls/`` round, chunk 2, lens 1, K2). Each
#: is unchanged since it was introduced, on 2026-09-26 and the recall plant's on 2026-09-28.
POSITIVE_STREAMS: Final[dict[str, int]] = {p: _STREAMS[p] for p in PLACEMENTS}
RECALL_PLANT_STREAM: Final[int] = _STREAMS["recall"]
SCAN_ARCHIVE_STREAM: Final[int] = 70
_MODELS_BY_LABEL: Final[dict[str, StructureModel]] = {m.label: m for m in STRUCTURED_MODELS}


def events_digest(events: Sequence[EventWindow]) -> str:
    """Return the sha256 of the event windows in the order given, as a record carries it.

    The calendar's identity: every stage-1 record carries it as ``events_sha256``, and a composed
    verdict as ``calendar_sha256``, which the lock-in gate checks against the registered calendar
    (amendment 2026-10-02, third entry). Moved here from ``phase4_control_run``.
    """
    rows = [[e.event_id, e.start.isoformat(), e.end.isoformat()] for e in events]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _rng(seed: int, stream: str, replicate: int) -> np.random.Generator:
    return np.random.default_rng([seed, _STREAMS[stream], replicate])


def _headline(events: Sequence[EventWindow]) -> tuple[EventWindow, ...]:
    headline = aggregate_event_arms(events).headline
    if not headline:
        raise ValueError("the headline set is empty: every event touches 29 December - 4 January")
    return headline


def _headline_p(grid: ControlGrid, scores: F64, keep: npt.NDArray[np.bool_], events: Any) -> float:
    field_ = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    return float(aggregate_enrichment(field_, events).p_value)


def _null_rate_tolerance(alpha: float, n_reps: int) -> float:
    """(b)'s reading of a null placement's rejection rate: ``alpha + 3 SE``, reported only.

    A Wald rule, so its size is not the 0.00135 "3 SE" names: at 800 replicates and α = 0.01 it
    fails at 17 rejections, an exact size of 0.0035 per placement and 0.0071 over the two null
    placements (an exact one-sided binomial at 0.00135 would fail at 19). Disclosed, and kept by the
    owner's choice (amendment 2026-10-02, fifth entry): (b) gates nothing. (a) no longer reads this:
    its arms take a one-sided exact binomial (:func:`binomial_fail_at`, amendment 2026-10-02).
    """
    return alpha + NULL_RATE_SE_MULTIPLE * math.sqrt(alpha * (1.0 - alpha) / max(1, n_reps))


def binomial_fail_at(n_reps: int, alpha: float, size: float) -> int:
    """Return the smallest ``c`` with ``P(X >= c) <= size`` for ``X ~ Binomial(n_reps, alpha)``.

    A one-sided exact binomial test at ``size`` rejects a count of ``c`` or more. On the domain
    below it always exists: ``P(X >= n_reps + 1) = 0``, so an arm too small for any count to be
    significant reads ``n_reps + 1`` and cannot fail.

    Raises
    ------
    ValueError
        Unless ``n_reps >= 1`` and ``alpha`` and ``size`` lie strictly inside (0, 1). Outside it the
        search returned 1, the strictest count, for a NaN or negative size, and 678 at 9,900 for a
        size of 0, where the tail underflows (review, chunk 6, I6).

    References
    ----------
    - The one-sided exact binomial test (``scipy.stats.binom.sf``, the tail ``scipy.stats.binomtest``
      reports with ``alternative="greater"``), as §6.8.1/§6.8.2's rate conjunct and (a-iii) use it.
    """
    if n_reps < 1 or not 0.0 < alpha < 1.0 or not 0.0 < size < 1.0:
        raise ValueError(
            f"binomial_fail_at needs n_reps >= 1 and alpha, size in (0, 1); got {n_reps}, "
            f"{alpha}, {size}"
        )
    tail = stats.binom.sf(np.arange(n_reps + 1), n_reps, alpha)  # tail[k] = P(X >= k + 1)
    return int(np.argmax(tail <= size)) + 1


#: (a-iii)'s fail-at: (a)'s binomial rule at 1,000 archives and the size (a-iii) holds per model,
#: 0.005 over the seven — 22 at the registered values, the 22 amendment 2026-09-26 registers. It
#: was a literal beside an arm rule that derives: a §6.6 threshold amendment to 0.02 moved the
#: arms and left 22 where the rule gives 36, failing a calibrated kNN check with probability 0.95
#: over the seven models (review, chunk 6, R3).
KNN_CROSSCHECK_FAIL_AT: Final[int] = binomial_fail_at(
    KNN_CROSSCHECK_REPLICATES, _ALPHA_TYPE_I, TYPE_I_FAMILY_SIZE / len(STRUCTURED_MODELS)
)

#: Phase 4's registered calendar (amendment 2026-10-02, third entry; re-registered 2026-10-10,
#: second entry, and 2026-11-15): :func:`events_digest` of the 465 accepted main-set events of the
#: 2026-09-26 registry snapshot, on the main set 2000–2015, read with the window repairs of
#: 2026-10-08 (sixth and seventh entries: #72 added, #223 and #274 reshaped, #96 re-dated) and the
#: dates of 2026-11-13 (fourth entry: #350 and #488 re-dated, #392 repaired). It was
#: ``e34d7c83…`` (444), then ``11fe5e93…`` (445, on 2000–2014). One owner, beside the digest:
#: the lock-in gate checks a §6.8.5 verdict against it, and the driver's calendar loader refuses a
#: file whose events are not it (review, chunk 6, R1).
PHASE4_CALENDAR_SHA256: Final[str] = (
    "7710f01b8b9d95c5a416c96f7ac73944084be1a19ebae3b921565f1016701feb"
)

#: The three main-set events the same snapshot's Include column rejects — #66, #81 and #116
#: (amendment 2026-09-26, second entry) — as :func:`events_digest` of their windows: sensitivity
#: arm (iii) reads them. A real run passing none of them reported arm (iii) as a copy of the
#: headline (amendment 2026-10-02, seventh entry; review, chunk 6, round 8, LB1).
PHASE4_REJECTED_SHA256: Final[str] = (
    "ffef930b90fae78d6396c0139b2d37679e8a96ba92aa20d8b0096ebc47ad4680"
)


def main_set_events(windows: Sequence[EventWindow]) -> list[EventWindow]:
    """Return the windows of the events wholly inside the main set (§4.3), grouped by event.

    An event is in the main set iff every one of its windows lies within the main set's span,
    ``[first day 00:00 UTC, last day + 1 00:00 UTC)``; an event straddling either end is out.
    Windows come out grouped by event, events in first-appearance order: the order the calendar
    file was written in, whose bytes :data:`MAIN_SET_CALENDAR_SHA256` pins. It lived only as a private
    function of the calendar builder, while the runner documented a recipe without it (review,
    chunk 6, R1).
    """
    start = pd.Timestamp(MAIN_SET[0].isoformat(), tz="UTC")
    end = pd.Timestamp(MAIN_SET[1].isoformat(), tz="UTC") + pd.Timedelta(days=1)
    by_id: dict[int, list[EventWindow]] = {}
    for w in windows:
        by_id.setdefault(w.event_id, []).append(w)
    return [
        w for ws in by_id.values() if all(start <= w.start and w.end <= end for w in ws) for w in ws
    ]


# ------------------------------------------------------------------------------------ (a-i/ii)


@dataclass(frozen=True)
class TypeIArm:
    """One score-level Type-I arm: (a-i), or one (a-ii) model.

    Attributes
    ----------
    label
        ``"null_substrate"`` or the structured model's label.
    n_reps, n_rejected
        Replicates read, and those whose headline p fell below ``alpha``.
    rate
        ``n_rejected / n_reps``.
    size
        The arm's one-sided binomial size, :data:`TYPE_I_ARM_SIZE`.
    fail_at
        The count at which the arm fails: :func:`binomial_fail_at` at ``n_reps``, ``alpha`` and
        ``size``. At 9,900 replicates it is 133.
    binomial_p
        ``P(X >= n_rejected)`` under ``Binomial(n_reps, alpha)``, reported.
    ks_p
        K–S p of the p-values against Uniform(0, 1), reported and not gated: the decision reads
        only the 0.01 tail (amendment 2026-10-02). On the whole-day null's 5,479 positions it was
        calibrated, 0.057 at 0.05, and it over-rejects on short grids. The adopted whole-week null
        has 783 positions on the main set (amendment 2026-10-10), where a calibrated arm's K–S
        rejects 0.064–0.072 at 0.05 (``docs/phase4_diagnostics.md`` 2026-10-16).
    passed
        ``n_rejected < fail_at``, equivalently ``binomial_p > size``.
    stream
        The random stream the arm's replicates were drawn from, or ``None`` if the caller did not
        say. The verdict's ``type_i_streams`` echo is built from it, so an arm whose stream is not
        known cannot pass the gate's stream audit (the ``scripts/`` round, lens 3, I3: the echo was
        the constant :data:`TYPE_I_STREAMS`, which the 2026-10-16 arms, re-composed, also stated).
    """

    label: str
    n_reps: int
    n_rejected: int
    rate: float
    size: float
    fail_at: int
    binomial_p: float
    ks_p: float
    alpha: float
    passed: bool
    stream: int | None = None


#: The main-set calendar of the 2026-09-26 snapshot (465 events, 3 Include-rejected), as
#: ``scripts/study1_phase4_control_sizing.py calendar`` writes it on the main set 2000–2015 with the
#: 2026-10-08 window repairs and the 2026-11-13 dates: the file's bytes (amendment 2026-11-15; it
#: was ``0a387eb8…``, 444 events, then ``8eda165f…``, 445 events on 2000–2014). It and the two
#: loaders below lived in :mod:`gcpsig.controls.phase4_control_run`, which still exports them,
#: until 2026-11-28: they moved beside the events' digest so that the §6.6 run reads the pinned
#: calendar without importing a module that reaches the calibration anchor (§7.8-D3).
MAIN_SET_CALENDAR_SHA256: Final[str] = (
    "6fac79fc6905ddc86fc46cc46b1da501b11071826edb7ab3ca9c11bba78fcbb7"
)


def load_main_set_calendar(path: Path) -> list[EventWindow]:
    """Read the main-set calendar's accepted events, refusing any file but the pinned one.

    The file's bytes are pinned (:data:`MAIN_SET_CALENDAR_SHA256`), and its accepted events must be
    Phase 4's registered calendar (``PHASE4_CALENDAR_SHA256``), the digest the lock-in gate checks:
    a one-sided edit of either pin now fails here, at task start, rather than at lock-in after the
    whole control has run (review, controls/runners chunk 6, R1).

    Raises
    ------
    ValueError
        If the file's sha256 is not :data:`MAIN_SET_CALENDAR_SHA256`, or its accepted events'
        digest is not the registered calendar's.
    """
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != MAIN_SET_CALENDAR_SHA256:
        raise ValueError(f"calendar sha256 {sha} is not the pinned {MAIN_SET_CALENDAR_SHA256}")
    events, _rejected = load_calendar(path)
    digest = events_digest(events)
    if digest != PHASE4_CALENDAR_SHA256:
        raise ValueError(
            f"calendar events {digest} are not the registered {PHASE4_CALENDAR_SHA256}"
        )
    return events


def load_calendar(
    path: Path, *, expect_sha: str | None = None
) -> tuple[list[EventWindow], list[EventWindow]]:
    """Read a calendar JSON written by the control's calendar step as ``(events, rejected)``.

    Raises
    ------
    ValueError
        If ``expect_sha`` is given and the calendar's registry snapshot is not it.
    """
    doc = json.loads(path.read_text(encoding="utf-8"))
    if expect_sha is not None and doc.get("registry_html_sha256") != expect_sha:
        raise ValueError("the calendar is not from the pinned registry snapshot")

    def windows(rows: list[list[Any]]) -> list[EventWindow]:
        return [EventWindow(int(i), pd.Timestamp(s), pd.Timestamp(t)) for i, s, t in rows]

    return windows(doc["events"]), windows(doc["rejected"])


def phase4_type_i_block(
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    arm: str,
    first: int,
    count: int,
    response: StructureResponse | None = None,
    seed: int = RNG_SEED,
) -> F64:
    """Headline p-values of replicates ``first .. first + count - 1`` of one (a) arm.

    Replicate r draws the null field, then the production gaps, then (for a structured arm) the
    model's structure, all from ``default_rng([seed, stream(arm), r])`` — so blocks can run in any
    order or process and concatenate to the same arm.

    Parameters
    ----------
    grid
        The archive span: the production grid is the archive's whole days.
    events
        The registered calendar; the headline set is formed here.
    arm
        ``"null_substrate"`` or a label in :data:`STRUCTURED_MODELS`.
    first, count
        The replicate range.
    response
        The kNN score's measured response, required for a structured arm.
    seed
        The project seed.

    Raises
    ------
    ValueError
        For an unknown arm, a structured arm without a response, a negative range, or a headline
        set with no event.
    """
    if arm != "null_substrate" and arm not in _MODELS_BY_LABEL:
        raise ValueError(f"unknown arm {arm!r}")
    model = _MODELS_BY_LABEL.get(arm)
    if model is not None and response is None:
        raise ValueError(f"the structured arm {arm!r} needs the kNN score's measured response")
    if first < 0 or count < 0:
        raise ValueError(f"replicate range must be non-negative; got first={first}, count={count}")
    headline = _headline(events)
    out = np.empty(count)
    for i in range(count):
        rng = _rng(seed, arm, first + i)
        scores = null_substrate_scores(grid.n_windows, rng)
        keep = production_keep_mask(grid.n_windows, rng)
        if model is not None and response is not None:
            scores = structured_scores(scores, structure_covariates(grid, model, rng), response)
        out[i] = _headline_p(grid, scores, keep, headline)
    return out


def type_i_arm(
    label: str,
    p_values: Sequence[float] | F64,
    *,
    alpha: float = _ALPHA_TYPE_I,
    size: float = TYPE_I_ARM_SIZE,
    stream: int | None = None,
) -> TypeIArm:
    """Read one arm's p-values: its rejection count against a one-sided exact binomial at ``size``.

    ``stream`` is the stream the p-values were drawn from, carried into the verdict's echo.

    The rule is amendment 2026-10-02's, the owner's decision on review finding K1. Until then the
    arm passed at a rate within ``alpha + 3 SE``, 0.0130 at 9,900 replicates, which no amendment
    recorded; read literally, "Type-I ≤ 0.01" fails a calibrated control on the eight arms with
    probability 0.987.

    Raises
    ------
    ValueError
        If ``p_values`` is empty, or holds a value no p-value can be (non-finite, outside [0, 1]).
    """
    p = validate_p_values(p_values)
    n_rejected = int((p < alpha).sum())
    fail_at = binomial_fail_at(int(p.size), alpha, size)
    return TypeIArm(
        label=label,
        n_reps=int(p.size),
        n_rejected=n_rejected,
        rate=n_rejected / p.size,
        size=float(size),
        fail_at=fail_at,
        binomial_p=float(stats.binom.sf(n_rejected - 1, p.size, alpha)),
        ks_p=float(ks_uniformity_test(p).p_value),
        alpha=float(alpha),
        passed=n_rejected < fail_at,
        stream=stream,
    )


# ------------------------------------------------------------------------------------- (a-iii)


@dataclass(frozen=True)
class KnnCrossCheck:
    """One structured model's kNN-archive cross-check: fails at ``fail_at`` headline rejections.

    ``alpha`` is the level its p-values were counted below.
    """

    label: str
    n_reps: int
    n_rejected: int
    fail_at: int
    passed: bool
    alpha: float = _ALPHA_TYPE_I


def knn_crosscheck(
    label: str, p_values: Sequence[float] | F64, *, alpha: float = _ALPHA_TYPE_I
) -> KnnCrossCheck:
    """Read one model's kNN-archive p-values (amendment 2026-09-26: fail at 22 or more in 1,000).

    A test for inflation, not a rate against a cut: at 1,000 archives no rate is resolved against
    0.01, so the count is compared with a threshold of one-sided binomial size 0.00065.

    Raises
    ------
    ValueError
        If the label is not a structured model, or the count is not :data:`KNN_CROSSCHECK_REPLICATES`
        — the threshold is sized for exactly that many.
    """
    if label not in _MODELS_BY_LABEL:
        raise ValueError(f"{label!r} is not a structured model")
    p = validate_p_values(p_values)
    if p.size != KNN_CROSSCHECK_REPLICATES:
        raise ValueError(
            f"the cross-check reads {KNN_CROSSCHECK_REPLICATES} archives per model; got {p.size}"
        )
    n_rejected = int((p < alpha).sum())
    return KnnCrossCheck(
        label=label,
        n_reps=int(p.size),
        n_rejected=n_rejected,
        fail_at=KNN_CROSSCHECK_FAIL_AT,
        passed=n_rejected < KNN_CROSSCHECK_FAIL_AT,
        alpha=float(alpha),
    )


# -------------------------------------------------------------------------------------- (a-iv)


def _lag_correlation(field_: AggregateScoreField, lag: int) -> float:
    """Correlation of de-seasonalised normal scores ``lag`` windows apart, both scored."""
    both = field_.present[:-lag] & field_.present[lag:]
    return float(np.corrcoef(field_.values[:-lag][both], field_.values[lag:][both])[0, 1])


@dataclass(frozen=True)
class ScanFidelity:
    """(a-iv): cross-day structure in real-scan null replicates, against (a-i)'s band.

    Attributes
    ----------
    q
        Each replicate's Box–Pierce Q over day lags 1–7.
    pooled_q, band
        Their sum, and the 99th percentile it must lie below.
    passed
        ``pooled_q < band`` with exactly :data:`FIDELITY_REPLICATES` replicates.
    lag1, lag2
        Each replicate's lag-1 and lag-2 correlation of scored neighbours, reported against the
        modelled 2/3 and 1/3.
    headline_p
        Each replicate's §6.6 headline p, reported.
    empty_days
        Each replicate's days with no scored window, which its Q leaves out; reported (amendment
        2026-10-21, fourth entry). ``None`` in a verdict composed before it was recorded.
    """

    q: tuple[float, ...]
    pooled_q: float
    band: float
    passed: bool
    lag1: tuple[float, ...]
    lag2: tuple[float, ...]
    headline_p: tuple[float, ...]
    empty_days: tuple[int, ...] | None = None


def scan_fidelity(
    fields: Sequence[AggregateScoreField], events: Sequence[EventWindow]
) -> ScanFidelity:
    """Read (a-iv) from the real scan's null fields (each built by :func:`build_aggregate_score_field`).

    Raises
    ------
    ValueError
        If the count is not :data:`FIDELITY_REPLICATES` — the band is the pooled percentile for
        exactly three.
    """
    if len(fields) != FIDELITY_REPLICATES:
        raise ValueError(
            f"the band pools {FIDELITY_REPLICATES} replicates; got {len(fields)} scan fields"
        )
    headline = _headline(events)
    q = tuple(box_pierce(daily_means(f), max_lag=FIDELITY_MAX_LAG_DAYS) for f in fields)
    pooled = float(sum(q))
    return ScanFidelity(
        q=q,
        pooled_q=pooled,
        band=FIDELITY_BAND,
        passed=pooled < FIDELITY_BAND,
        lag1=tuple(_lag_correlation(f, 1) for f in fields),
        lag2=tuple(_lag_correlation(f, 2) for f in fields),
        headline_p=tuple(float(aggregate_enrichment(f, headline).p_value) for f in fields),
        empty_days=tuple(empty_days(f) for f in fields),
    )


# ------------------------------------------------------------------------------------------ (b)


def _grid_seconds(grid: ControlGrid, when: datetime) -> int:
    return int((when - grid.start).total_seconds())


def event_positions(grid: ControlGrid, windows: Sequence[EventWindow]) -> npt.NDArray[np.int64]:
    """Grid positions whose 900-s window overlaps any of ``windows`` (half-open), clipped to the grid.

    The aggregate's own rule (:mod:`gcpsig.anomaly.enrichment`); a test pins the two together.
    """
    idx: set[int] = set()
    for ew in windows:
        s, t = _grid_seconds(grid, ew.start), _grid_seconds(grid, ew.end)
        lo = max(0, (s - WINDOW_SECONDS) // STRIDE_SECONDS + 1)
        hi = min(grid.n_windows - 1, -(-t // STRIDE_SECONDS) - 1)
        idx.update(range(lo, hi + 1))
    return np.array(sorted(idx), dtype=np.int64)


def central_position(grid: ControlGrid, windows: Sequence[EventWindow]) -> int:
    """Return the ``central`` rule's grid window for an event: §5.3's window, centred (§6.6).

    The window centred nearest the midpoint of the registered window holding the event's median
    registered second, computed by the aggregate itself
    (:func:`~gcpsig.anomaly.enrichment.median_second_window`,
    :func:`~gcpsig.anomaly.enrichment.central_grid_position`), so the ``aligned_central`` placement
    plants where the test reads. For one window it is that window's centre, the rule of every
    earlier measurement; until amendment 2026-10-10 it was the first registered window's.
    """
    return central_grid_position(
        median_second_window(windows), pd.Timestamp(grid.start), grid.n_windows
    )


def _grouped(events: Sequence[EventWindow]) -> list[list[EventWindow]]:
    grouped: dict[int, list[EventWindow]] = {}
    for ew in events:
        grouped.setdefault(ew.event_id, []).append(ew)
    return list(grouped.values())


def _placement_positions(
    grid: ControlGrid,
    headline: Sequence[EventWindow],
    placement: str,
    occupied: npt.NDArray[np.bool_],
    rng: np.random.Generator,
) -> npt.NDArray[np.int64]:
    """Where one replicate's effect goes.

    ``aligned_run`` covers every window of every event; ``aligned_central`` one window per event;
    ``independent_run`` moves each event's run, whole, to a uniformly random start clear of every
    event window; ``tod_matched`` moves it to a random day at the same time of day, clear of every
    event window and of every run already moved, so the two placements plant the same windows in
    number. Runs that cannot be placed clear in 1,000 draws are dropped.
    """
    runs = [event_positions(grid, ws) for ws in _grouped(headline)]
    if placement == "aligned_run":
        return np.unique(np.concatenate(runs))
    if placement == "aligned_central":
        return np.unique(np.array([central_position(grid, ws) for ws in _grouped(headline)]))
    placed: list[npt.NDArray[np.int64]] = []
    taken = occupied.copy()
    for run in runs:
        if run.size == 0:
            continue
        span = int(run[-1] - run[0])
        offsets = run - run[0]
        for _ in range(1_000):
            if placement == "independent_run":
                start = int(rng.integers(0, grid.n_windows - span))
            else:
                day = int(rng.integers(0, grid.n_days))
                start = day * WINDOWS_PER_DAY + int(run[0] % WINDOWS_PER_DAY)
                if start + span >= grid.n_windows:
                    continue
            candidate = start + offsets
            if not taken[candidate].any():
                placed.append(candidate)
                taken[candidate] = True
                break
    return np.unique(np.concatenate(placed)) if placed else np.empty(0, dtype=np.int64)


def recall_placements(
    grid: ControlGrid, events: Sequence[EventWindow], *, seed: int = RNG_SEED
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Where the scan-recall replicate plants: ``(aligned, independent)`` grid positions.

    Drawn once from the recall stream: every window of every headline event, and each event's run
    moved whole to a random start clear of every event window. The independent runs also keep two
    positions clear of every event window, since a window's 900 s reach two strides past its start
    and the two plants must not share a second. (b)'s score-level blocks add the plant to the planted
    windows' scores alone (``scores[where] += magnitude``), so their independent runs are kept clear
    of the event windows only, without this buffer.

    Raises
    ------
    ValueError
        If the headline set is empty.
    """
    headline = _headline(events)
    occupied = np.zeros(grid.n_windows, dtype=bool)
    occupied[event_positions(grid, list(events))] = True
    reach = WINDOW_SECONDS // STRIDE_SECONDS - 1
    buffered = occupied.copy()
    for k in range(1, reach + 1):
        buffered[k:] |= occupied[:-k]
        buffered[:-k] |= occupied[k:]
    rng = _rng(seed, "recall", 0)
    aligned = _placement_positions(grid, headline, "aligned_run", occupied, rng)
    independent = _placement_positions(grid, headline, "independent_run", buffered, rng)
    return aligned, independent


def phase4_positive_block(
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    placement: str,
    magnitude: float,
    first: int,
    count: int,
    diurnal_response: StructureResponse | None = None,
    seed: int = RNG_SEED,
) -> F64:
    """Headline p-values for one (b) placement and magnitude, replicates ``first .. first+count-1``.

    The effect is ``magnitude`` score-SD units added to the placement's windows of a null field
    with the production gaps. ``tod_matched`` also carries the ``diurnal_1`` structure through
    ``diurnal_response``, so the diurnal confound is present for the §6.6 null to remove.

    Raises
    ------
    ValueError
        For an unknown placement, a ``tod_matched`` block without a diurnal response, a negative
        magnitude or range, or an empty headline set.
    """
    if placement not in PLACEMENTS:
        raise ValueError(f"unknown placement {placement!r}")
    if placement == "tod_matched" and diurnal_response is None:
        raise ValueError(
            "the ToD-matched placement needs the diurnal structure's measured response"
        )
    if magnitude < 0 or first < 0 or count < 0:
        raise ValueError("magnitude and replicate range must be non-negative")
    headline = _headline(events)
    occupied = np.zeros(grid.n_windows, dtype=bool)
    occupied[event_positions(grid, list(events))] = True
    diurnal = _MODELS_BY_LABEL["diurnal_1"]
    out = np.empty(count)
    for i in range(count):
        # The magnitude index keeps each curve point's replicates independent of the others'.
        rng = np.random.default_rng(
            [seed, _STREAMS[placement], round(magnitude * 1_000_000), first + i]
        )
        scores = null_substrate_scores(grid.n_windows, rng)
        keep = production_keep_mask(grid.n_windows, rng)
        if placement == "tod_matched" and diurnal_response is not None:
            scores = structured_scores(
                scores, structure_covariates(grid, diurnal, rng), diurnal_response
            )
        where = _placement_positions(grid, headline, placement, occupied, rng)
        scores[where] += magnitude
        out[i] = _headline_p(grid, scores, keep, headline)
    return out


@dataclass(frozen=True)
class ScanRecall:
    """Scan-recall equality, read on one real-scan replicate carrying both placements.

    Attributes
    ----------
    aligned, independent
        Mean normal score of each placement's scored planted windows.
    se
        Standard error of their difference, each placement's clustered by run.
    equal
        ``|aligned − independent| <= 3 se``.
    n_runs_aligned, n_runs_independent
        Runs each placement's standard error is clustered over.
    """

    aligned: float
    independent: float
    se: float
    equal: bool
    n_runs_aligned: int = 0
    n_runs_independent: int = 0


def _clustered_mean(runs: Sequence[Sequence[float] | F64]) -> tuple[float, float, int]:
    """Window-weighted mean over runs, its cluster-robust standard error, and the run count.

    Neighbouring windows share two thirds of their seconds, and a run shares its stretch of the
    archive, so windows are not independent; runs are, provided no two runs lie within two
    positions of each other (a window's 900 s reach two strides): on the registered placements no
    two do. The mean is the ratio of the runs' sums to their window counts, and its variance the
    runs' spread about it (``R / (R − 1)`` corrected): the CR1 cluster-robust variance of a
    weighted mean, which is Cochran's ratio-estimator variance without the finite-population
    factor. With equal-length runs this is the sample SD of the run means over ``√R``.

    On the registered placements one run holds 17% of each placement, so CR1 reads the SE about
    1.7% low and the difference's z has t-like tails; the three-SE rule's false-inequality rate is
    disclosed (``docs/phase4_diagnostics.md`` 2026-10-02, second and third entries).

    References
    ----------
    - Liang, K.-Y. & Zeger, S. L. (1986). Longitudinal data analysis using generalized linear
      models. *Biometrika* 73, 13–22.
    - Cameron, A. C. & Miller, D. L. (2015). A practitioner's guide to cluster-robust inference.
      *Journal of Human Resources* 50, 317–372 (§VI.A: the G/(G − 1) factor).
    - Cochran, W. G. (1977). *Sampling Techniques*, 3rd ed., ch. 6 (the ratio estimator).
    """
    arrays = [np.asarray(r, dtype=np.float64) for r in runs]
    arrays = [a for a in arrays if a.size]
    sums = np.array([a.sum() for a in arrays])
    sizes = np.array([a.size for a in arrays], dtype=np.float64)
    r = sums.size
    mean = float(sums.sum() / sizes.sum())
    var = r / (r - 1) * float(np.sum((sums - mean * sizes) ** 2)) / float(sizes.sum()) ** 2
    return mean, math.sqrt(var), r


def scan_recall(
    aligned_runs: Sequence[Sequence[float] | F64],
    independent_runs: Sequence[Sequence[float] | F64],
) -> ScanRecall:
    """Compare the two placements' planted windows' normal scores from one real-scan replicate.

    Each placement is given as its runs of contiguous planted windows (their scored normal scores).
    The standard error is clustered by run: a per-window standard error treats overlapping windows as
    independent and understates the true one about 1.7-fold at a 74-window run, which read "three
    standard errors" as about 1.7 (``docs/phase4_diagnostics.md`` 2026-09-28, second entry).

    Raises
    ------
    ValueError
        If either placement has fewer than two runs with a scored window.
    """
    for name, runs in (("aligned", aligned_runs), ("independent", independent_runs)):
        if sum(1 for run in runs if len(run)) < 2:
            raise ValueError(f"the {name} placement needs at least two runs with a scored window")
    a, se_a, r_a = _clustered_mean(aligned_runs)
    b, se_b, r_b = _clustered_mean(independent_runs)
    se = math.hypot(se_a, se_b)
    return ScanRecall(
        aligned=a,
        independent=b,
        se=se,
        equal=bool(abs(a - b) <= RECALL_SE_MULTIPLE * se),
        n_runs_aligned=r_a,
        n_runs_independent=r_b,
    )


@dataclass(frozen=True)
class PositiveControlResult:
    """(b): the curves, the null placements, recall and the discrimination verdict.

    Attributes
    ----------
    power_aligned_run, power_aligned_central, power_independent_run
        ``magnitude → detection rate`` (p < α) per placement.
    tod_matched_rate
        Detection rate of the ToD-matched placement at the top run magnitude, on a diurnal field.
    recall
        :class:`ScanRecall` from a real-scan replicate, or ``None`` before it has run.
    n_reps
        Replicates per curve point.
    discrimination_passed
        ``True`` iff both aligned placements reach :data:`TARGET_POWER` at their top magnitude, the
        independent and ToD-matched placements stay within ``α + 3 SE`` there, and recall is equal;
        ``None`` if recall or the ToD-matched placement has not run and nothing else failed.
    """

    power_aligned_run: Mapping[float, float]
    power_aligned_central: Mapping[float, float]
    power_independent_run: Mapping[float, float]
    tod_matched_rate: float | None
    recall: ScanRecall | None
    n_reps: int
    alpha: float
    target_power: float
    discrimination_passed: bool | None


def positive_control(
    p_values: Mapping[str, Mapping[float, Sequence[float]]],
    *,
    recall: ScanRecall | None,
    alpha: float = _ALPHA_TYPE_I,
    target_power: float = TARGET_POWER,
) -> PositiveControlResult:
    """Read (b) from each placement's p-values by magnitude.

    ``p_values`` maps ``aligned_run``, ``aligned_central`` and ``independent_run`` to curves and
    ``tod_matched`` to a single magnitude; every point must carry the same replicate count.

    Raises
    ------
    ValueError
        If a placement has no curve, or the counts differ.

    Notes
    -----
    Each curve is read at the largest magnitude it holds, and ToD at the one magnitude it holds. A
    curve missing the registered top point, or ToD read below it, is not refused here (this said it
    was); production's ``phase4_control_run.compose`` builds every curve from the plan, with ToD at
    the plan's top run magnitude (review, chunk 6, I7).
    """
    for name in ("aligned_run", "aligned_central", "independent_run"):
        if not p_values.get(name):
            raise ValueError(f"placement {name!r} has no curve")
    counts = {len(p) for curve in p_values.values() for p in curve.values()}
    if len(counts) != 1:
        raise ValueError(f"every curve point must have the same replicate count; got {counts}")
    n = counts.pop()

    def curve(name: str) -> dict[float, float]:
        return {
            float(m): float(np.mean(np.asarray(p) < alpha))
            for m, p in sorted(p_values[name].items())
        }

    run, central, independent = (
        curve("aligned_run"),
        curve("aligned_central"),
        curve("independent_run"),
    )
    tod = p_values.get("tod_matched")
    tod_rate = None if not tod else float(np.mean(np.asarray(next(iter(tod.values()))) < alpha))
    tolerance = _null_rate_tolerance(alpha, n)
    shortfalls = [
        run[max(run)] < target_power,
        central[max(central)] < target_power,
        independent[max(independent)] > tolerance,
        tod_rate is not None and tod_rate > tolerance,
        recall is not None and not recall.equal,
    ]
    passed: bool | None
    if any(shortfalls):
        passed = False
    elif recall is None or tod_rate is None:
        passed = None
    else:
        passed = True
    return PositiveControlResult(
        power_aligned_run=run,
        power_aligned_central=central,
        power_independent_run=independent,
        tod_matched_rate=tod_rate,
        recall=recall,
        n_reps=n,
        alpha=float(alpha),
        target_power=float(target_power),
        discrimination_passed=passed,
    )


# ------------------------------------------------------------------------------------------ (c)


@dataclass(frozen=True)
class DiurnalityResult:
    """(c), reported: a real scan replicate's diurnal structure.

    Attributes
    ----------
    acf_at_period
        Autocorrelation of the de-seasonalised normal scores at 24 h, over scored pairs.
    tod_amplitude
        Half the range of the mean normal score by window-of-day.
    """

    acf_at_period: float
    tod_amplitude: float


def diurnality_from_field(field_: AggregateScoreField) -> DiurnalityResult:
    """Measure (c) on a real scan replicate's field."""
    profile = np.where(field_.present, field_.values, np.nan).reshape(
        field_.n_days, WINDOWS_PER_DAY
    )
    by_time = np.nanmean(profile, axis=0)
    return DiurnalityResult(
        acf_at_period=_lag_correlation(field_, WINDOWS_PER_DAY),
        tod_amplitude=float((np.nanmax(by_time) - np.nanmin(by_time)) / 2.0),
    )


# ---------------------------------------------------------------------------------- composition


@dataclass(frozen=True)
class TypeIResult:
    """(a): the score-level arms, the kNN cross-check and the scan fidelity.

    ``passed`` is ``False`` if any part that ran failed, ``None`` if none failed but a part is
    missing (the gate's "not recorded"), and ``True`` only with every part present and passing: the
    null arm, all seven structured arms, all seven cross-checks and the fidelity check.
    """

    arms: tuple[TypeIArm, ...]
    knn_crosscheck: tuple[KnnCrossCheck, ...]
    fidelity: ScanFidelity | None
    alpha: float
    n_reps: int
    passed: bool | None


def _type_i_result(
    arms: Sequence[TypeIArm],
    knn: Sequence[KnnCrossCheck],
    fidelity: ScanFidelity | None,
    alpha: float,
) -> TypeIResult:
    labels = {a.label for a in arms}
    required = {"null_substrate", *_MODELS_BY_LABEL}
    complete = (
        labels == required
        and {k.label for k in knn} == set(_MODELS_BY_LABEL)
        and fidelity is not None
    )
    failed = (
        any(not a.passed for a in arms)
        or any(not k.passed for k in knn)
        or (fidelity is not None and not fidelity.passed)
    )
    passed: bool | None = False if failed else (True if complete else None)
    return TypeIResult(
        arms=tuple(arms),
        knn_crosscheck=tuple(knn),
        fidelity=fidelity,
        alpha=float(alpha),
        n_reps=min((a.n_reps for a in arms), default=0),
        passed=passed,
    )


@dataclass(frozen=True)
class Phase4EnrichmentControlResult:
    """The composed §6.8.5 verdict the lock-in aggregator reads.

    ``passed`` iff (a) and (b) both passed. ``synthetic_stand_in`` is ``True`` while any real-scan
    part — the kNN cross-check, the scan fidelity, scan recall or (c) — has not run: the verdict
    then rests on score-level fields alone, which the gate refuses.
    """

    type_i: TypeIResult
    positive: PositiveControlResult
    #: (c), one reading per (a-iv) replicate in replicate order: §6.8 item 5 (c), "measured on
    #: ... (a-iv)'s replicates" (until 2026-11-28 replicate 0's alone; the owner's decision on the
    #: clone-arm build's first question). ``None`` until the real-scan parts run.
    diurnality: tuple[DiurnalityResult, ...] | None
    passed: bool
    failure_reason: str | None
    synthetic_stand_in: bool
    criterion: Mapping[str, Any]
    config_echo: Mapping[str, Any] = field(default_factory=dict)
    part_commits: Mapping[str, Mapping[str, str]] = field(default_factory=dict)


#: Where a part's computing commit was read: the record's own provenance, the PBS log of the job
#: that wrote it (Atlas's git 1.8.3 left stage 1's ``git_head`` null), or the composing process
#: itself (:func:`run_phase4_enrichment_control`).
COMMIT_SOURCES: Final[frozenset[str]] = frozenset({"record", "log", "process"})


def present_parts(
    *,
    arms: Sequence[Any],
    knn: Sequence[Any],
    tod_matched_rate: Any,
    fidelity: Any,
    recall: Any,
    diurnality: Any,
) -> list[str]:
    """Return the composed parts a verdict must name a computing commit for, in a fixed order.

    ``arms`` are :class:`TypeIArm` or their recorded mappings. ``response`` is the fitted
    structure response, present when a structured arm or the ToD-matched placement read it
    (amendment 2026-10-02, sixth entry).
    """
    labels = [a.get("label") if isinstance(a, Mapping) else getattr(a, "label", None) for a in arms]
    structured = any(label != "null_substrate" for label in labels)
    parts = ["type_i"] if arms else []
    parts += ["response"] if structured or tod_matched_rate is not None else []
    parts += ["knn"] if knn else []
    parts += ["positive"]
    parts += ["fidelity"] if fidelity is not None else []
    parts += ["recall"] if recall is not None else []
    parts += ["diurnality"] if diurnality is not None else []
    return parts


def part_streams(parts: Sequence[str], knn_labels: Sequence[Any]) -> dict[str, Any]:
    """Return the streams a verdict composing ``parts`` echoes, beyond its Type-I arms'.

    The kNN archives' are by the models checked (``knn_labels``), as the Type-I arms' are by the
    arms recorded; a label with no registered stream echoes ``None``. The gate's stream audit
    re-derives the same ``None``, so it passes, and (a)'s own re-derivation demotes the verdict
    (the ``controls/`` round, chunk 2, lens 3). (c)'s diurnality reads the fidelity replicates, so
    it names the same archive stream.
    """
    out: dict[str, Any] = {}
    if "response" in parts:
        out["response_streams"] = dict(RESPONSE_STREAMS)
    if "knn" in parts:
        out["knn_streams"] = {
            label: KNN_STREAMS.get(label) for label in knn_labels if isinstance(label, str)
        }
    if "positive" in parts:
        out["positive_streams"] = dict(POSITIVE_STREAMS)
    if "recall" in parts:
        out["recall_plant_stream"] = RECALL_PLANT_STREAM
    if {"fidelity", "diurnality", "recall"} & set(parts):
        out["scan_archive_stream"] = SCAN_ARCHIVE_STREAM
    return out


def commit_failures(part_commits: Any, parts: Sequence[str]) -> list[str]:
    """Return why ``part_commits`` does not name one computing commit for each of ``parts``.

    A commit is 7 to 40 lowercase hex digits; its source is one of :data:`COMMIT_SOURCES`. A part
    named but not composed is refused as well, so the map describes exactly what was composed.
    """
    if not isinstance(part_commits, Mapping):
        return [f"part_commits is {type(part_commits).__name__}, not a mapping"]
    out = [f"{p}: no computing commit" for p in parts if p not in part_commits]
    out += [f"{p}: named but not composed" for p in part_commits if p not in parts]
    for p in parts:
        entry = part_commits.get(p)
        if entry is None:
            continue
        commit = entry.get("commit") if isinstance(entry, Mapping) else None
        source = entry.get("source") if isinstance(entry, Mapping) else None
        if not (
            isinstance(commit, str)
            and 7 <= len(commit) <= 40
            and all(c in "0123456789abcdef" for c in commit)
        ):
            out.append(f"{p}: commit {commit!r} is not a git sha")
        if source not in COMMIT_SOURCES:
            out.append(f"{p}: source {source!r} is not one of {sorted(COMMIT_SOURCES)}")
    return out


def compose_phase4_enrichment_control(
    *,
    arms: Sequence[TypeIArm],
    positive: PositiveControlResult,
    knn: Sequence[KnnCrossCheck] = (),
    fidelity: ScanFidelity | None = None,
    diurnality: tuple[DiurnalityResult, ...] | None = None,
    grid: ControlGrid,
    n_headline_events: int,
    events_sha256: str,
    part_commits: Mapping[str, Mapping[str, str]],
    seed: int = RNG_SEED,
    alpha: float = _ALPHA_TYPE_I,
) -> Phase4EnrichmentControlResult:
    """Assemble the verdict from the parts that have run.

    ``part_commits`` names, for each composed part, the commit of the code that computed it and
    where that was read (:data:`COMMIT_SOURCES`). The parts run at their own pins, so the writer's
    commit vouches for none of them (amendment 2026-10-02, fourth entry; review, chunk 6, S3).

    ``events_sha256`` is :func:`events_digest` of the accepted events the parts read, echoed as
    ``calendar_sha256``: the gate refuses a verdict read on any calendar but the registered one
    (amendment 2026-10-02, third entry). A control composed on 1 or 35 events was admitted like
    the real calendar's 410 headline events, 411 since its re-registration and 429 since amendment
    2026-11-15 (review, chunk 6, I1).

    Raises
    ------
    ValueError
        If ``part_commits`` does not name one computing commit for exactly the composed parts; or
        if a Type-I arm was read at another α or binomial size, a kNN check at another α, or the
        scan fidelity against another band than the verdict records. The echo and the criterion
        state the registered values, and the gate audits the echo, so a part read otherwise would
        pass under a description of a test it did not run: arms read at α = 0.001 with twice the
        nominal Type-I passed (review, chunk 6, C2). Also if ``diurnality`` does not hold one
        reading per fidelity replicate.
    """
    off = sorted(
        [a.label for a in arms if a.alpha != alpha or a.size != TYPE_I_ARM_SIZE]
        + [k.label for k in knn if k.alpha != alpha]
    )
    if off:
        raise ValueError(
            f"parts {off} were read at another alpha or size than the verdict records "
            f"(alpha {alpha}, arm size {TYPE_I_ARM_SIZE})"
        )
    if fidelity is not None and fidelity.band != FIDELITY_BAND:
        raise ValueError(f"scan fidelity read against band {fidelity.band}, not {FIDELITY_BAND}")
    if diurnality is not None and len(diurnality) != FIDELITY_REPLICATES:
        raise ValueError(
            f"(c) is read on each of the {FIDELITY_REPLICATES} fidelity replicates; got "
            f"{len(diurnality)} readings"
        )
    parts = present_parts(
        arms=arms,
        knn=knn,
        tod_matched_rate=positive.tod_matched_rate,
        fidelity=fidelity,
        recall=positive.recall,
        diurnality=diurnality,
    )
    bad = commit_failures(part_commits, parts)
    if bad:
        raise ValueError("computing commits: " + "; ".join(bad))
    type_i = _type_i_result(arms, knn, fidelity, alpha)
    stand_in = not knn or fidelity is None or positive.recall is None or diurnality is None
    reasons: list[str] = []
    for a in arms:
        if not a.passed:
            reasons.append(
                f"(a) {a.label}: {a.n_rejected} of {a.n_reps} below alpha, failing at {a.fail_at} "
                f"(one-sided binomial p {a.binomial_p:.2g} <= {a.size:.3g})"
            )
    for k in knn:
        if not k.passed:
            reasons.append(f"(a-iii) {k.label}: {k.n_rejected} of {k.n_reps} rejected")
    if fidelity is not None and not fidelity.passed:
        reasons.append(f"(a-iv) pooled Q {fidelity.pooled_q:.2f} not below {fidelity.band}")
    if positive.discrimination_passed is False:
        reasons.append("(b) discrimination shortfall (a reported finding)")
    if type_i.passed is None:
        reasons.append("(a) incomplete: a part has not run")
    criterion: dict[str, Any] = {
        "name": "§6.8.5 Phase-4 enrichment control (amendments 2026-09-26, 2026-10-02)",
        "type_i": (
            f"(a-i) and each (a-ii) model at {TYPE_I_REPLICATES:,} replicates: count(p < alpha) "
            "not significant "
            f"under a one-sided exact binomial at {TYPE_I_FAMILY_SIZE} / {TYPE_I_ARMS}; "
            f"(a-iii) fewer than {KNN_CROSSCHECK_FAIL_AT} of {KNN_CROSSCHECK_REPLICATES} per model; "
            f"(a-iv) pooled day-lag Box-Pierce Q over {FIDELITY_REPLICATES} scans < {FIDELITY_BAND}"
        ),
        "positive": (
            f"both aligned placements >= {TARGET_POWER} at their top magnitude; independent and "
            f"ToD-matched within alpha + {NULL_RATE_SE_MULTIPLE:g} SE; scan recall equal within "
            f"{RECALL_SE_MULTIPLE:g} SE (reported)"
        ),
        "diurnality": "reported, not gating",
    }
    config_echo: dict[str, Any] = {
        "synthetic_stand_in": bool(stand_in),
        "seed": int(seed),
        "alpha": float(alpha),
        "n_reps": int(type_i.n_reps),
        "grid_start": grid.start.isoformat(),
        "grid_days": int(grid.n_days),
        "n_headline_events": int(n_headline_events),
        "calendar_sha256": str(events_sha256),
        "type_i_family_size": TYPE_I_FAMILY_SIZE,
        "type_i_arms": TYPE_I_ARMS,
        "type_i_streams": {a.label: a.stream for a in arms},
        **part_streams(parts, [k.label for k in knn]),
        "knn_crosscheck_fail_at": KNN_CROSSCHECK_FAIL_AT,
        "fidelity_band": FIDELITY_BAND,
        "positive_n_reps": int(positive.n_reps),
        "run_magnitudes": [float(m) for m in positive.power_aligned_run],
        "central_magnitudes": [float(m) for m in positive.power_aligned_central],
    }
    return Phase4EnrichmentControlResult(
        type_i=type_i,
        positive=positive,
        diurnality=diurnality,
        passed=bool(type_i.passed is True and positive.discrimination_passed is True),
        failure_reason="; ".join(reasons) if reasons else None,
        synthetic_stand_in=bool(stand_in),
        criterion=criterion,
        config_echo=config_echo,
        part_commits={p: dict(part_commits[p]) for p in parts},
    )


def run_phase4_enrichment_control(
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    response: StructureResponse,
    n_type_i: int = TYPE_I_REPLICATES,
    n_positive: int = POSITIVE_REPLICATES,
    run_magnitudes: Sequence[float] = RUN_MAGNITUDES,
    central_magnitudes: Sequence[float] = CENTRAL_MAGNITUDES,
    knn: Sequence[KnnCrossCheck] = (),
    fidelity: ScanFidelity | None = None,
    recall: ScanRecall | None = None,
    diurnality: tuple[DiurnalityResult, ...] | None = None,
    seed: int = RNG_SEED,
    commit: str,
) -> Phase4EnrichmentControlResult:
    """Run the score-level parts in one process and compose with any real-scan parts supplied.

    At production scale the blocks run as an Atlas array instead; this is the same arithmetic.
    ``commit`` is the commit of the code running here, named for every part as its computing
    commit with source ``"process"``: supplied parts are taken to have run at it too.
    """
    arms = [
        type_i_arm(
            arm,
            phase4_type_i_block(
                grid, events, arm=arm, first=0, count=n_type_i, response=response, seed=seed
            ),
            stream=_STREAMS[arm],
        )
        for arm in ("null_substrate", *_MODELS_BY_LABEL)
    ]
    curves: dict[str, dict[float, Sequence[float]]] = {}
    for placement, grid_m in (
        ("aligned_run", run_magnitudes),
        ("aligned_central", central_magnitudes),
        ("independent_run", run_magnitudes),
    ):
        curves[placement] = {
            float(m): phase4_positive_block(
                grid, events, placement=placement, magnitude=m, first=0, count=n_positive, seed=seed
            ).tolist()
            for m in grid_m
        }
    top = max(run_magnitudes)
    curves["tod_matched"] = {
        float(top): phase4_positive_block(
            grid,
            events,
            placement="tod_matched",
            magnitude=top,
            first=0,
            count=n_positive,
            diurnal_response=response,
            seed=seed,
        ).tolist()
    }
    positive = positive_control(curves, recall=recall)
    return compose_phase4_enrichment_control(
        arms=arms,
        positive=positive,
        knn=knn,
        fidelity=fidelity,
        diurnality=diurnality,
        grid=grid,
        events_sha256=events_digest(events),
        part_commits={
            p: {"commit": commit, "source": "process"}
            for p in present_parts(
                arms=arms,
                knn=knn,
                tod_matched_rate=positive.tod_matched_rate,
                fidelity=fidelity,
                recall=positive.recall,
                diurnality=diurnality,
            )
        },
        n_headline_events=len({e.event_id for e in _headline(events)}),
        seed=seed,
    )


def write_phase4_enrichment_control_verdict(
    result: Phase4EnrichmentControlResult,
    path: Path | str,
    *,
    allow_overwrite: bool = False,
    notes: str = "",
    timestamp: datetime | None = None,
    git_commit: str | None = None,
    repo_root: Path | None = None,
) -> VerdictPayload:
    """Write the composed §6.8.5 verdict via the shared Phase-6 envelope."""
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
