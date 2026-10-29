"""§6.8.6 — the Phase-6 genuineness gate (the Outcome-6 / Outcome-7 boundary).

Outcomes 6 and 7 share an antecedent — *the network path rejects and survives Test D* — and
are separated by one question: is the rejection **genuinely distributed**, or is it
**carried by a small, instrumentally-atypical sliver of the evidence**? This gate is that
separation. It runs **regardless of the primary-test outcome** and **before** the §6.9
battery, and it decides genuineness only — it attributes no mechanism.

The rule, in one line: **if removing ≤ 10 % of the evidence drops the effect below its own
detection floor, the effect was carried by that sliver.**

Why the structure can be built now
----------------------------------
The spec is explicit that the gate's *structure* — the four axes, the pre-named subsets,
R_s, the ≤ 10 % admissibility, the trigger/survive logic — **is fixed and is not
anchor-gated**; only the ES floor's *value* is (§9.2, provisional pre-lock 8.28 × 10⁻⁵).
So everything here is buildable without the archive, and the floor arrives as a parameter.

The admissibility clause is the whole design
--------------------------------------------
Only subsets holding ≤ 10 % of the event windows can **trigger**. That is not a detail: a
distributed effect is *expected* to attenuate when a third of the evidence is removed, so
letting a ~33 % tertile trigger would fire the gate on genuine effects. Tertiles are
therefore computed and reported as **diagnostic context** and cannot trigger, while the
leverage-decile is ≤ 10 % by construction and a single egg or year triggers only if its
**measured** share is ≤ 10 %, verified at run time rather than assumed.

The 10 % line is a **disclosed threshold choice**, not an anchor-gated one — the spec says
so, and says why it is defensible anyway: it is the leverage-**decile** boundary, the
smallest pre-named window fraction still holding enough windows to estimate ES_without_s
stably, and its arbitrariness is mitigated by pre-naming, since fixed before unblinding it
cannot be nudged to manufacture or suppress a trigger. :data:`ROBUSTNESS_SHARES` carries the
5 % and 15 % reads the spec also requires.

Not built here
--------------
The gate's own two-sided positive control is :mod:`.genuineness_control`: a *uniform*
generator-(ii) injection must survive, and a single-egg mean shift on one carrier egg must
trigger, with that egg the trigger (§6.8.6, amendment 2026-07-29). It is the gate's
validation, not the gate. *(This said the spec marked it "build deferred" and that it was not
attempted until 2026-10-30; it was built 2026-07-29, and §6.8.6 carries the correction since
2026-10-30. The ``controls/`` round, chunk 1, lens 1, K2.)*

References
----------
- ``docs/pre_registration.md`` §6.8.6; ``docs/amendments.md`` 2026-07-08 (the amendment that
  specified it), §7.7 (the routing paragraph it feeds).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final

#: Maximum event-window share a subset may hold and still be able to TRIGGER the gate.
#: A disclosed threshold choice (§6.8.6), pre-named so it cannot be nudged at analysis time.
ADMISSIBLE_SHARE: Final[float] = 0.10

#: The additional boundaries the spec requires be reported as a robustness read.
ROBUSTNESS_SHARES: Final[tuple[float, ...]] = (0.05, 0.15)


class Axis(str, Enum):
    """The four pre-named stratification axes — all four are run."""

    NETWORK_COMPOSITION = "network_composition"
    EGG_IDENTITY = "egg_identity"
    TEMPORAL = "temporal"
    INSTRUMENTAL = "instrumental"


class GateVerdict(str, Enum):
    """The gate's decision on the O6/O7 boundary."""

    TRIGGERED = "triggered"  # → Outcome 7: carried by a ≤10% sliver
    SURVIVED = "survived"  # → Outcome-6-eligible: genuine at the gate


@dataclass(frozen=True)
class SubsetResult:
    """One pre-named leave-out subset and the effect size measured without it.

    ``es_without`` must come from re-running the **identical** Phase-3 pipeline with
    Test-D-style **re-matched** baselines (baselines re-matched to the reduced event/egg
    set, preserving the like-for-like contrast) — not from reweighting a cached statistic.
    """

    axis: Axis
    name: str
    #: Share of event windows this subset holds. Measured, not assumed — the ≤10 % clause is
    #: verified at run time for single eggs and years.
    event_window_share: float
    #: Test-A headline effect size (MMD²_{≤5}, L=5, T=900 s, linear, locked c) without it.
    es_without: float

    def attenuation(self, es_full: float) -> float:
        """``R_s = ES_without_s / ES_full`` — the §6.8.6 attenuation statistic."""
        if es_full <= 0.0:
            raise ValueError("es_full must be positive to form R_s")
        return self.es_without / es_full

    def is_admissible(self, *, share_cap: float = ADMISSIBLE_SHARE) -> bool:
        """Whether this subset is small enough to be *allowed* to trigger the gate."""
        return self.event_window_share <= share_cap


@dataclass(frozen=True)
class GenuinenessReport:
    """The §6.8.6 reporting bundle: every subset, the admissible minimum, and the verdict."""

    verdict: GateVerdict
    es_full: float
    es_floor: float
    share_cap: float
    #: Every pre-named subset with its R_s and admissibility flag — the diagnostic context
    #: the spec requires, including the ~33 % tertiles that cannot trigger.
    subsets: tuple[SubsetResult, ...]
    #: The admissible subset with the smallest ES_without_s, if any admissible subset ran.
    weakest_admissible: SubsetResult | None
    #: Named only when the gate triggered.
    triggering_subset: SubsetResult | None
    #: Verdict under the 5 % and 15 % boundaries — the spec's robustness read.
    robustness: dict[float, GateVerdict]

    @property
    def axes_run(self) -> frozenset[Axis]:
        """Axes represented in this report (all four are required)."""
        return frozenset(s.axis for s in self.subsets)


def _verdict_at(
    subsets: tuple[SubsetResult, ...], *, es_floor: float, share_cap: float
) -> tuple[GateVerdict, SubsetResult | None]:
    """Trigger if any admissible subset falls below the floor; else survive."""
    admissible = [s for s in subsets if s.is_admissible(share_cap=share_cap)]
    below = [s for s in admissible if s.es_without < es_floor]
    if not below:
        return GateVerdict.SURVIVED, None
    return GateVerdict.TRIGGERED, min(below, key=lambda s: s.es_without)


def genuineness_gate(
    subsets: tuple[SubsetResult, ...],
    *,
    es_full: float,
    es_floor: float,
    share_cap: float = ADMISSIBLE_SHARE,
    require_all_axes: bool = True,
) -> GenuinenessReport:
    """Run the §6.8.6 gate over the pre-named leave-out subsets.

    Parameters
    ----------
    subsets
        Every pre-named subset across the four axes, each carrying its measured event-window
        share and the effect size re-measured without it.
    es_full
        The Test-A headline effect size on the full evidence.
    es_floor
        The §9.2 clean-rejection threshold. Anchor-gated: its *value* is locked at §9-time
        (provisional pre-lock 2.587e-4, re-measured 2026-08-24 under the origin-restart
        construction; was 8.28e-5), which is why it is a parameter rather than a constant
        here — the gate's structure is fixed, the floor's value is not yet.
    share_cap
        The admissibility boundary (default :data:`ADMISSIBLE_SHARE`).
    require_all_axes
        Enforce that all four axes are represented. The spec says "all four run"; a gate
        evaluated on three axes could survive only because the axis that would have
        triggered it was never computed.

    Raises
    ------
    ValueError
        If ``es_full`` is non-positive, or (under ``require_all_axes``) an axis is missing.

    Notes
    -----
    The floor is the natural attenuation reference because Outcomes 1/6 presuppose clearing
    it — so "drops below the floor" is exactly "the rejection would not have been called
    without this subset".
    """
    if es_full <= 0.0:
        raise ValueError("es_full must be positive")
    if require_all_axes:
        missing = set(Axis) - {s.axis for s in subsets}
        if missing:
            raise ValueError(
                f"§6.8.6 requires all four axes to run; missing {sorted(a.value for a in missing)}. "
                "A gate evaluated on a subset of axes can survive only because the axis that "
                "would have triggered it was never computed."
            )

    verdict, trigger = _verdict_at(subsets, es_floor=es_floor, share_cap=share_cap)
    admissible = [s for s in subsets if s.is_admissible(share_cap=share_cap)]
    return GenuinenessReport(
        verdict=verdict,
        es_full=es_full,
        es_floor=es_floor,
        share_cap=share_cap,
        subsets=tuple(subsets),
        weakest_admissible=min(admissible, key=lambda s: s.es_without) if admissible else None,
        triggering_subset=trigger,
        robustness={
            share: _verdict_at(subsets, es_floor=es_floor, share_cap=share)[0]
            for share in ROBUSTNESS_SHARES
        },
    )
