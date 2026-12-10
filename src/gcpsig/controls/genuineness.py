"""§6.8.6 — the Phase-6 genuineness gate (the Outcome-6 / Outcome-7 boundary).

Outcomes 6 and 7 share an antecedent — *the network path rejects and survives Test D* — and
are separated by one question: is the rejection **genuinely distributed**, or is it
**carried by a small, instrumentally-atypical sliver of the evidence**? This gate is that
separation. It runs **regardless of the primary-test outcome** and **before** the §6.9
battery, and it decides genuineness only — it attributes no mechanism.

The rule, in one line: **if removing ≤ 10 % of the evidence leaves less than a third of the
effect, the effect was carried by that subset.**

A third of the effect, not the floor
------------------------------------
Until amendment 2026-11-19 (second entry) the line was the §9.2 floor: a subset triggered when
its removal left the effect under the floor. That asks whether the rejection would still have
been called, and an effect that clears the floor by little fails it on noise: an even effect at
the claimed size triggered it in 0.28 of its rejections at thirty eggs, 0.55 at ten and 0.21 at
sixty-five. The owner replaced it with the share the removal leaves, R_s, read against
:data:`ATTENUATION_CUT`.

The cut is a **disclosed threshold choice** read from simulation; no source gives one for this
statistic. Its carrier's removal leaves a carried effect near none of itself, and an egg's leaves
an even effect about ((N − 2)/(N − 1))² of itself, 0.79 at ten eggs. On the §6.8.7 synthetic set
cuts from about 0.23 to 0.38 kept an even effect's triggers at or under 5 % at ten eggs and
caught at least 90 % of each carried effect drawn, on two sets of rows; a third is inside that
range, and a seventh caught 0.85 and 0.82 of the weakest carrier (``docs/phase6_diagnostics.md``
2026-11-19, first and third entries).

Why the structure can be built now
----------------------------------
The spec is explicit that the gate's *structure* — the four axes, the pre-named subsets,
R_s, the ≤ 10 % admissibility, the cut on R_s, the trigger/survive logic — **is fixed and is not
anchor-gated**; only the ES floor's *value* is (§9.2, provisional pre-lock 2.59 × 10⁻⁴).
So everything here is buildable without the archive, and the floor arrives as a parameter.

The admissibility clause is the whole design
--------------------------------------------
Only subsets holding ≤ 10 % of the event windows can **trigger**. That is not a detail: a
distributed effect is *expected* to attenuate when a third of the evidence is removed, so
letting a ~33 % tertile trigger would fire the gate on genuine effects. Tertiles are
therefore computed and reported as **diagnostic context** and cannot trigger. Three families
can: a single egg, a single calendar year, each only if its **measured** share is ≤ 10 %, verified
at run time rather than assumed, and the integrity sliver inside the flagged tertile.

The sliver is chosen on integrity, never on the outcome
-------------------------------------------------------
§6.8.6 named the top *leverage* decile of the flagged tertile. Leverage on the Test-A statistic
selects windows on the statistic itself: a GCP-scale effect is a third of a window's SD, so the
windows that look strongest are mostly noise, and removing them collapses even a uniform effect.
The owner replaced it on 2026-10-30 (amendment 2026-10-30, seventh entry; the ``controls/`` round,
chunk 3, lens 1, K1): :func:`integrity_subsets` ranks windows on the §6.9.4 metrics, which do not
read the statistic, and so tests what Outcome 7 claims. The global leverage decile is reported and
cannot trigger (:func:`leverage_decile`).

Below its floor the gate has no verdict
---------------------------------------
The gate reads an effect at or above the floor. Below it the gate reports what it measured and
returns ``NOT_APPLICABLE``, as it does when no subset on any axis could trigger (K2, K3). The case
was made for the floor reading, under which nearly every leave-out of a sub-floor effect was
already under the floor (all 144 sub-floor replicates, ``docs/phase6_diagnostics.md``
2026-10-30). The share reading keeps it: it was measured only at or above the floor, and under
it R_s is a ratio of two effect sizes that are mostly noise.

The 10 % line is a **disclosed threshold choice**, not an anchor-gated one — the spec says
so, and says why it is defensible anyway: it is the **decile** boundary, a
round pre-named window fraction small enough that a distributed effect cannot reside in a subset
of it, and its arbitrariness is mitigated by pre-naming, since fixed before unblinding it
cannot be nudged to manufacture or suppress a trigger. :data:`ROBUSTNESS_SHARES` carries the
5 % and 15 % reads the spec also requires.

Not built here
--------------
The gate's own two-sided positive control is :mod:`.genuineness_control`: a *uniform*
generator-(ii) injection must survive, and a single-egg mean shift on one carrier egg must
trigger, with that egg the trigger (§6.8.6, amendment 2026-07-29), at a small geometry. The
registered read, whose verdict §10 requires before lock-in, is
:mod:`.runners.genuineness_validation` (amendment 2026-10-30, seventh entry). Both validate the
gate; neither is the gate. *(The runner went unnamed here until 2026-11-05: the ``controls/``
round, chunk 3, lens 8, L5.)* *(This said the spec marked it "build deferred" and that it was not
attempted until 2026-10-30; it was built 2026-07-29, and §6.8.6 carries the correction since
2026-10-30. The ``controls/`` round, chunk 1, lens 1, K2.)*

References
----------
- ``docs/pre_registration.md`` §6.8.6; ``docs/amendments.md`` 2026-07-08 (the amendment that
  specified it) and 2026-11-19, second entry (the share reading); §7.7 (the routing paragraph
  it feeds).
- ``docs/phase6_diagnostics.md`` 2026-11-18, and 2026-11-19, first and third entries (the share
  reading measured, and the range of cuts that held its lines).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy.stats import rankdata

#: Maximum event-window share a subset may hold and still be able to TRIGGER the gate.
#: A disclosed threshold choice (§6.8.6), pre-named so it cannot be nudged at analysis time.
ADMISSIBLE_SHARE: Final[float] = 0.10

#: The additional boundaries the spec requires be reported as a robustness read.
ROBUSTNESS_SHARES: Final[tuple[float, ...]] = (0.05, 0.15)

#: The share of the full effect an admissible subset's removal must leave: R_s under it triggers
#: (§6.8.6, amendment 2026-11-19, second entry). A disclosed threshold choice (module
#: docstring), pre-named.
ATTENUATION_CUT: Final[float] = 1.0 / 3.0

#: Tertiles on the network-composition and instrumental axes; the §6.9.4 metrics a window's
#: integrity reads; and the sliver's divisor: the sliver is ⌊tertile/10⌋ windows of the flagged
#: tertile (§6.8.6; the owner's decision of 2026-12-08 on item 21 (a), round 5's K2, amendment
#: 2026-12-08, thirtieth entry). It was ``max(1, round(tertile × 0.1))``, Python's round half to
#: even: 16 at the 155- and 156-window tertiles of 464 to 468 windows, past §6.8.6's "at most 15 of
#: 450"; the floor is 15 at every size from 450 to 468, and 0 below a 10-window tertile, an empty
#: sliver, which cannot trigger.
N_TERTILES: Final[int] = 3
N_INTEGRITY_METRICS: Final[int] = 3
SLIVER_DIVISOR: Final[int] = 10


class Axis(str, Enum):
    """The four pre-named stratification axes — all four are run."""

    NETWORK_COMPOSITION = "network_composition"
    EGG_IDENTITY = "egg_identity"
    TEMPORAL = "temporal"
    INSTRUMENTAL = "instrumental"


class SubsetFamily(str, Enum):
    """§6.8.6's pre-named subsets. A family fixes its axis and whether it can trigger."""

    COUNT_TERTILE = "count_tertile"
    SINGLE_EGG = "single_egg"
    CALENDAR_YEAR = "calendar_year"
    LEVERAGE_DECILE = "leverage_decile"
    INTEGRITY_TERTILE = "integrity_tertile"
    INTEGRITY_SLIVER = "integrity_sliver"


_AXIS_OF: Final[Mapping[SubsetFamily, Axis]] = {
    SubsetFamily.COUNT_TERTILE: Axis.NETWORK_COMPOSITION,
    SubsetFamily.SINGLE_EGG: Axis.EGG_IDENTITY,
    SubsetFamily.CALENDAR_YEAR: Axis.TEMPORAL,
    SubsetFamily.LEVERAGE_DECILE: Axis.TEMPORAL,
    SubsetFamily.INTEGRITY_TERTILE: Axis.INSTRUMENTAL,
    SubsetFamily.INTEGRITY_SLIVER: Axis.INSTRUMENTAL,
}

#: The families that can trigger, each at or under the share cap. A tertile cannot, and the
#: global leverage decile cannot: it is chosen on the statistic (module docstring).
TRIGGERING_FAMILIES: Final[frozenset[SubsetFamily]] = frozenset(
    {SubsetFamily.SINGLE_EGG, SubsetFamily.CALENDAR_YEAR, SubsetFamily.INTEGRITY_SLIVER}
)


class GateVerdict(str, Enum):
    """The gate's decision on the O6/O7 boundary; the values are ``GenuinenessGate``'s."""

    TRIGGERED = "triggered"  # → Outcome 7: a ≤10% subset's removal leaves under a third
    SURVIVED = "survived"  # → Outcome-6-eligible: genuine at the gate
    NOT_APPLICABLE = "not_applicable"  # ES_full below the floor, or no subset could trigger


class AxisStatus(str, Enum):
    """One axis's reading. Non-triggering by construction is not having survived (§4.3)."""

    TRIGGERED = "triggered"
    SURVIVED = "survived"
    NON_TRIGGERING_BY_CONSTRUCTION = "non_triggering_by_construction"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class SubsetResult:
    """One pre-named leave-out subset and the effect size measured without it.

    ``es_without`` must come from re-running the **identical** Phase-3 pipeline with
    Test-D-style **re-matched** baselines (baselines re-matched to the reduced event/egg
    set, preserving the like-for-like contrast) — not from reweighting a cached statistic.
    """

    family: SubsetFamily
    name: str
    #: Share of event windows this subset holds. Measured, not assumed — the ≤10 % clause is
    #: verified at run time for single eggs and years.
    event_window_share: float
    #: Test-A headline effect size (MMD²_{≤5}, L=5, T=900 s, linear, locked c) without it.
    es_without: float

    @property
    def axis(self) -> Axis:
        """The axis this subset's family belongs to."""
        return _AXIS_OF[self.family]

    def attenuation(self, es_full: float) -> float:
        """``R_s = ES_without_s / ES_full`` — the §6.8.6 attenuation statistic."""
        if es_full <= 0.0:
            raise ValueError("es_full must be positive to form R_s")
        return self.es_without / es_full

    def carries(self, es_full: float) -> bool:
        """Whether its removal leaves under :data:`ATTENUATION_CUT` of ``es_full``: R_s < 1/3.

        The rule's comparison, read where the gate applies, at ``es_full`` at or above the floor.
        """
        return self.es_without < ATTENUATION_CUT * es_full

    def is_admissible(self, *, share_cap: float = ADMISSIBLE_SHARE) -> bool:
        """Whether this subset is *allowed* to trigger the gate: its family, and its share.

        A subset holding no evidence cannot carry an effect: an integrity sliver with no atypical
        window is empty, which leaves its axis non-triggering by construction.
        """
        return self.family in TRIGGERING_FAMILIES and 0.0 < self.event_window_share <= share_cap


@dataclass(frozen=True)
class SubsetRow:
    """One subset as §6.8.6's report reads it: R_s, undefined at ES_full ≤ 0, and its flag."""

    subset: SubsetResult
    attenuation: float | None
    admissible: bool


@dataclass(frozen=True)
class AxisReport:
    """§6.8.6's report for one axis: every subset, the minimum, and whether it keeps the cut.

    The minimum reads what the decision rule reads, the axis's admissible subsets, so it and
    :attr:`status` cannot contradict each other. It and the two readings of it are ``None`` on an
    axis with no admissible subset. The minimum over all its subsets is context, so a global
    decile that cannot trigger no longer reads as failing (amendment 2026-10-30, ninth entry).
    """

    axis: Axis
    status: AxisStatus
    rows: tuple[SubsetRow, ...]
    min_es_without: float | None
    #: Whether the minimum is at least :data:`ATTENUATION_CUT` of ES_full, the rule's reading.
    #: ``None`` too where ES_full ≤ 0 and R_s is undefined.
    keeps_cut: bool | None
    #: Whether the minimum is at or above the floor: the rule's reading until amendment
    #: 2026-11-19, second entry, reported beside the other and deciding nothing.
    clears_floor: bool | None
    min_es_without_all_subsets: float


@dataclass(frozen=True)
class GenuinenessReport:
    """The §6.8.6 reporting bundle: each axis, every subset, the admissible minimum, the verdict."""

    verdict: GateVerdict
    es_full: float
    es_floor: float
    share_cap: float
    #: Every pre-named subset, including the ~33 % tertiles that cannot trigger, in order given.
    subsets: tuple[SubsetResult, ...]
    #: Each axis's rows, with its R_s and admissibility flags: the context the spec requires.
    axes: tuple[AxisReport, ...]
    #: The admissible subset with the smallest ES_without_s, if any subset is admissible.
    weakest_admissible: SubsetResult | None
    #: Named only when the gate triggered.
    triggering_subset: SubsetResult | None
    #: Verdict under the 5 % and 15 % boundaries — the spec's robustness read.
    robustness: dict[float, GateVerdict]


def integrity_subsets(
    metrics: npt.NDArray[np.float64],
) -> tuple[tuple[npt.NDArray[np.int64], ...], npt.NDArray[np.int64]]:
    """Return the instrumental axis's three tertiles, worst first, and the sliver.

    ``metrics`` is ``(windows, 3)``, each column one §6.9.4 metric with larger worse. A window's
    composite is the mean of its three ranks, ties taking their average rank, so no metric is
    weighted and no weight is tuned. The sliver is the worst tenth of the worst tertile,
    ⌊tertile/10⌋ windows: 15 at every size from 450 to 468 windows, at most the worst 3.3 % of the
    evidence (the owner's decision of 2026-12-08, item 21 (a)). Windows tied on the composite keep
    their order. A window tied with the worst tertile's least-atypical one is not atypical, so it
    is not in the sliver, which can then be smaller or empty: on a clean archive every metric ties
    and the sliver was the first 15 windows (amendment 2026-10-30, ninth entry). None of this reads
    the statistic.

    Raises
    ------
    ValueError
        If ``metrics`` is not ``(windows, 3)`` with at least three windows, or is not finite.
    """
    if metrics.ndim != 2 or metrics.shape[1] != N_INTEGRITY_METRICS:
        raise ValueError(f"metrics must be (windows, {N_INTEGRITY_METRICS}); got {metrics.shape}")
    if metrics.shape[0] < N_TERTILES:
        raise ValueError(f"tertiles need {N_TERTILES} windows; got {metrics.shape[0]}")
    if not np.isfinite(metrics).all():
        raise ValueError("integrity metrics must be finite")
    composite = np.asarray(rankdata(metrics, axis=0), dtype=np.float64).mean(axis=1)
    worst_first = np.argsort(-composite, kind="stable").astype(np.int64)
    tertiles = tuple(np.array_split(worst_first, N_TERTILES))
    n_sliver = tertiles[0].size // SLIVER_DIVISOR
    atypical = tertiles[0][composite[tertiles[0]] > composite[tertiles[0][-1]]]
    return tertiles, atypical[:n_sliver]


def leverage_decile(
    events: npt.NDArray[np.float64], baselines: npt.NDArray[np.float64]
) -> npt.NDArray[np.int64]:
    """Return the decile of event windows whose removal lowers MMD²_{≤5} most.

    A window's leverage is the exact change in the unbiased linear-kernel statistic when it is
    removed (§6.8.6's definition; amendment 2026-10-30, seventh entry). The decile is reported and
    cannot trigger. Features are the φ-scaled ones the statistic reads.

    Raises
    ------
    ValueError
        If there are fewer than 3 event windows or 2 baselines, or a feature is not finite.
    """
    m, n = events.shape[0], baselines.shape[0]
    if m < 3 or n < 2:
        raise ValueError(f"leverage needs 3 event windows and 2 baselines; got {m}, {n}")
    if not (np.isfinite(events).all() and np.isfinite(baselines).all()):
        raise ValueError("leverage needs finite features")
    event_sum, baseline_sum = events.sum(axis=0), baselines.sum(axis=0)
    squares = (events * events).sum(axis=1)
    total_squares = float(squares.sum())
    pairs_without = event_sum @ event_sum - 2.0 * (events @ event_sum) + squares
    within = (pairs_without - (total_squares - squares)) / ((m - 1) * (m - 2))
    across = 2.0 * (event_sum - events) @ baseline_sum / ((m - 1) * n)
    full = (event_sum @ event_sum - total_squares) / (m * (m - 1))
    full_across = 2.0 * (event_sum @ baseline_sum) / (m * n)
    leverage = (full - full_across) - (within - across)
    return highest_decile(leverage)


def highest_decile(leverage: npt.NDArray[np.float64]) -> npt.NDArray[np.int64]:
    """Return the tenth of windows (at least one) with the highest leverage, ties in window order.

    The decile's size and order are §6.8.6's for both window rules: :func:`leverage_decile` reads
    the central rule's statistic, :func:`gcpsig.controls.period_gate.period_leverage_decile` the
    carrying half's.

    Raises
    ------
    ValueError
        If a leverage is not finite.
    """
    values = np.asarray(leverage, dtype=np.float64)
    if not np.isfinite(values).all():
        raise ValueError("leverage must be finite")
    n_decile = max(1, round(values.size / 10))
    return np.argsort(-values, kind="stable")[:n_decile].astype(np.int64)


def _roster_failures(
    subsets: tuple[SubsetResult, ...], eggs: Collection[str], years: Collection[str]
) -> list[str]:
    """Return how ``subsets`` departs from §6.8.6's pre-named roster."""
    by_family = {family: [s.name for s in subsets if s.family is family] for family in SubsetFamily}
    failures = [
        f"{family.value}: {len(by_family[family])} subsets, not {expected}"
        for family, expected in (
            (SubsetFamily.COUNT_TERTILE, N_TERTILES),
            (SubsetFamily.INTEGRITY_TERTILE, N_TERTILES),
            (SubsetFamily.LEVERAGE_DECILE, 1),
            (SubsetFamily.INTEGRITY_SLIVER, 1),
        )
        if len(by_family[family]) != expected
    ]
    for family, expected_names in (
        (SubsetFamily.SINGLE_EGG, eggs),
        (SubsetFamily.CALENDAR_YEAR, years),
    ):
        names = by_family[family]
        if len(names) != len(set(names)) or set(names) != set(expected_names):
            failures.append(f"{family.value}: {sorted(names)}, not {sorted(expected_names)}")
    return failures


def _verdict_at(
    subsets: tuple[SubsetResult, ...], *, es_full: float, es_floor: float, share_cap: float
) -> tuple[GateVerdict, SubsetResult | None]:
    """Trigger if an admissible removal leaves under a third of an effect at or above the floor."""
    admissible = [s for s in subsets if s.is_admissible(share_cap=share_cap)]
    if es_full < es_floor or not admissible:
        return GateVerdict.NOT_APPLICABLE, None
    carriers = [s for s in admissible if s.carries(es_full)]
    if not carriers:
        return GateVerdict.SURVIVED, None
    return GateVerdict.TRIGGERED, min(carriers, key=lambda s: s.es_without)


def _axis_report(
    axis: Axis,
    subsets: tuple[SubsetResult, ...],
    *,
    es_full: float,
    es_floor: float,
    share_cap: float,
) -> AxisReport:
    on_axis = tuple(s for s in subsets if s.axis is axis)
    admissible = [s for s in on_axis if s.is_admissible(share_cap=share_cap)]
    lowest = min((s.es_without for s in admissible), default=None)
    if not admissible:
        status = AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
    elif es_full < es_floor:
        status = AxisStatus.NOT_APPLICABLE
    elif any(s.carries(es_full) for s in admissible):
        status = AxisStatus.TRIGGERED
    else:
        status = AxisStatus.SURVIVED
    return AxisReport(
        axis=axis,
        status=status,
        rows=tuple(
            SubsetRow(
                subset=s,
                attenuation=s.attenuation(es_full) if es_full > 0.0 else None,
                admissible=s.is_admissible(share_cap=share_cap),
            )
            for s in on_axis
        ),
        min_es_without=lowest,
        keeps_cut=(
            None if lowest is None or es_full <= 0.0 else lowest >= ATTENUATION_CUT * es_full
        ),
        clears_floor=None if lowest is None else lowest >= es_floor,
        min_es_without_all_subsets=min(s.es_without for s in on_axis),
    )


def genuineness_gate(
    subsets: tuple[SubsetResult, ...],
    *,
    es_full: float,
    es_floor: float,
    eggs: Collection[str],
    years: Collection[str],
    share_cap: float = ADMISSIBLE_SHARE,
) -> GenuinenessReport:
    """Run the §6.8.6 gate over the pre-named leave-out subsets.

    The gate runs regardless of the primary test's outcome and reports what it measures. Its
    verdict is read under §7.7's antecedent, a network-path rejection surviving Test D.

    Parameters
    ----------
    subsets
        Every pre-named subset across the four axes, each carrying its measured event-window
        share and the effect size re-measured without it. A roster short of a pre-named subset
        is refused: the gate is invocable neither at will nor withholdable, and an egg left off
        the list read as survived (the ``controls/`` round, chunk 3, lens 1, K5).
    es_full
        The Test-A headline effect size on the full evidence. It may be negative: unbiased
        MMD² is, on about 60 % of null archives (``docs/phase6_diagnostics.md`` 2026-10-30).
    es_floor
        The §9.2 clean-rejection threshold, at or above which the gate applies. Anchor-gated:
        its *value* is locked at §9-time (provisional pre-lock 2.587e-4, re-measured 2026-08-24
        under the origin-restart construction; was 8.28e-5), which is why it is a parameter
        rather than a constant here — the gate's structure is fixed, the floor's value is not yet.
    eggs
        The names of the eggs contributing to any event window, as ``subsets`` names them.
    years
        The names of the calendar years holding an event window, as ``subsets`` names them.
    share_cap
        The admissibility boundary (default :data:`ADMISSIBLE_SHARE`).

    Raises
    ------
    ValueError
        If ``subsets`` is not the pre-named roster, an effect size or the floor is not finite,
        the floor is not positive, or a share lies outside [0, 1].

    Notes
    -----
    A subset triggers when its removal leaves under :data:`ATTENUATION_CUT` of ``es_full``; the
    floor decides only whether the gate applies (module docstring). Below it the verdict is
    ``NOT_APPLICABLE``. So is a gate with no admissible subset on any axis, which could not have
    triggered: that is not having survived.
    """
    if not (np.isfinite(es_full) and np.isfinite(es_floor) and es_floor > 0.0):
        raise ValueError(f"es_full and a positive es_floor must be finite: {es_full}, {es_floor}")
    bad = [
        s.name
        for s in subsets
        if not (np.isfinite(s.es_without) and 0.0 <= s.event_window_share <= 1.0)
    ]
    if bad:
        raise ValueError(f"subsets with a non-finite effect or a share outside [0, 1]: {bad}")
    failures = _roster_failures(subsets, eggs, years)
    if failures:
        raise ValueError(f"not §6.8.6's pre-named roster: {failures}")

    verdict, trigger = _verdict_at(subsets, es_full=es_full, es_floor=es_floor, share_cap=share_cap)
    admissible = [s for s in subsets if s.is_admissible(share_cap=share_cap)]
    return GenuinenessReport(
        verdict=verdict,
        es_full=es_full,
        es_floor=es_floor,
        share_cap=share_cap,
        subsets=tuple(subsets),
        axes=tuple(
            _axis_report(a, subsets, es_full=es_full, es_floor=es_floor, share_cap=share_cap)
            for a in Axis
        ),
        weakest_admissible=min(admissible, key=lambda s: s.es_without) if admissible else None,
        triggering_subset=trigger,
        robustness={
            share: _verdict_at(subsets, es_full=es_full, es_floor=es_floor, share_cap=share)[0]
            for share in ROBUSTNESS_SHARES
        },
    )


def excluded_by_share_cap(
    subsets: Iterable[SubsetResult], *, share_cap: float = ADMISSIBLE_SHARE
) -> tuple[SubsetResult, ...]:
    """Return the subsets of a triggering family whose share keeps them from triggering, in order.

    Each is pre-named, run and reported, but holds more than ``share_cap`` of the evidence, so its
    removal can never trigger the gate (:meth:`SubsetResult.is_admissible`). A disclosure, not a
    decision: on the registered calendar the period rule's year 2011 holds 43 of its 414 events,
    0.104, since amendment 2026-12-09, seventh entry reads each tile once (47 of 464, 0.101,
    before), so 2011 cannot trigger the gate on a period-carried rejection (the owner's decision of
    2026-12-03 to disclose it, not change it; ``docs/phase3_diagnostics.md`` 2026-12-09, third
    entry). An empty sliver, share 0, is not listed: it holds nothing, and the cap is not what keeps
    it out.
    """
    return tuple(
        s for s in subsets if s.family in TRIGGERING_FAMILIES and s.event_window_share > share_cap
    )
