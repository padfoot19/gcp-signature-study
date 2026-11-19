"""The confirmatory tree under a true effect, with Test D and the §6.8.6 gate run, not assumed.

**Why.** The tree's false-positive rate is measured (``docs/phase6_diagnostics.md`` 2026-10-10, 1.6%).
Its power is not. Every power gate of the protocol reads one test at α = 0.05, while a positive
verdict needs §7.2's conjunction, and two of its conjuncts have never been run on an effect:
Test D (§6.4), which caps a rejection at Outcome 3 unless the p-value keeps its band under all 12
perturbations, and the genuineness gate (§6.8.6), which sends one to Outcome 7. The routing the
amendments of 2026-11-12 and 2026-11-14 (third entry) owe before lock takes both as passed. The
owner asked on 2026-11-15, after the replication set's removal, whether other sound rules fail to
fire at the GCP's scale; this measures the two that looked likeliest, and the tree around them.

**Design.** Ten cells of 400 replicates. A replicate is one synthetic main set at §9.2's geometry:
450 events against 4,500 baselines, N = 30, T = 900 s, τ_s = 3 s, L = 5, c = 0.5, B = 10,000, so the
provisional floors apply. Each event is drawn over the 4,500 s Test D reads, from 1,800 s before
its T-window to 1,800 s after, as generator (ii) with a correlation that depends on the second:

- ``null``: no effect. The control.
- ``window``: ρ in the analysed 900 s and nowhere else, at 1 and 2 times ρ_w. This is §6.8.7's
  anchor as it is defined: the whole per-event Z₀ inside the T-window.
- ``event``: the claimed per-event total spread evenly over the event's registered seconds,
  ρ_e = Z₀ / ((N − 1)·√(S_e / 2)) on each, at 1, 2 and 4 times. S_e and the placement of the
  registered seconds about the T-window are those of 450 events of the registered calendar.
- ``span``: ρ at every second Test D reads, at 1, 1.5, 2 and 3 times ρ_w. For the median 4-hour
  event this is a per-event Z near 1.3, four times the claim; it is the shape Test D favours.

**A replicate.**

1. Tests A and B and Phase 5 on the unperturbed contrast, by the set-level engine's own
   ``replicate_outcome``.
2. Where Test A's p is under 0.05, the only place the next three can change the outcome:
   - **Test D.** Each of §6.4's 12 perturbed windows is cut from the event spans where production
     ``test_d`` places it, and contrasted with 4,500 baselines of its own duration drawn for it
     (§6.4: freshly matched at every perturbation). The band rule is ``test_d._p_value_band``,
     §6.4's criterion until amendment 2026-11-18.
   - **The gate.** Production ``genuineness_gate`` over the full pre-named roster, its verdict
     read against the floor as §6.8.6 stood until amendment 2026-11-19, second entry
     (:func:`floor_reading`; the amendment reads the share of the effect a removal leaves): 30
     eggs, the
     calendar years of the 450 events, the leverage decile, the count and integrity tertiles and
     the integrity sliver.
   - **The §7.6 locus**, by production ``classify_level_locus`` on production Test B's readout.
3. Test C's AUC, by production ``run_test_c_on_features``, on every null-cell replicate, on the
   first 50 of every other cell, and wherever it decides §7.2's class (Test A clean or marginal
   and Test B not clean).

**Reading, fixed here before any replicate.** For each cell, of its 400 replicates:

1. the share in each §7.2 verdict with Test D as run: strong rejection, suggestive confirmation,
   fragile signal, no rejection;
2. the share of Test A rejections (p < 0.05) that Test D reads robust, and each perturbation's
   share of band changes;
3. the gate's verdict among those rejections;
4. the §7.4 outcome by production ``assemble_base_outcome``, with §6.6's enrichment present and
   absent, since no synthetic set has an archive to scan (amendment 2026-11-14, third entry).

The protocol's own power target is 0.80. A cell is read as reaching a positive verdict when strong
rejection and suggestive confirmation together hold at least 0.80 of its replicates. Each share is
reported with its Wilson interval. This measures; it moves no cut, and what follows from it is the
owner's decision, by a dated amendment of its own.

**Modelling choices, each stated because it bears on the result.**

- *Baselines.* Each contrast draws its own. Production matches afresh at every perturbation.
- *The gate's leave-outs.* A window subset leaves with its events' baselines. An egg leaves the
  events' network path; the baselines' features are kept, since 29 null eggs have the law of 30
  (the 2026-10-30 measurement's choice). Fresh baselines per leave-out would only add triggers.
- *The integrity metrics* are independent uniform draws, as a uniform effect's are, so the sliver is
  a random 15 windows.
- *Events are Gaussian* in an effect cell, as generator (ii) is, in every second; baselines and the
  null cell's events are the binomial null. The engine's recorded calibrations are the same.
- *Test C's p* is read against the null cell's AUCs, as amendment 2026-11-14 (third entry) reads
  it, at a resolution of one in the null cell's count. A null-cell replicate is read against the
  others.
- *The §7.1 interval* is not built, so p ≥ 0.20 is read as the clean null. It separates Outcome 2
  from Outcome 11 and moves no rejection.
- *450 events* are a seeded draw of the calendar's 465 accepted ones.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_tree_power.py plan --calendar calendar.json --out plan.json
    python scripts/study1_tree_power.py count --plan plan.json
    python scripts/study1_tree_power.py task --plan plan.json --index 0 --out records/
    python scripts/study1_tree_power.py compose --plan plan.json --records records/ --out tree.json

``plan --pilot N`` writes a plan of N replicates a cell, and ``count`` prints a plan's tasks.

References
----------
- ``docs/pre_registration.md`` §5.3, §6.4, §6.8.6, §6.8.7, §7.1, §7.2, §7.4, §7.6.
- ``docs/phase3_diagnostics.md`` 2026-10-07 (Test D's bands); ``docs/phase6_diagnostics.md``
  2026-10-10 (the tree under the null), 2026-10-30 (the gate at §9.2's geometry), 2026-11-16
  (this measurement's pilot) and 2026-11-16, second entry (its result).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_MEAN
from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.genuineness import (
    N_INTEGRITY_METRICS,
    N_TERTILES,
    GateVerdict,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    run_provenance,
    start_state,
    unmoved,
)
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    EVENT_SET_INJECTION,
    ReplicateDraws,
    ReplicateOutcome,
    _ReplicateSpec,
    _simulate_group,
    replicate_outcome,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import (
    _generate_window_trial_sums,
    _windows_from_trial_sums,
)
from gcpsig.controls.synthetic import _TRIAL_THEORETICAL_STD, MeanShiftGenerator
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, stack_window_features
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window, centred_window_start
from gcpsig.supervised import test_d
from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.level_locus import LEVEL_LOCUS_C, LevelLocus, classify_level_locus
from gcpsig.supervised.outcome import (
    GenuinenessGate,
    OutcomeInputs,
    Phase5Resolution,
    assemble_base_outcome,
    read_phase5,
)
from gcpsig.supervised.test_b import run_test_b_on_features
from gcpsig.supervised.test_c import run_test_c_on_features

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111501
#: The c §9.1's provisional selection holds, and the c §7.6 is read at.
C_PHI: Final[float] = LEVEL_LOCUS_C
#: §9.2's provisional threshold, §6.3's AUC floor and §6.7's Phase-5 floor (2026-08-24 re-run).
EFFECT_THRESHOLD: Final[float] = 2.587e-4
AUC_FLOOR: Final[float] = 0.540
P5_FLOOR: Final[float] = 2.239e-3
#: The level Test D, the gate and the locus are run under: §7.1's marginal cut.
ALPHA: Final[float] = 0.05
#: The protocol's power target, which the reading holds a positive verdict to.
TARGET: Final[float] = 0.80
#: Seconds Test D's start shifts reach either side of the T-window (§6.4: ±30 minutes).
REACH: Final[int] = 1_800
REPLICATES: Final[int] = 400
#: Replicates a task: about two hours at the pilot's upper figure.
BLOCK: Final[int] = 5
#: The first replicates of an effect cell on which Test C runs whatever the other tests read.
C_UNCONDITIONAL: Final[int] = 50
#: The locus reads Test B's observed shares, never a p-value, so its permutations are few.
LOCUS_B: Final[int] = 20
LOCUS_REASON: Final[str] = (
    "§7.6 locus readout: observed level, odd and persistence shares only; Test B's p-values are "
    "read on Test A's own B = 10,000 permutations"
)
#: Shape and multiple of each cell. A multiple is of ρ_w for ``window`` and ``span`` and of each
#: event's own ρ_e for ``event``.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("window_1", "window", 1.0),
    ("window_2", "window", 2.0),
    ("event_1", "event", 1.0),
    ("event_2", "event", 2.0),
    ("event_4", "event", 4.0),
    ("span_1", "span", 1.0),
    ("span_1.5", "span", 1.5),
    ("span_2", "span", 2.0),
    ("span_3", "span", 3.0),
)
#: Seconds of the ``edge`` shape: the smallest start shift §6.4 makes, so the shift removes it.
EDGE_SECONDS: Final[int] = 60
#: The boundary shapes: which end of the T-window each sits at, and how many seconds it fills.
EDGES: Final[Mapping[str, tuple[str, int]]] = {
    "edge": ("first", EDGE_SECONDS),
    "trail": ("last", EDGE_SECONDS),
    "lead_120": ("first", 120),
    "lead_180": ("first", 180),
    "lead_300": ("first", 300),
}
#: A replicate's seed children, in the order they are spawned.
_N_FIXED_SEEDS: Final[int] = 6
REJECTIONS: Final[frozenset[Verdict]] = frozenset(
    {Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION, Verdict.FRAGILE_SIGNAL}
)
POSITIVE: Final[tuple[str, ...]] = (
    Verdict.STRONG_REJECTION.value,
    Verdict.SUGGESTIVE_CONFIRMATION.value,
)
NO_REJECTION: Final[str] = "no_rejection"


@dataclass(frozen=True)
class Geometry:
    """One replicate's size. The default is §9.2's, at which the floors were measured."""

    m_events: int = DEFAULT_M_EVENTS
    n_baseline_per_event: int = DEFAULT_N_BASELINE_PER_EVENT
    n_eggs: int = DEFAULT_N_CAL
    T_seconds: int = DEFAULT_T_SECONDS
    depth: int = HEADLINE_DEPTH
    B: int = B_PREREG
    tau: int = SUBPATH_TAU_HEADLINE
    chunk_size: int = DEFAULT_CHUNK_SIZE

    @property
    def span_seconds(self) -> int:
        """Seconds drawn per event: the T-window and Test D's reach either side."""
        return self.T_seconds + 2 * REACH


REGISTERED: Final[Geometry] = Geometry()


@dataclass(frozen=True)
class EventProfile:
    """One event of the calendar, as the ``event`` shape needs it."""

    event_id: int
    #: The calendar year of its T-window's start, the gate's temporal axis.
    year: int
    #: S_e: its registered seconds, over all its windows.
    registered_seconds: int
    #: Its registered seconds inside the drawn span, as ``[first, end)`` in span seconds.
    segments: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class TreeTask:
    """One block of replicates of one cell."""

    cell: str
    first: int
    count: int

    @property
    def name(self) -> str:
        """The record's file stem."""
        return f"{self.cell}_r{self.first:04d}"


def perturbed_spans(geometry: Geometry) -> dict[str, tuple[int, int]]:
    """Return each §6.4 perturbation's ``(start, duration)`` in span seconds, by production's rule.

    One synthetic window of T seconds is handed to ``test_d._perturbed_span``, the function Test D
    places its windows with, so this script holds no copy of the placement.

    Raises
    ------
    ValueError
        If a perturbed window leaves the drawn span, or its duration does not divide by τ_s.
    """
    blank = np.full((geometry.T_seconds, 1, 1), TRIAL_THEORETICAL_MEAN, dtype=np.float32)
    (window,) = _windows_from_trial_sums(blank)
    spans = {}
    for label, (kind, magnitude) in test_d._PERTURBATIONS.items():
        start, duration = test_d._perturbed_span(window, kind, magnitude)
        first = REACH + round((start - window.t_start).total_seconds())
        if first < 0 or first + duration > geometry.span_seconds or duration % geometry.tau:
            raise ValueError(f"{label} reads [{first}, {first + duration}) of the drawn span")
        spans[label] = (first, int(duration))
    return spans


def event_profiles(
    calendar: Sequence[EventWindow], geometry: Geometry, *, seed: int = SEED
) -> tuple[EventProfile, ...]:
    """Return the profiles of ``geometry.m_events`` events drawn from ``calendar``, in its order.

    An event's T-window is placed by §5.3's rule (``centred_window_start``), and the span runs from
    ``REACH`` seconds before it. The draw is seeded and without replacement.

    Raises
    ------
    ValueError
        If the calendar holds fewer events than the geometry asks for.
    """
    by_event: dict[int, list[EventWindow]] = {}
    for window in calendar:
        by_event.setdefault(window.event_id, []).append(window)
    ids = sorted(by_event)
    if len(ids) < geometry.m_events:
        raise ValueError(f"the calendar holds {len(ids)} events, not {geometry.m_events}")
    rng = np.random.default_rng([seed, 0])
    chosen = sorted(rng.choice(len(ids), size=geometry.m_events, replace=False).tolist())
    one = timedelta(seconds=1)
    profiles = []
    for index in chosen:
        windows = by_event[ids[index]]
        t_start = centred_window_start(
            [(w.start, w.end - one) for w in windows], geometry.T_seconds
        )
        origin = t_start - timedelta(seconds=REACH)
        segments = []
        for w in sorted(windows, key=lambda w: (w.start, w.end)):
            first = max(0, round((w.start - origin).total_seconds()))
            end = min(geometry.span_seconds, round((w.end - origin).total_seconds()))
            if first < end:
                segments.append((first, end))
        profiles.append(
            EventProfile(
                event_id=ids[index],
                year=t_start.astimezone(timezone.utc).year,
                registered_seconds=sum(round((w.end - w.start).total_seconds()) for w in windows),
                segments=tuple(segments),
            )
        )
    return tuple(profiles)


def rho_profile(shape: str, multiple: float, profile: EventProfile, geometry: Geometry) -> F64:
    """Return one event's correlation at each second of its span.

    Raises
    ------
    ValueError
        If the shape is not one of the design's.
    """
    rho = np.zeros(geometry.span_seconds, dtype=np.float64)
    rho_w = rho_window_equivalent(geometry.n_eggs, float(geometry.T_seconds))
    if shape == "null":
        return rho
    if shape == "window":
        rho[REACH : REACH + geometry.T_seconds] = multiple * rho_w
    elif shape == "span":
        rho[:] = multiple * rho_w
    elif shape == "event":
        level = multiple * rho_window_equivalent(geometry.n_eggs, float(profile.registered_seconds))
        for first, end in profile.segments:
            rho[first:end] = level
    elif shape in EDGES:
        # The window shape's total in the seconds at one end of the T-window: what a boundary
        # artefact is. No cell of this script draws one; the Test D rule drivers do.
        side, seconds = EDGES[shape]
        if not 0 < seconds <= geometry.T_seconds:
            raise ValueError(f"an edge of {seconds} s in a window of {geometry.T_seconds} s")
        start = REACH if side == "first" else REACH + geometry.T_seconds - seconds
        rho[start : start + seconds] = multiple * rho_w * geometry.T_seconds / seconds
    else:
        raise ValueError(f"unknown shape {shape!r}")
    return rho


def event_weights(pattern: str | None, profiles: Sequence[EventProfile]) -> F64:
    """Return each event's multiplier of a shape's effect under an event-level pattern.

    A shape names a pattern after ``@``. With none, every event carries the shape and each weight
    is 1. ``every_k`` puts the whole set's total in every k-th event of the calendar's order,
    each at ``m / (events carrying)`` times the shape. ``year_Y`` puts the shape in the events of
    calendar year Y, at weight 1, and in no other.

    Raises
    ------
    ValueError
        If the pattern is not one of these, its k is under 2, or its year holds no event.
    """
    m = len(profiles)
    if pattern is None:
        return np.ones(m, dtype=np.float64)
    kind, _, value = pattern.partition("_")
    if kind not in ("every", "year") or not value.isdigit():
        raise ValueError(f"unknown event pattern {pattern!r}")
    weights = np.zeros(m, dtype=np.float64)
    if kind == "every":
        if int(value) < 2:
            raise ValueError(
                f"an event pattern needs every second event or sparser, not {pattern!r}"
            )
        carriers = weights[:: int(value)]
        carriers[:] = m / carriers.size
    else:
        weights[[profile.year == int(value) for profile in profiles]] = 1.0
        if not weights.any():
            raise ValueError(f"no event of the calendar is in year {value}")
    return weights


def event_span(rho: F64, n_eggs: int, seed: int) -> F32:
    """Draw one event's ``(seconds, eggs)`` trial sums as generator (ii) at a per-second ρ.

    ``InterEggCorrelationGenerator``'s construction with ρ a function of the second: a common
    Gaussian factor each second, independent between seconds. At a constant ρ it is that
    generator's draw, bit for bit.
    """
    rng = np.random.default_rng(seed)
    common = rng.standard_normal((rho.size, 1))
    idiosyncratic = rng.standard_normal((rho.size, n_eggs))
    z = np.sqrt(rho)[:, None] * common + np.sqrt(1.0 - rho)[:, None] * idiosyncratic
    sums = TRIAL_THEORETICAL_MEAN + _TRIAL_THEORETICAL_STD * z
    return np.asarray(sums.astype(np.float32, copy=False))


def event_spans(
    shape: str,
    multiple: float,
    profiles: Sequence[EventProfile],
    geometry: Geometry,
    seed_seq: np.random.SeedSequence,
    *,
    missing: float = 0.0,
) -> F32:
    """Draw every event's span: ``(events, seconds, eggs)``. The null cell's is the binomial null.

    ``shape`` is one of :func:`rho_profile`'s, with an event-level pattern after ``@`` where the
    effect is in some events only (:func:`event_weights`), or ``carrier``: every event the binomial
    null with one egg's mean raised by ``multiple`` SD over the T-window, generator (i) on that
    egg alone. ``missing`` is the share of each event's seconds no egg reports. Those seconds are
    chosen singly and hold ``NaN``, as the archive's missing trials do.

    Raises
    ------
    ValueError
        If ``missing`` is not in [0, 1), or a pattern is given to a shape that has no effect to
        place (``null``, ``carrier``).
    """
    if not 0.0 <= missing < 1.0:
        raise ValueError(f"the share of seconds missing must be in [0, 1), not {missing}")
    base, _, pattern = shape.partition("@")
    if pattern and base in ("null", "carrier"):
        raise ValueError(f"the shape {base!r} takes no event pattern")
    weights = event_weights(pattern or None, profiles)
    spans = np.empty((len(profiles), geometry.span_seconds, geometry.n_eggs), dtype=np.float32)
    for i, (profile, child) in enumerate(zip(profiles, seed_seq.spawn(len(profiles)), strict=True)):
        if base in ("null", "carrier"):
            spans[i] = _generate_window_trial_sums(
                injection=EVENT_SET_INJECTION,
                magnitude=0.0,
                n_paths=1,
                T_seconds=geometry.span_seconds,
                n_eggs_per_window=geometry.n_eggs,
                seed_seq=child,
            )[:, 0, :]
            if base == "carrier":
                (own,) = child.spawn(1)
                shifted = MeanShiftGenerator(delta_sigma=multiple).generate(
                    geometry.T_seconds, 1, seed=int(own.generate_state(1, dtype=np.uint32)[0])
                )
                spans[i, REACH : REACH + geometry.T_seconds, 0] = shifted[:, 0]
        else:
            spans[i] = event_span(
                rho_profile(base, multiple * float(weights[i]), profile, geometry),
                geometry.n_eggs,
                int(child.generate_state(1, dtype=np.uint32)[0]),
            )
    if missing:
        (gaps,) = seed_seq.spawn(1)
        rng = np.random.default_rng(gaps)
        count = round(missing * geometry.span_seconds)
        for i in range(len(profiles)):
            spans[i, rng.choice(geometry.span_seconds, size=count, replace=False), :] = np.nan
    return spans


def _windows_with_gaps(chunk: F32) -> list[Window]:
    """Wrap ``(windows, seconds, eggs)`` trial sums as Windows whose ``NaN`` trials are invalid."""
    (blank,) = _windows_from_trial_sums(
        np.full((chunk.shape[1], 1, 1), TRIAL_THEORETICAL_MEAN, dtype=np.float32)
    )
    egg_ids = tuple(range(1, chunk.shape[2] + 1))
    return [
        Window(
            t_start=blank.t_start,
            duration_seconds=int(chunk.shape[1]),
            egg_ids=egg_ids,
            trial_sums=np.ascontiguousarray(sums),
            valid_mask=~np.isnan(sums),
        )
        for sums in chunk
    ]


def window_features(
    trial_sums: F32, geometry: Geometry, *, with_triples: bool
) -> tuple[F64, F64 | None]:
    """Return the §5.1 features, and the Phase-5 triples, of ``(windows, seconds, eggs)`` trial sums.

    The set-level engine's own steps (``_simulate_group``), on windows drawn elsewhere. A ``NaN``
    is a trial that was not reported: such a chunk's windows carry their validity mask, so
    production's feature leaves out the sub-path of a second no egg reports, and the triples read
    a missing trial as production's ``z_score`` does, at zero.
    """
    n_windows = trial_sums.shape[0]
    features: list[F64] = []
    triples = np.empty((n_windows, 3), dtype=np.float64) if with_triples else None
    for first in range(0, n_windows, geometry.chunk_size):
        chunk = trial_sums[first : first + geometry.chunk_size]
        windows = (
            _windows_with_gaps(chunk)
            if np.isnan(chunk).any()
            else _windows_from_trial_sums(np.ascontiguousarray(chunk.transpose(1, 0, 2)))
        )
        features.append(
            np.asarray(
                stack_window_features(windows, tau=geometry.tau, depth=geometry.depth),
                dtype=np.float64,
            )
        )
        if triples is not None:
            for j in range(chunk.shape[0]):
                m_b = correlation_matrix(z_score(chunk[j]).T)
                triples[first + j] = np.asarray(matrix_summary_triple(m_b), dtype=np.float64)
    return np.concatenate(features), triples


def baselines(
    geometry: Geometry, duration: int, seed_seq: np.random.SeedSequence, *, with_triples: bool
) -> tuple[F64, F64 | None]:
    """Draw one contrast's baselines of ``duration`` seconds, by the engine's own group."""
    features, triples, _ = _simulate_group(
        rho=0.0,
        n_windows=geometry.m_events * geometry.n_baseline_per_event,
        T_seconds=duration,
        n_eggs=geometry.n_eggs,
        depth=geometry.depth,
        seed_seq=seed_seq,
        chunk_size=geometry.chunk_size,
        with_triples=with_triples,
        sub_window_tau=geometry.tau,
    )
    return features, triples


def linear_mmd2(x: F64, y: F64) -> float:
    """Unbiased linear-kernel MMD² of two feature matrices."""
    m, n = x.shape[0], y.shape[0]
    sx, sy = x.sum(0), y.sum(0)
    return float(
        (sx @ sx - (x * x).sum()) / (m * (m - 1))
        + (sy @ sy - (y * y).sum()) / (n * (n - 1))
        - 2.0 * (sx @ sy) / (m * n)
    )


def gate(
    x: F64,
    y: F64,
    window_sums: F32,
    *,
    years: Sequence[int],
    geometry: Geometry,
    rng: np.random.Generator,
    floor: float = EFFECT_THRESHOLD,
) -> GenuinenessReport:
    """Run production's §6.8.6 gate over the full pre-named roster of one replicate.

    ``x`` and ``y`` are the unperturbed contrast's raw features and ``window_sums`` its event
    windows' trial sums. Event ``i``'s baselines are rows ``i·n`` to ``(i + 1)·n − 1`` of ``y``,
    and leave with it.
    """
    xs = np.asarray(scale_levels(x, C_PHI, d=4, depth=geometry.depth), dtype=np.float64)
    ys = np.asarray(scale_levels(y, C_PHI, d=4, depth=geometry.depth), dtype=np.float64)
    m, per = geometry.m_events, geometry.n_baseline_per_event
    subsets: list[SubsetResult] = []

    def add(family: SubsetFamily, name: str, ids: npt.NDArray[np.int64]) -> None:
        keep = np.ones(m, dtype=bool)
        keep[ids] = False
        es = linear_mmd2(xs[keep], ys[np.repeat(keep, per)])
        subsets.append(SubsetResult(family, name, float(ids.size / m), es))

    eggs = np.arange(geometry.n_eggs)
    egg_names = [f"egg-{egg}" for egg in eggs]
    for egg, name in zip(eggs, egg_names, strict=True):
        without, _ = window_features(window_sums[:, :, eggs != egg], geometry, with_triples=False)
        es = linear_mmd2(
            np.asarray(scale_levels(without, C_PHI, d=4, depth=geometry.depth), dtype=np.float64),
            ys,
        )
        subsets.append(SubsetResult(SubsetFamily.SINGLE_EGG, name, 1.0 / geometry.n_eggs, es))

    year_of = np.asarray(years, dtype=np.int64)
    year_names = [f"year-{int(year)}" for year in np.unique(year_of)]
    for year, name in zip(np.unique(year_of), year_names, strict=True):
        add(SubsetFamily.CALENDAR_YEAR, name, np.flatnonzero(year_of == year))
    add(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", leverage_decile(xs, ys))
    for i, ids in enumerate(np.array_split(np.arange(m, dtype=np.int64), N_TERTILES), 1):
        add(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", ids)
    tertiles, sliver = integrity_subsets(rng.random((m, N_INTEGRITY_METRICS)))
    for i, ids in enumerate(tertiles, 1):
        add(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", ids)
    add(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)
    return genuineness_gate(
        tuple(subsets),
        es_full=linear_mmd2(xs, ys),
        es_floor=floor,
        eggs=egg_names,
        years=year_names,
    )


def floor_reading(report: GenuinenessReport) -> tuple[GateVerdict, SubsetResult | None]:
    """Return §6.8.6's verdict and trigger as registered until amendment 2026-11-19, second entry.

    A subset then triggered when its removal left the effect under the floor. This driver's
    records, and those of the drivers that read its rows, were made under that reading and name it
    "registered". Production reads the share of the effect a removal leaves since the amendment
    (``report.verdict``), so the earlier reading is restated here and a row drawn again holds the
    verdict recorded. The trigger is the removal that leaves least, as production named it.
    """
    weakest = report.weakest_admissible
    if report.es_full < report.es_floor or weakest is None:
        return GateVerdict.NOT_APPLICABLE, None
    if weakest.es_without < report.es_floor:
        return GateVerdict.TRIGGERED, weakest
    return GateVerdict.SURVIVED, None


def _gate_row(report: GenuinenessReport) -> dict[str, Any]:
    lowest: dict[str, float] = {}
    for subset in report.subsets:
        if subset.is_admissible(share_cap=report.share_cap):
            key = subset.family.value
            lowest[key] = min(lowest.get(key, math.inf), subset.es_without)
    verdict, trigger = floor_reading(report)
    return {
        "verdict": verdict.value,
        "es_full": report.es_full,
        "es_floor": report.es_floor,
        "lowest_admissible": lowest,
        "trigger": None if trigger is None else [trigger.family.value, trigger.name],
        "inadmissible_years": sorted(
            s.name
            for s in report.subsets
            if s.family is SubsetFamily.CALENDAR_YEAR
            and not s.is_admissible(share_cap=report.share_cap)
        ),
    }


def mmd_zone(p_value: float, mmd: float) -> Zone:
    """Return Test A's or B's §7.1 zone, with p ≥ 0.20 read as the clean null (module docstring)."""
    return zone_of(
        p_value, effect_exceeds_threshold=mmd > EFFECT_THRESHOLD, effect_ci_excludes_null=False
    )


def zone_p_b(outcome: ReplicateOutcome) -> float:
    """Test B's zone p: the smallest standardised max-statistic p over the levels (§7.2)."""
    assert outcome.test_b_p_fwer is not None
    return float(min(outcome.test_b_p_fwer))


def run_replicate(
    cell: int,
    replicate: int,
    *,
    profiles: Sequence[EventProfile],
    geometry: Geometry = REGISTERED,
    seed: int = SEED,
    cells: Sequence[tuple[str, str, float]] = CELLS,
    unconditional_c: bool = True,
    missing: float = 0.0,
    c_leading: int = 0,
) -> dict[str, Any]:
    """Run one replicate of cell ``cell`` of ``cells`` and return its row.

    With ``unconditional_c`` false, Test C runs only where it decides §7.2's class: a run that
    reads its AUCs against another run's null cell needs no others. It then also runs on the
    cell's first ``c_leading`` replicates whatever the other tests read, which is how a run gives
    a cell of its own a pool of null AUCs. ``missing`` is :func:`event_spans`'s: the share of each
    event's seconds no egg reports. The baselines are complete.
    """
    _, shape, multiple = cells[cell]
    spans = perturbed_spans(geometry)
    root = np.random.SeedSequence([seed, cell, replicate])
    ev_seq, bl_seq, ta_seq, p5_seq, c_seq, gate_seq, *d_seqs = root.spawn(
        _N_FIXED_SEEDS + 2 * len(spans)
    )
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = seconds.get(key, 0.0) + now - clock
        clock = now

    events = event_spans(shape, multiple, profiles, geometry, ev_seq, missing=missing)
    window_sums = events[:, REACH : REACH + geometry.T_seconds]
    x, ev_triples = window_features(window_sums, geometry, with_triples=True)
    y, bl_triples = baselines(geometry, geometry.T_seconds, bl_seq, with_triples=True)
    spec = _ReplicateSpec(
        master_seed=seed,
        arm=cell,
        rho=0.0,
        c_phi=C_PHI,
        replicate=replicate,
        m_events=geometry.m_events,
        n_baseline_per_event=geometry.n_baseline_per_event,
        T_seconds=geometry.T_seconds,
        n_eggs=geometry.n_eggs,
        depth=geometry.depth,
        B=geometry.B,
        chunk_size=geometry.chunk_size,
        with_phase5=True,
        sub_window_tau=geometry.tau,
    )
    outcome = replicate_outcome(
        spec, ReplicateDraws(x, y, ev_triples, bl_triples, None, None, ta_seq, p5_seq, root)
    )
    lap("base")
    row: dict[str, Any] = {
        "replicate": replicate,
        "test_a_p": outcome.test_a_p,
        "test_a_mmd": outcome.test_a_mmd,
        "level_mmds": list(outcome.level_mmds),
        "test_b_p": zone_p_b(outcome),
        "p5_joint_p": outcome.p5_joint_p,
        "p5_joint_mmd": outcome.p5_joint_mmd,
        "test_d": None,
        "gate": None,
        "locus": None,
        "test_c_auc": None,
        "test_c_reason": None,
    }
    zone_a = mmd_zone(outcome.test_a_p, outcome.test_a_mmd)
    zone_b = mmd_zone(row["test_b_p"], outcome.test_a_mmd)

    if outcome.test_a_p < ALPHA:
        perturbed: dict[str, list[float]] = {}
        for i, (label, (first, duration)) in enumerate(spans.items()):
            xd, _ = window_features(
                events[:, first : first + duration], geometry, with_triples=False
            )
            yd, _ = baselines(geometry, duration, d_seqs[2 * i], with_triples=False)
            read = replicate_outcome(
                replace(spec, T_seconds=duration, with_phase5=False),
                ReplicateDraws(xd, yd, None, None, None, None, d_seqs[2 * i + 1], p5_seq, root),
            )
            perturbed[label] = [read.test_a_p, read.test_a_mmd]
        row["test_d"] = perturbed
        lap("test_d")
        row["gate"] = _gate_row(
            gate(
                x,
                y,
                window_sums,
                years=[p.year for p in profiles],
                geometry=geometry,
                rng=np.random.default_rng(gate_seq),
            )
        )
        lap("gate")
        decomposition = run_test_b_on_features(
            x,
            y,
            depth=geometry.depth,
            T_seconds=geometry.T_seconds,
            c_phi=C_PHI,
            B=LOCUS_B,
            seed=int(ta_seq.generate_state(1, dtype=np.uint32)[0]),
            tau=geometry.tau,
            exploratory_reason=LOCUS_REASON,
        )
        row["locus"] = {
            "locus": classify_level_locus(decomposition).value,
            "level_2_share": float(decomposition.level_share[2]),
            "level_5_share": float(decomposition.level_share[5]),
            "odd_share": float(decomposition.odd_share),
            "persistence_share": float(decomposition.persistence_share),
        }
        lap("locus")

    decides = zone_a in (Zone.CLEAN_REJECTION, Zone.MARGINAL) and zone_b is not Zone.CLEAN_REJECTION
    reason = (
        "null_cell"
        if unconditional_c and shape == "null"
        else "unconditional"
        if unconditional_c and replicate < C_UNCONDITIONAL
        else "leading"
        if replicate < c_leading
        else "decides"
        if decides
        else None
    )
    if reason is not None:
        read_c = run_test_c_on_features(
            x, y, depth=geometry.depth, seed=int(c_seq.generate_state(1, dtype=np.uint32)[0])
        )
        row.update(test_c_auc=float(read_c.full_signature_auc), test_c_reason=reason)
        lap("test_c")
    row["seconds"] = seconds
    return row


def tasks(n_replicates: int = REPLICATES) -> list[TreeTask]:
    """Return the task table: each cell's replicates in blocks."""
    return [
        TreeTask(cell=name, first=first, count=min(BLOCK, n_replicates - first))
        for name, _, _ in CELLS
        for first in range(0, n_replicates, BLOCK)
    ]


def design_record(
    profiles: Sequence[EventProfile],
    geometry: Geometry,
    *,
    n_replicates: int,
    calendar_sha256: str | None,
    seed: int = SEED,
) -> dict[str, Any]:
    """Return what every record of a run is computed under, as JSON reads it."""
    record = {
        "seed": seed,
        "cv_seed": RNG_SEED,
        "c_phi": C_PHI,
        "effect_threshold": EFFECT_THRESHOLD,
        "auc_floor": AUC_FLOOR,
        "p5_floor": P5_FLOOR,
        "alpha": ALPHA,
        "reach": REACH,
        "block": BLOCK,
        "c_unconditional": C_UNCONDITIONAL,
        "locus_b": LOCUS_B,
        "replicates": n_replicates,
        "geometry": asdict(geometry),
        "cells": [list(cell) for cell in CELLS],
        "perturbations": {k: list(v) for k, v in perturbed_spans(geometry).items()},
        "calendar_sha256": calendar_sha256,
        "profiles": [asdict(profile) for profile in profiles],
    }
    normalised: dict[str, Any] = json.loads(json.dumps(record))
    return normalised


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def read_design(design: Mapping[str, Any]) -> tuple[tuple[EventProfile, ...], Geometry, int]:
    """Return a plan's profiles, geometry and replicate count, refusing one this code did not write.

    Raises
    ------
    ValueError
        If the plan differs from the record this code writes for its own profiles and geometry.
    """
    try:
        geometry = Geometry(**design["geometry"])
        profiles = tuple(
            EventProfile(
                event_id=int(p["event_id"]),
                year=int(p["year"]),
                registered_seconds=int(p["registered_seconds"]),
                segments=tuple((int(a), int(b)) for a, b in p["segments"]),
            )
            for p in design["profiles"]
        )
        n_replicates = int(design["replicates"])
        expected = design_record(
            profiles,
            geometry,
            n_replicates=n_replicates,
            calendar_sha256=design["calendar_sha256"],
            seed=int(design["seed"]),
        )
    except (KeyError, TypeError) as malformed:
        raise ValueError(f"not a plan of this driver: {malformed!r}") from malformed
    if expected != dict(design) or int(design["seed"]) != SEED:
        raise ValueError("the plan was not written by this code at this seed")
    if len(profiles) != geometry.m_events:
        raise ValueError(f"{len(profiles)} profiles for {geometry.m_events} events")
    return profiles, geometry, n_replicates


def run_task(
    task: TreeTask, design: Mapping[str, Any], *, git_head: str | None = None
) -> dict[str, Any]:
    """Run one block and return its record."""
    profiles, geometry, _ = read_design(design)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    cell = [name for name, _, _ in CELLS].index(task.cell)
    rows = [
        run_replicate(cell, r, profiles=profiles, geometry=geometry)
        for r in range(task.first, task.first + task.count)
    ]
    return {
        "task": asdict(task),
        "design_sha256": design_digest(design),
        "replicates": rows,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=git_head
        ),
    }


def read_records(records: Path, design: Mapping[str, Any]) -> tuple[dict[str, list[Row]], str, Any]:
    """Return each cell's rows in replicate order, the one commit they name, and their costs.

    Raises
    ------
    ValueError
        As :func:`read_table`, for this script's own task table and design.
    """
    _, _, n_replicates = read_design(design)
    return read_table(records, tasks(n_replicates), design_digest(design))


def read_table(
    records: Path, table: Sequence[TreeTask], digest: str
) -> tuple[dict[str, list[Row]], str, Any]:
    """Return the rows of a task table's records, by cell and in the table's order.

    Raises
    ------
    ValueError
        If a task has no record, a record is off the table, ran under another design or holds
        another count of replicates, or the records name more than one commit.
    """
    missing = [t.name for t in table if not (records / f"{t.name}.json").exists()]
    if missing:
        raise ValueError(f"{len(missing)} of {len(table)} tasks have no record: {missing[:5]}")
    strays = sorted(p.stem for p in records.glob("*.json") if p.stem not in {t.name for t in table})
    if strays:
        raise ValueError(f"records off the task table: {strays[:5]}")
    rows: dict[str, list[Row]] = {}
    commits = set()
    peak = 0.0
    for task in table:
        doc = json.loads((records / f"{task.name}.json").read_text(encoding="utf-8"))
        if doc.get("task") != asdict(task) or doc.get("design_sha256") != digest:
            raise ValueError(f"{task.name} ran under another task or design")
        block = doc.get("replicates")
        if not (isinstance(block, list) and len(block) == task.count):
            raise ValueError(f"{task.name} does not hold its {task.count} replicates")
        if [row.get("replicate") for row in block] != list(
            range(task.first, task.first + task.count)
        ):
            raise ValueError(f"{task.name} holds other replicates than its own")
        rows.setdefault(task.cell, []).extend(block)
        provenance = doc.get("provenance") or {}
        commits.add(provenance.get("git_head"))
        peak = max(peak, float(provenance.get("peak_rss_self_gb") or 0.0))
    if len(commits) != 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return rows, str(commits.pop()), peak


def auc_p(auc: float, null_aucs: Sequence[float]) -> float:
    """Test C's p against the null cell's AUCs: ``(1 + #{null ≥ auc}) / (n + 1)``."""
    return (1.0 + sum(a >= auc for a in null_aucs)) / (len(null_aucs) + 1.0)


def _phase5(row: Row) -> Phase5Resolution:
    """Phase 5 as §7.4 reads it, with p ≥ 0.20 read as the clean null (module docstring)."""
    return read_phase5(
        row["p5_joint_p"], row["p5_joint_mmd"], effect_floor=P5_FLOOR, effect_ci_excludes_null=False
    ).resolution


def is_robust(row: Row) -> bool:
    """§6.4's criterion as it stood until amendment 2026-11-18: one p band under all 12.

    Read on a replicate's 12 perturbed p-values by production's band function, which the curve
    still reports. The records of this driver and of those that read its rows call it
    ``registered``. Production's criterion since is ``test_d.window_robust``.
    """
    band = test_d._p_value_band(row["test_a_p"])
    return all(test_d._p_value_band(p) == band for p, _ in row["test_d"].values())


def classify(
    row: Row,
    null_aucs: Sequence[float],
    *,
    leave_out: int | None,
    robust: Callable[[Row], bool] = is_robust,
) -> dict[str, Any]:
    """Return one replicate's zones, §7.2 verdict and §7.4 outcomes.

    ``leave_out`` is the row's own position among ``null_aucs`` when it is a null-cell replicate,
    which is read against the others. ``robust`` reads Test D's twelve contrasts; the default is
    §6.4's criterion.

    Raises
    ------
    ValueError
        If Test D, the gate or the locus is missing where Test A rejects, or Test C where it
        decides §7.2's class.
    """
    zone_a = mmd_zone(row["test_a_p"], row["test_a_mmd"])
    zone_b = mmd_zone(row["test_b_p"], row["test_a_mmd"])
    rejects = row["test_a_p"] < ALPHA
    if any((row[key] is not None) != rejects for key in ("test_d", "gate", "locus")):
        raise ValueError(
            f"replicate {row['replicate']}: Test D, gate and locus do not follow Test A"
        )
    window_robust = robust(row) if rejects else True

    auc = row["test_c_auc"]
    if auc is None:
        candidates: tuple[Zone, ...] = (Zone.CLEAN_REJECTION, Zone.CLEAN_NULL)
    else:
        pool = [a for i, a in enumerate(null_aucs) if i != leave_out]
        candidates = (
            zone_of(
                auc_p(auc, pool),
                effect_exceeds_threshold=auc > AUC_FLOOR,
                effect_ci_excludes_null=False,
            ),
        )
    verdicts = {
        combined_verdict(zone_a, zone_b, c, window_robust=window_robust) for c in candidates
    }
    names = {v.value if v in REJECTIONS else NO_REJECTION for v in verdicts}
    if len(names) != 1:
        raise ValueError(f"replicate {row['replicate']}: Test C was not run where it decides")
    verdict_name = names.pop()
    zone_c = candidates[0] if auc is not None else None

    outcomes: dict[str, str | None] = {"enriched": None, "not_enriched": None}
    if verdict_name != NO_REJECTION:
        (verdict,) = {v for v in verdicts if v in REJECTIONS}
        phase5 = _phase5(row)
        for key, enriched in (("enriched", True), ("not_enriched", False)):
            result = assemble_base_outcome(
                OutcomeInputs(
                    verdict=verdict,
                    test_a_zone=zone_a,
                    test_b_zone=zone_b,
                    test_c_zone=zone_c if zone_c is not None else Zone.INDETERMINATE,
                    locus=LevelLocus(row["locus"]["locus"]),
                    phase4_enrichment=enriched,
                    phase4_event_independent_anomalies=False,
                    phase5=phase5,
                    genuineness_gate=GenuinenessGate(row["gate"]["verdict"]),
                    phase1_integrity_reproduced=True,
                )
            )
            outcomes[key] = (
                f"outcome_{result.outcome.value}"
                if result.outcome is not None
                else "section_7_5"
                if result.section_7_5 is not None
                else "undetermined"
            )
    return {
        "zone_a": zone_a.value,
        "zone_b": zone_b.value,
        "zone_c": None if zone_c is None else zone_c.value,
        "rejects": rejects,
        "robust": window_robust if rejects else None,
        "verdict": verdict_name,
        "outcomes": outcomes,
    }


def _rate(count: int, n: int) -> dict[str, Any]:
    return {
        "count": count,
        "n": n,
        "rate": count / n if n else None,
        "wilson": list(wilson_ci(count, n)) if n else None,
    }


def _counts(values: Sequence[Any], n: int) -> dict[str, Any]:
    return {str(key): _rate(count, n) for key, count in sorted(Counter(values).items(), key=str)}


def cell_summary(
    rows: Sequence[Row],
    null_aucs: Sequence[float],
    *,
    null_cell: bool,
    robust: Callable[[Row], bool] = is_robust,
) -> dict[str, Any]:
    """Return one cell's shares, in the order the reading names them.

    ``robust`` is :func:`classify`'s. The band changes are §6.4's whatever it is.
    """
    n = len(rows)
    read = [
        classify(row, null_aucs, leave_out=i if null_cell else None, robust=robust)
        for i, row in enumerate(rows)
    ]
    rejecting = [(row, r) for row, r in zip(rows, read, strict=True) if r["rejects"]]
    k = len(rejecting)
    positive = sum(r["verdict"] in POSITIVE for r in read)
    with_c = [r for r in read if r["zone_c"] is not None]
    changed = Counter(
        label
        for row, _ in rejecting
        for label, (p, _) in row["test_d"].items()
        if test_d._p_value_band(p) != test_d._p_value_band(row["test_a_p"])
    )
    seconds: dict[str, list[float]] = {}
    for row in rows:
        for key, value in row["seconds"].items():
            seconds.setdefault(key, []).append(float(value))
    return {
        "n": n,
        "verdicts": _counts([r["verdict"] for r in read], n),
        "positive": _rate(positive, n),
        "reaches_target": positive / n >= TARGET,
        "test_a": {
            "rejects_at_alpha": _rate(k, n),
            "zones": _counts([r["zone_a"] for r in read], n),
            "clears_floor": _rate(sum(row["test_a_mmd"] > EFFECT_THRESHOLD for row in rows), n),
        },
        "test_b_clean": _rate(sum(r["zone_b"] == Zone.CLEAN_REJECTION.value for r in read), n),
        "test_c": {
            "run": len(with_c),
            "zones": _counts([r["zone_c"] for r in with_c], len(with_c)),
        },
        "phase5_clean": _rate(
            sum(_phase5(row) is Phase5Resolution.RELATIONAL for row in rows),
            n,
        ),
        "test_d": {
            "robust_given_rejection": _rate(sum(bool(r["robust"]) for _, r in rejecting), k),
            "band_changes": {
                label: _rate(changed.get(label, 0), k) for label in test_d.PERTURBATION_LABELS
            },
        },
        "gate_given_rejection": _counts([row["gate"]["verdict"] for row, _ in rejecting], k),
        "gate_triggers_by_family": _counts(
            [row["gate"]["trigger"][0] for row, _ in rejecting if row["gate"]["trigger"]], k
        ),
        "locus_given_rejection": _counts([row["locus"]["locus"] for row, _ in rejecting], k),
        "outcomes_enriched": _counts([r["outcomes"]["enriched"] or NO_REJECTION for r in read], n),
        "outcomes_not_enriched": _counts(
            [r["outcomes"]["not_enriched"] or NO_REJECTION for r in read], n
        ),
        "core_seconds_per_replicate": {
            key: {"mean": float(np.mean(v)), "max": float(np.max(v)), "run_on": len(v)}
            for key, v in sorted(seconds.items())
        },
    }


def compose(records: Path, design: Mapping[str, Any]) -> dict[str, Any]:
    """Compose the records into the result, with the instrument's checks.

    Raises
    ------
    ValueError
        If the records are incomplete (:func:`read_records`), or the null cell's Test A does not
        hold its level: its rejection rate at 0.05 must have a Wilson interval containing 0.05.
    """
    rows, commit, peak = read_records(records, design)
    null_rows = rows[CELLS[0][0]]
    null_aucs = [float(row["test_c_auc"]) for row in null_rows]
    cells = {
        name: cell_summary(rows[name], null_aucs, null_cell=shape == "null")
        for name, shape, _ in CELLS
    }
    low, high = cells[CELLS[0][0]]["test_a"]["rejects_at_alpha"]["wilson"]
    if not low <= ALPHA <= high:
        raise ValueError(
            f"the null cell's Test A rejects at [{low:.4f}, {high:.4f}], not at {ALPHA}"
        )
    geometry = Geometry(**design["geometry"])
    return {
        "commit": commit,
        "design_sha256": design_digest(design),
        "seed": design["seed"],
        "replicates_per_cell": design["replicates"],
        "rho_w": rho_window_equivalent(geometry.n_eggs, float(geometry.T_seconds)),
        "target": TARGET,
        "null_auc_count": len(null_aucs),
        "peak_rss_gb": peak,
        "cells": cells,
    }


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--calendar", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    plan.add_argument("--pilot", type=int, default=None)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    composed = steps.add_parser("compose")
    composed.add_argument("--plan", type=Path, required=True)
    composed.add_argument("--records", type=Path, required=True)
    composed.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        if args.out.exists():
            sys.exit(f"refused: {args.out} already exists")
        n_replicates = REPLICATES if args.pilot is None else args.pilot
        if n_replicates < 1:
            sys.exit("refused: a pilot needs at least one replicate a cell")
        try:
            calendar = load_main_set_calendar(args.calendar)
            profiles = event_profiles(calendar, REGISTERED)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        design = design_record(
            profiles,
            REGISTERED,
            n_replicates=n_replicates,
            calendar_sha256=hashlib.sha256(args.calendar.read_bytes()).hexdigest(),
        )
        write_exclusive(args.out, json.dumps(design, indent=1).encode("utf-8"))
        table = tasks(n_replicates)
        print(
            f"{len(table)} tasks, {sum(t.count for t in table)} replicates, "
            f"design {design_digest(design)} -> {args.out}"
        )
        return 0

    design = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        _, _, n_replicates = read_design(design)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    if args.step == "count":
        print(len(tasks(n_replicates)))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(args.records, design)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=2).encode("utf-8"))
        print(f"composed {len(doc['cells'])} cells at {doc['commit']} -> {args.out}")
        return 0

    table = tasks(n_replicates)
    if not 0 <= args.index < len(table):
        sys.exit(f"refused: --index {args.index} is outside the {len(table)} tasks")
    target = table[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    driver = Path(__file__)
    try:
        commit = start_state(driver)
        record = run_task(target, design, git_head=commit)
        unmoved(commit, driver)
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
