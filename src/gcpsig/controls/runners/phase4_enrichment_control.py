r"""§6.8.5 Phase-4 enrichment control: null-path (Type-I), positive two-generator, diurnality.

The enrichment step (§6.6) previously had **neither** a Type-I control (no
null path through scan → rank → enrichment) **nor** a positive-detection
control (no planted-injection power), so an enrichment null was
uninterpretable: "the pipeline could not have detected an event-aligned
anomaly" and "no event-aligned anomaly occurred" were indistinguishable — the
defect pattern generator (v) closed for Phase 5. This runner closes it for
Phase 4 (amendment ``docs/amendments.md`` 2026-07-08, §6.8 item 5).

Three sub-analyses, each independently callable and testable:

- :func:`run_phase4_type_i_control` — a synthetic-null score series pushed
  through the real ``rank → enrichment`` path against a fixed event calendar →
  the enrichment bootstrap p-value must be ~Uniform[0, 1] with Type-I ≤ nominal
  at 0.01. Two arms: null-substrate (fresh null scores each rep, fixed events)
  and shuffled-event (fixed scores, events **ToD-preservingly** date-permuted —
  the §6.8.2 construction extended through Phase 4).
- :func:`run_phase4_positive_control` — generator-(ii)-shaped elevations
  planted into a null base differing **only in placement**: event-aligned
  (detects) vs event-independent (null). Reports the power-vs-magnitude and
  power-vs-k curves, the **scan-recall equality** metric (equal recall
  localises the discrimination in the enrichment step, the ranking being
  label-blind), and a **ToD-matched** arm (diurnal scores + time-of-day-
  clustered events spuriously enrich under the plain moving-block null and
  return to null under the ToD-preserving day-permutation null).
- :func:`run_phase4_diurnality_diagnostic` — measures the score series' ACF at
  the 24 h lag; a positive finding promotes the ToD-preserving enrichment null
  to primary (§6.6 conditional rule, pre-committed in the amendment).

:func:`run_phase4_enrichment_control` composes the three into one verdict the
lock-in aggregator consumes (``CONTROL_ID``). A Type-I failure, or a missing verdict, demotes
the outcomes that consume the Phase-4 enrichment verdict,
``_OUTCOMES_MISSING_PHASE4_CONTROL = {1, 3, 4, 5, 13}``; a positive-control shortfall is a
reported finding (§6.8.5, §10's map; amendment 2026-09-25, fourth and sixth entries — it was an
"owed marker" that only warned, so a missing verdict scored better than a failed one, review C1). Everything is **anchor-independent**: power
*curves* are recorded and nothing is gated on a "GCP-scale" magnitude.

Scope / synthetic-stand-in discipline
--------------------------------------
Like §6.8.1 / §6.8.2, this control operates on **modelled anomaly-score
series** — it exercises the real enrichment machinery (:func:`run_rank`,
:func:`compute_enrichment_verdict`, :func:`bootstrap_enrichment_null`) but does
**not** run the SigMahaKNN scan on a real archive. The verdict carries
``synthetic_stand_in`` and the real-scan / pseudorandom wiring stays owed
(archive-gated); the lock-in audit refuses to lock until this runner is
re-executed with ``synthetic_stand_in=False``. The score-level model is
faithful to what is being calibrated (the enrichment step's Type-I and power);
the genuine-scan recall equality on real archives is part of that owed wiring.

References
----------
- ``docs/pre_registration.md`` §6.6 (enrichment test + ToD-preserving-null
  conditional), §6.8 item 5 (this control), §9.3 (block length), §10.
- ``docs/amendments.md`` 2026-07-08; ``docs/phase4_diagnostics.md`` 2026-07-08.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.config import RNG_SEED
from gcpsig.controls.calibration_utils import ks_uniformity_test
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict

if TYPE_CHECKING:
    # Runtime imports of the Phase-4 enrichment symbols are deferred to the
    # function bodies below: ``gcpsig.anomaly.enrichment`` imports
    # ``gcpsig.controls.runners._verdict.write_verdict``, which triggers
    # ``gcpsig.controls.runners.__init__`` to eagerly import this runner while
    # ``enrichment`` is still mid-load — the same cycle ``phase4_anomaly_scan``
    # documents. Type-only imports here; runtime imports in the functions.
    from gcpsig.anomaly.enrichment import EnrichmentVerdict, EventWindow

__all__ = [
    "CONTROL_ID",
    "DiurnalityResult",
    "Phase4EnrichmentControlResult",
    "PositiveControlResult",
    "TypeIResult",
    "run_phase4_diurnality_diagnostic",
    "run_phase4_enrichment_control",
    "run_phase4_positive_control",
    "run_phase4_type_i_control",
    "write_phase4_enrichment_control_verdict",
]

#: Control identifier recorded in verdict files and read by the lock-in aggregator (§6.8.5's
#: (a) and (b) arms; a missing verdict demotes the enrichment consumers).
CONTROL_ID: Final[str] = "phase4_enrichment_control"

#: Anchor date for the synthetic score series' window timestamps. Arbitrary;
#: the control is time-shift invariant.
_EPOCH: Final[datetime] = datetime(2000, 1, 1, tzinfo=timezone.utc)

#: Windows per 24 h at the locked 300 s stride (the diurnal period, in windows).
_WINDOWS_PER_DAY: Final[int] = 288

#: The sin() diurnal peak sits at ``_WINDOWS_PER_DAY // 4``; the ToD-matched
#: arm clusters events around it so the diurnal high-score band and the event
#: clock-hours coincide (the confound the diurnality diagnostic guards against).
_DIURNAL_PEAK: Final[int] = _WINDOWS_PER_DAY // 4

#: Type-I nominal level for the enrichment bootstrap p (§6.6 decision rule).
#: Literal copy of ``gcpsig.anomaly.enrichment.BOOTSTRAP_P_THRESHOLD`` (0.01),
#: hardcoded to avoid importing ``enrichment`` at module load (the circular
#: import noted above); ``test_alpha_matches_enrichment_threshold`` pins them.
_ALPHA_TYPE_I: Final[float] = 0.01


# ---------------------------------------------------------------------------
# Synthetic anomaly-score-series model + event calendar
# ---------------------------------------------------------------------------


def _score_frame(
    n_windows: int,
    *,
    stride_seconds: int,
    rng: np.random.Generator,
    diurnal_amp: float = 0.0,
) -> pd.DataFrame:
    """Build a ``(window_start, score)`` score frame.

    Scores are iid standard normal (the enrichment step ranks by score, so only
    the order distribution matters), optionally with a deterministic diurnal
    mean modulation of amplitude ``diurnal_amp`` (score-SD units) over the
    24 h clock cycle — the diurnal-network-composition analogue that
    concentrates high scores near :data:`_DIURNAL_PEAK`.
    """
    scores = rng.standard_normal(n_windows)
    if diurnal_amp > 0.0:
        clock = np.arange(n_windows) % _WINDOWS_PER_DAY
        scores = scores + diurnal_amp * np.sin(2.0 * np.pi * clock / _WINDOWS_PER_DAY)
    starts = [_EPOCH + timedelta(seconds=int(i * stride_seconds)) for i in range(n_windows)]
    return pd.DataFrame({"window_start": pd.to_datetime(starts, utc=True), "score": scores})


def _events_at(
    positions: Sequence[int], frame: pd.DataFrame, *, event_window_seconds: int
) -> list[EventWindow]:
    """One :class:`EventWindow` per window index in ``positions`` (distinct ids)."""
    from gcpsig.anomaly.enrichment import EventWindow  # deferred: see module header

    starts = frame["window_start"]
    return [
        EventWindow(
            event_id=eid,
            start=pd.Timestamp(starts.iloc[pos]),
            end=pd.Timestamp(starts.iloc[pos]) + pd.Timedelta(seconds=event_window_seconds),
        )
        for eid, pos in enumerate(positions)
    ]


def _inject(frame: pd.DataFrame, positions: Sequence[int], magnitude: float) -> pd.DataFrame:
    """Return a copy of ``frame`` with ``score`` raised by ``magnitude`` at ``positions``."""
    out = frame.copy()
    scores = out["score"].to_numpy(copy=True)
    if positions:
        scores[np.asarray(positions, dtype=np.int64)] += magnitude
    out["score"] = scores
    return out


def _phipson_smyth_p(observed: int, null_counts: npt.NDArray[np.int64]) -> float:
    """One-sided ``(1 + #{null >= obs}) / (B + 1)`` p-value (Phipson & Smyth 2010)."""
    n_ge = int((null_counts >= observed).sum())
    return float((1 + n_ge) / (null_counts.size + 1))


def _enrichment_p(
    frame: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    block_length_seconds: int,
    top_k: int,
    window_seconds: int,
    stride_seconds: int,
    n_resamples: int,
    seed: int,
) -> float:
    """One enrichment bootstrap p-value via the real verdict path."""
    return _enrichment_verdict(
        frame,
        events,
        block_length_seconds=block_length_seconds,
        top_k=top_k,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        n_resamples=n_resamples,
        seed=seed,
    ).p_value


def _enrichment_verdict(
    frame: pd.DataFrame,
    events: Sequence[EventWindow],
    *,
    block_length_seconds: int,
    top_k: int,
    window_seconds: int,
    stride_seconds: int,
    n_resamples: int,
    seed: int,
) -> EnrichmentVerdict:
    """Return the full enrichment verdict — p-value, odds ratio and zone — via the real path."""
    from gcpsig.anomaly.enrichment import compute_enrichment_verdict  # deferred

    return compute_enrichment_verdict(
        frame,
        events,
        block_length_seconds=block_length_seconds,
        top_k=top_k,
        window_seconds=window_seconds,
        stride_seconds=stride_seconds,
        n_resamples=n_resamples,
        seed=seed,
    )


def _type_i_tolerance(alpha: float, n_reps: int) -> float:
    """Monte-Carlo upper tolerance on an empirical Type-I rate: ``alpha + 3 SE``."""
    return alpha + 3.0 * float(np.sqrt(alpha * (1.0 - alpha) / max(1, n_reps)))


def _type_i_verdict(
    p_null_substrate: Sequence[float],
    p_shuffled_event: Sequence[float],
    *,
    alpha: float,
    n_reps: int,
) -> tuple[float, float, float, bool]:
    """Empirical Type-I rates for both arms, the tolerance, and the pass verdict.

    Extracted from :func:`run_phase4_type_i_control` verbatim so the gate can be
    exercised on p-value vectors chosen by a test. It previously lived inline,
    reachable only by running the full control — which always produces a
    calibrated null, so no test ever saw it return ``False``. The audit found
    that a 41.7% Type-I rate (42x nominal) still returned ``passed=True`` under a
    ``mean``->``median`` mutation, and that no test anywhere made this verdict
    False. See ``docs/test_provenance_audit.md`` §3.8.

    Pure extraction: same expressions, same order, same types. It cannot change
    what the control reports.

    Returns
    -------
    tuple[float, float, float, bool]
        ``(type_i_null_substrate, type_i_shuffled_event, tolerance, passed)``.
    """
    ti_ns = float(np.mean(np.asarray(p_null_substrate) < alpha))
    ti_se = float(np.mean(np.asarray(p_shuffled_event) < alpha))
    tol = _type_i_tolerance(alpha, n_reps)
    # The enrichment overlap statistic is *discrete*, so the (1 + #ge)/(B + 1)
    # p-value is **super-uniform** (conservative) under the null rather than
    # continuous-uniform — a K-S test against continuous Uniform(0, 1)
    # over-rejects on the discrete lattice. The operative calibration property
    # is therefore Type-I <= nominal (both arms); the K-S p is retained as a
    # reported supplementary diagnostic, not a hard gate. Paired with the
    # positive control's demonstrated power, Type-I <= nominal is the full
    # "calibrated and powered" picture.
    passed = bool(ti_ns <= tol and ti_se <= tol)
    return ti_ns, ti_se, tol, passed


# ---------------------------------------------------------------------------
# Type-I (null-path) control
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TypeIResult:
    """Null-path Type-I result for the two arms.

    Attributes
    ----------
    null_substrate_ks_p, shuffled_event_ks_p
        K–S p-value against Uniform(0, 1) of the per-rep enrichment p-values,
        for the null-substrate arm (fresh null scores + fixed events) and the
        shuffled-event arm (fixed scores + ToD-preserving date-permuted events).
        **Reported diagnostic only** — the enrichment overlap statistic is
        discrete, so its bootstrap p is super-uniform (conservative) and this
        K-S against continuous uniform over-rejects; it does not gate ``passed``.
    null_substrate_type_i, shuffled_event_type_i
        Fraction of reps with enrichment p < ``alpha`` — the empirical Type-I
        rate, which must sit ≤ ``alpha`` within Monte-Carlo tolerance.
    measured_fp_rate
        The null-substrate empirical Type-I rate — the **measured FP rate**
        reported against the nominal 0.01 for the stated-not-derived 0.01
        constant (the amendment constant-principles clause).
    passed
        ``True`` iff both arms' empirical Type-I rates are within
        ``alpha + 3 SE`` (the operative property for the discrete statistic;
        the K-S diagnostics are reported but not gated).
    """

    null_substrate_ks_p: float
    shuffled_event_ks_p: float
    null_substrate_type_i: float
    shuffled_event_type_i: float
    alpha: float
    n_reps: int
    measured_fp_rate: float
    passed: bool


def run_phase4_type_i_control(
    *,
    n_windows: int = 2880,
    stride_seconds: int = 300,
    window_seconds: int = 900,
    event_window_seconds: int = 900,
    n_events: int = 20,
    top_k: int = 60,
    block_length_seconds: int = 300,
    n_reps: int = 40,
    n_resamples: int = 2000,
    alpha: float = _ALPHA_TYPE_I,
    seed: int = RNG_SEED,
) -> TypeIResult:
    """§6.8.5 (a): enrichment Type-I on a null path against a fixed event calendar.

    Both arms produce a vector of per-rep enrichment p-values that must be
    Uniform(0, 1): **null-substrate** (fresh null scores each rep, fixed
    events) and **shuffled-event** (one fixed score series, events
    ToD-preservingly date-permuted each rep — the date moves, the clock-hour is
    intrinsic to the event window). A Type-I failure demotes the dependent
    outcomes per §10.
    """
    ss = np.random.SeedSequence(seed)
    rng = np.random.default_rng(ss)
    n_days = max(1, n_windows // _WINDOWS_PER_DAY)

    event_positions = sorted(int(x) for x in rng.choice(n_windows, size=n_events, replace=False))
    fixed_frame = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng)
    fixed_events = _events_at(
        event_positions, fixed_frame, event_window_seconds=event_window_seconds
    )
    clock_of = [pos % _WINDOWS_PER_DAY for pos in event_positions]

    p_null_substrate: list[float] = []
    p_shuffled_event: list[float] = []
    for _ in range(n_reps):
        # Arm 1 — fresh null scores each rep, fixed events.
        frame = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng)
        p_null_substrate.append(
            _enrichment_p(
                frame,
                fixed_events,
                block_length_seconds=block_length_seconds,
                top_k=top_k,
                window_seconds=window_seconds,
                stride_seconds=stride_seconds,
                n_resamples=n_resamples,
                seed=int(rng.integers(1, 2**31)),
            )
        )
        # Arm 2 — fixed scores, ToD-preserving date-permuted events (new day,
        # same clock-hour). Independent of the score series → null.
        perm_days = rng.integers(0, n_days, size=n_events)
        permuted = sorted(
            min(n_windows - 1, int(d) * _WINDOWS_PER_DAY + h)
            for d, h in zip(perm_days, clock_of, strict=True)
        )
        ev = _events_at(permuted, fixed_frame, event_window_seconds=event_window_seconds)
        p_shuffled_event.append(
            _enrichment_p(
                fixed_frame,
                ev,
                block_length_seconds=block_length_seconds,
                top_k=top_k,
                window_seconds=window_seconds,
                stride_seconds=stride_seconds,
                n_resamples=n_resamples,
                seed=int(rng.integers(1, 2**31)),
            )
        )

    ks_ns = ks_uniformity_test(np.asarray(p_null_substrate))
    ks_se = ks_uniformity_test(np.asarray(p_shuffled_event))
    ti_ns, ti_se, _tol, passed = _type_i_verdict(
        p_null_substrate, p_shuffled_event, alpha=alpha, n_reps=n_reps
    )
    return TypeIResult(
        null_substrate_ks_p=float(ks_ns.p_value),
        shuffled_event_ks_p=float(ks_se.p_value),
        null_substrate_type_i=ti_ns,
        shuffled_event_type_i=ti_se,
        alpha=float(alpha),
        n_reps=int(n_reps),
        measured_fp_rate=ti_ns,
        passed=passed,
    )


# ---------------------------------------------------------------------------
# Positive control (two generators) + recall equality + ToD-matched arm
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PositiveControlResult:
    """Two-generator discrimination, recall equality, curves, and the ToD arm.

    Attributes
    ----------
    power_aligned, power_independent
        ``magnitude → detection rate`` for event-aligned (gen 1) and
        event-independent (gen 2) injections. gen 1 must rise to power; gen 2
        must stay at the nominal level (the load-bearing null).
    power_vs_k
        ``top_k → detection rate`` for the event-aligned injection at the top
        magnitude — the operating-point curve behind k = 500.
    recall_aligned, recall_independent, recall_equal
        Fraction of injected windows landing in the top-k, per placement, at
        the top magnitude; ``recall_equal`` iff they agree within tolerance
        (equal recall localises the discrimination in the enrichment step).
    tod_matched_p_plain, tod_matched_p_todpreserving
        Enrichment p for diurnal scores against time-of-day-clustered events,
        under the plain moving-block null vs the ToD-preserving day-permutation
        null. The confound shows as ``p_plain < alpha`` (spurious) cured by
        ``p_todpreserving >= alpha``.
    discrimination_passed
        ``True`` iff gen 1 reaches ``target_power``, gen 2 stays null, and
        recall is equal — the {O1-conjunct / O3 / O5} discrimination.
    """

    power_aligned: Mapping[float, float]
    power_independent: Mapping[float, float]
    power_vs_k: Mapping[int, float]
    recall_aligned: float
    recall_independent: float
    recall_equal: bool
    tod_matched_p_plain: float
    tod_matched_p_todpreserving: float
    discrimination_passed: bool
    alpha: float
    target_power: float


def _recall(frame: pd.DataFrame, positions: Sequence[int], *, top_k: int) -> float:
    """Fraction of ``positions`` whose window lands in the top-k of ``frame``."""
    if not positions:
        return 0.0
    from gcpsig.anomaly.enrichment import select_top_k  # deferred: see module header
    from gcpsig.anomaly.rank import run_rank

    top_starts = set(select_top_k(run_rank(frame), top_k=top_k)["window_start"].tolist())
    starts = frame["window_start"]
    return float(sum(1 for p in positions if starts.iloc[p] in top_starts) / len(positions))


def _event_masks(
    frame: pd.DataFrame, events: Sequence[EventWindow], *, window_seconds: int
) -> npt.NDArray[np.bool_]:
    """``(n_events, n_windows)`` bool overlap masks (grouped by distinct id)."""
    starts = frame["window_start"]
    ends = starts + pd.Timedelta(seconds=window_seconds)
    grouped: dict[int, list[EventWindow]] = {}
    for ew in events:
        grouped.setdefault(ew.event_id, []).append(ew)
    masks = np.zeros((len(grouped), len(frame)), dtype=bool)
    for i, intervals in enumerate(grouped.values()):
        for iv in intervals:
            masks[i] |= ((starts < iv.end) & (ends > iv.start)).to_numpy()
    return masks


def _tod_preserving_null(
    scores: npt.NDArray[np.float64],
    event_masks: npt.NDArray[np.bool_],
    *,
    top_k: int,
    n_resamples: int,
    rng: np.random.Generator,
) -> npt.NDArray[np.int64]:
    """Day-permutation overlap null: preserves clock-hour, randomises date.

    Reshapes the score series into ``(n_days, _WINDOWS_PER_DAY)`` and permutes
    the *day* axis each resample — each clock-hour column keeps its own scores,
    so a diurnal concentration of high scores is preserved while the date
    alignment to events is randomised (the ToD-preserving §6.8.2 analogue).
    """
    usable = (scores.size // _WINDOWS_PER_DAY) * _WINDOWS_PER_DAY
    n_days = usable // _WINDOWS_PER_DAY
    grid = scores[:usable].reshape(n_days, _WINDOWS_PER_DAY)
    masks = event_masks[:, :usable]
    actual_top_k = min(top_k, usable)
    counts = np.empty(n_resamples, dtype=np.int64)
    for b in range(n_resamples):
        resampled = grid[rng.permutation(n_days)].ravel()
        top_idx = np.argpartition(-resampled, actual_top_k - 1)[:actual_top_k]
        top_mask = np.zeros(usable, dtype=bool)
        top_mask[top_idx] = True
        counts[b] = int((masks & top_mask[np.newaxis, :]).any(axis=1).sum())
    return counts


def run_phase4_positive_control(
    *,
    n_windows: int = 2880,
    stride_seconds: int = 300,
    window_seconds: int = 900,
    event_window_seconds: int = 900,
    n_events: int = 20,
    top_k: int = 60,
    k_grid: Sequence[int] = (20, 40, 60, 120),
    magnitude_grid: Sequence[float] = (0.0, 1.0, 2.0, 4.0),
    block_length_seconds: int = 300,
    n_reps: int = 30,
    n_resamples: int = 2000,
    target_power: float = 0.80,
    tod_diurnal_amp: float = 3.5,
    alpha: float = _ALPHA_TYPE_I,
    seed: int = RNG_SEED,
) -> PositiveControlResult:
    """§6.8.5 (b): the two-generator discrimination, recall equality, curves, ToD arm.

    The gen-1/gen-2 discrimination and the curves use a **non-diurnal** null
    base (isolating the alignment effect); the ToD-matched arm uses a
    **diurnal** base with time-of-day-clustered events (the confound).
    """
    ss = np.random.SeedSequence(seed)
    rng = np.random.default_rng(ss)

    event_positions = sorted(int(x) for x in rng.choice(n_windows, size=n_events, replace=False))
    avoid = set(event_positions)
    non_event = [i for i in range(n_windows) if i not in avoid]
    base = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng)
    events = _events_at(event_positions, base, event_window_seconds=event_window_seconds)

    sorted_mags = sorted(float(m) for m in magnitude_grid)
    top_mag = sorted_mags[-1]

    def _enriched(frame: pd.DataFrame, evs: Sequence[EventWindow], k: int) -> bool:
        # Detection is the §6.6 verdict — p < 0.01 AND the event-hit odds ratio ≥ 10 — not the
        # p-value alone. Under the retired precision multiplier the two coincided, because the
        # effect-size bar could never bind; since amendment 2026-09-19 it can, and a positive
        # control that counted p alone would measure a rule that is no longer the decision.
        verdict = _enrichment_verdict(
            frame,
            evs,
            block_length_seconds=block_length_seconds,
            top_k=k,
            window_seconds=window_seconds,
            stride_seconds=stride_seconds,
            n_resamples=n_resamples,
            seed=int(rng.integers(1, 2**31)),
        )
        return bool(verdict.verdict_zone == "enriched")

    power_aligned: dict[float, float] = {}
    power_independent: dict[float, float] = {}
    for mag in sorted_mags:
        det_a = det_i = 0
        for _ in range(n_reps):
            frame = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng)
            indep = sorted(int(x) for x in rng.choice(non_event, size=n_events, replace=False))
            det_a += _enriched(_inject(frame, event_positions, mag), events, top_k)
            det_i += _enriched(_inject(frame, indep, mag), events, top_k)
        power_aligned[mag] = det_a / n_reps
        power_independent[mag] = det_i / n_reps

    power_vs_k: dict[int, float] = {}
    for k in sorted(int(k) for k in k_grid):
        det = 0
        for _ in range(n_reps):
            frame = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng)
            det += _enriched(_inject(frame, event_positions, top_mag), events, k)
        power_vs_k[k] = det / n_reps

    rec_a: list[float] = []
    rec_i: list[float] = []
    for _ in range(n_reps):
        frame = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng)
        indep = sorted(int(x) for x in rng.choice(non_event, size=n_events, replace=False))
        rec_a.append(
            _recall(_inject(frame, event_positions, top_mag), event_positions, top_k=top_k)
        )
        rec_i.append(_recall(_inject(frame, indep, top_mag), indep, top_k=top_k))
    recall_aligned = float(np.mean(rec_a))
    recall_independent = float(np.mean(rec_i))
    se = float(np.sqrt(np.var(rec_a) / n_reps + np.var(rec_i) / n_reps))
    recall_equal = abs(recall_aligned - recall_independent) <= max(3.0 * se, 0.05)

    # ToD-matched arm: diurnal scores + events clustered at the diurnal-peak
    # clock-hours across all days.
    tod_frame = _score_frame(
        n_windows, stride_seconds=stride_seconds, rng=rng, diurnal_amp=tod_diurnal_amp
    )
    n_days = max(1, n_windows // _WINDOWS_PER_DAY)
    peak_hours = list(range(_DIURNAL_PEAK - 2, _DIURNAL_PEAK + 3))
    tod_positions = [
        d * _WINDOWS_PER_DAY + h
        for d in range(n_days)
        for h in peak_hours
        if d * _WINDOWS_PER_DAY + h < n_windows
    ]
    tod_events = _events_at(tod_positions, tod_frame, event_window_seconds=event_window_seconds)
    from gcpsig.anomaly.enrichment import (  # deferred: see module header
        bootstrap_enrichment_null,
        count_event_overlaps,
        select_top_k,
    )
    from gcpsig.anomaly.rank import run_rank

    observed = count_event_overlaps(
        select_top_k(run_rank(tod_frame), top_k=top_k), tod_events, window_seconds=window_seconds
    )
    plain_null = bootstrap_enrichment_null(
        tod_frame,
        tod_events,
        block_length=max(1, block_length_seconds // stride_seconds),
        top_k=top_k,
        window_seconds=window_seconds,
        n_resamples=n_resamples,
        seed=int(rng.integers(1, 2**31)),
    )
    p_plain = _phipson_smyth_p(observed, plain_null)
    masks = _event_masks(tod_frame, tod_events, window_seconds=window_seconds)
    tod_null = _tod_preserving_null(
        tod_frame["score"].to_numpy(dtype=np.float64),
        masks,
        top_k=top_k,
        n_resamples=n_resamples,
        rng=np.random.default_rng(int(rng.integers(1, 2**31))),
    )
    p_tod = _phipson_smyth_p(observed, tod_null)

    tol = _type_i_tolerance(alpha, n_reps)
    gen1_powered = power_aligned.get(top_mag, 0.0) >= target_power
    gen2_null = power_independent.get(top_mag, 1.0) <= tol
    discrimination_passed = bool(gen1_powered and gen2_null and recall_equal)

    return PositiveControlResult(
        power_aligned=power_aligned,
        power_independent=power_independent,
        power_vs_k=power_vs_k,
        recall_aligned=recall_aligned,
        recall_independent=recall_independent,
        recall_equal=bool(recall_equal),
        tod_matched_p_plain=float(p_plain),
        tod_matched_p_todpreserving=float(p_tod),
        discrimination_passed=discrimination_passed,
        alpha=float(alpha),
        target_power=float(target_power),
    )


# ---------------------------------------------------------------------------
# Diurnality diagnostic
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DiurnalityResult:
    """Diurnal-structure diagnostic on the anomaly-score series.

    Attributes
    ----------
    acf_at_period
        Empirical ACF of the score series at the 24 h (``_WINDOWS_PER_DAY``)
        lag. Above ``diurnal_threshold`` flags diurnal structure.
    diurnal_present
        ``True`` iff diurnal structure is detected.
    primary_null
        ``"tod_preserving"`` when diurnal structure is present (the §6.6
        conditional rule promotes it), else ``"plain"``.
    """

    acf_at_period: float
    diurnal_present: bool
    primary_null: str
    diurnal_threshold: float


def run_phase4_diurnality_diagnostic(
    *,
    n_windows: int = 2880,
    stride_seconds: int = 300,
    diurnal_amp: float = 1.0,
    diurnal_threshold: float = 0.1,
    seed: int = RNG_SEED,
) -> DiurnalityResult:
    """§6.8.5 (c): measure the score series' diurnal structure; pick the primary null.

    A positive finding promotes the ToD-preserving enrichment null to primary
    (§6.6 conditional rule, pre-committed in the amendment). Run on a synthetic
    null with diurnal network composition (``diurnal_amp > 0``); the
    pseudorandom stream is wired later (archive-gated).
    """
    rng = np.random.default_rng(seed)
    x = _score_frame(n_windows, stride_seconds=stride_seconds, rng=rng, diurnal_amp=diurnal_amp)[
        "score"
    ].to_numpy(dtype=np.float64)
    centred = x - x.mean()
    lag = _WINDOWS_PER_DAY
    acf = float(np.dot(centred[:-lag], centred[lag:]) / np.dot(centred, centred))
    present = abs(acf) >= diurnal_threshold
    return DiurnalityResult(
        acf_at_period=acf,
        diurnal_present=bool(present),
        primary_null="tod_preserving" if present else "plain",
        diurnal_threshold=float(diurnal_threshold),
    )


# ---------------------------------------------------------------------------
# Composed control + verdict
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Phase4EnrichmentControlResult:
    """Composed §6.8.5 verdict — Type-I + positive + diurnality.

    ``passed`` iff the Type-I control **and** the positive-control
    discrimination both pass; the diurnality diagnostic is reported (it selects
    the primary null) but does not gate ``passed`` (a diurnal/detectability
    finding is a reported result, not a calibration failure — the §6.8
    generator-(v) precedent). ``synthetic_stand_in`` is ``True`` here; the
    aggregator refuses lock-in until re-run with ``False``.
    """

    type_i: TypeIResult
    positive: PositiveControlResult
    diurnality: DiurnalityResult
    passed: bool
    failure_reason: str | None
    synthetic_stand_in: bool
    criterion: Mapping[str, Any]
    config_echo: Mapping[str, Any] = field(default_factory=dict)


def run_phase4_enrichment_control(
    *,
    synthetic_stand_in: bool = True,
    n_windows: int = 2880,
    stride_seconds: int = 300,
    window_seconds: int = 900,
    event_window_seconds: int = 900,
    n_events: int = 20,
    top_k: int = 60,
    k_grid: Sequence[int] = (20, 40, 60, 120),
    magnitude_grid: Sequence[float] = (0.0, 1.0, 2.0, 4.0),
    block_length_seconds: int = 300,
    n_reps: int = 30,
    n_resamples: int = 2000,
    target_power: float = 0.80,
    alpha: float = _ALPHA_TYPE_I,
    seed: int = RNG_SEED,
) -> Phase4EnrichmentControlResult:
    """Run the three §6.8.5 sub-analyses and compose the aggregator verdict."""
    type_i = run_phase4_type_i_control(
        n_windows=n_windows,
        stride_seconds=stride_seconds,
        window_seconds=window_seconds,
        event_window_seconds=event_window_seconds,
        n_events=n_events,
        top_k=top_k,
        block_length_seconds=block_length_seconds,
        n_reps=n_reps,
        n_resamples=n_resamples,
        alpha=alpha,
        seed=seed,
    )
    positive = run_phase4_positive_control(
        n_windows=n_windows,
        stride_seconds=stride_seconds,
        window_seconds=window_seconds,
        event_window_seconds=event_window_seconds,
        n_events=n_events,
        top_k=top_k,
        k_grid=k_grid,
        magnitude_grid=magnitude_grid,
        block_length_seconds=block_length_seconds,
        n_reps=n_reps,
        n_resamples=n_resamples,
        target_power=target_power,
        alpha=alpha,
        seed=seed + 1,
    )
    diurnality = run_phase4_diurnality_diagnostic(
        n_windows=n_windows, stride_seconds=stride_seconds, seed=seed + 2
    )

    passed = type_i.passed and positive.discrimination_passed
    reasons: list[str] = []
    if not type_i.passed:
        reasons.append(
            f"Type-I not uniform / above nominal (null-substrate KS p="
            f"{type_i.null_substrate_ks_p:.3g}, rate={type_i.null_substrate_type_i:.3g})"
        )
    if not positive.discrimination_passed:
        top_mag = max(positive.power_aligned)
        reasons.append(
            f"discrimination shortfall (gen1 power@{top_mag}="
            f"{positive.power_aligned[top_mag]:.2g}, gen2="
            f"{positive.power_independent[top_mag]:.2g}, recall_equal={positive.recall_equal})"
        )
    failure_reason = "; ".join(reasons) if reasons else None

    criterion: dict[str, Any] = {
        "name": "§6.8.5 Phase-4 enrichment control",
        "rules": {
            "type_i": "enrichment p ~ Uniform(0,1) and empirical Type-I <= alpha, both arms",
            "positive": (
                "gen1 (event-aligned) power >= target_power AND gen2 (event-independent) null "
                "AND scan-recall(gen1) ~ scan-recall(gen2) (label-blind ranking)"
            ),
            "diurnality": "ACF at 24h >= threshold -> ToD-preserving null primary (reported, not gating)",
            "constants": (
                "k registry-size-matched + power-vs-k operating point; 10x practical floor; "
                "0.01 stated-not-derived, measured FP reported"
            ),
        },
        "type_i": {
            "null_substrate_ks_p": type_i.null_substrate_ks_p,
            "shuffled_event_ks_p": type_i.shuffled_event_ks_p,
            "null_substrate_type_i": type_i.null_substrate_type_i,
            "shuffled_event_type_i": type_i.shuffled_event_type_i,
            "measured_fp_rate_vs_nominal_0p01": type_i.measured_fp_rate,
        },
        "positive": {
            "power_aligned": {str(k): v for k, v in positive.power_aligned.items()},
            "power_independent": {str(k): v for k, v in positive.power_independent.items()},
            "power_vs_k": {str(k): v for k, v in positive.power_vs_k.items()},
            "recall_aligned": positive.recall_aligned,
            "recall_independent": positive.recall_independent,
            "recall_equal": positive.recall_equal,
            "tod_matched_p_plain": positive.tod_matched_p_plain,
            "tod_matched_p_todpreserving": positive.tod_matched_p_todpreserving,
        },
        "diurnality": {
            "acf_at_period": diurnality.acf_at_period,
            "diurnal_present": diurnality.diurnal_present,
            "primary_null": diurnality.primary_null,
        },
    }
    config_echo: dict[str, Any] = {
        "synthetic_stand_in": bool(synthetic_stand_in),
        "seed": int(seed),
        "n_resamples": int(n_resamples),
        "n_reps": int(n_reps),
        "top_k": int(top_k),
        "block_length_seconds": int(block_length_seconds),
        "alpha": float(alpha),
        "target_power": float(target_power),
        "magnitude_grid": [float(m) for m in magnitude_grid],
        "k_grid": [int(k) for k in k_grid],
    }
    return Phase4EnrichmentControlResult(
        type_i=type_i,
        positive=positive,
        diurnality=diurnality,
        passed=bool(passed),
        failure_reason=failure_reason,
        synthetic_stand_in=bool(synthetic_stand_in),
        criterion=criterion,
        config_echo=config_echo,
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
