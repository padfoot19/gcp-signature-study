"""§7.6 — which mechanism locus a Test-B rejection points to: correlation, directional, or neither.

Status — both changes adopted
-----------------------------
1. **The directional region, rebuilt on the sign-flip parity**, adopted by ``docs/amendments.md``
   2026-09-18 after the verification pre-committed in 5c82b21 passed (Atlas array 1008732[]).
2. **The correlation region's timescale conjunct**, adopted by the same file's 2026-09-18 second
   entry after the verification pre-committed in e120f59 passed (array 1008810[]).

Each was verified before adoption and each is separately reversible: the regions are separate
predicates, :func:`in_correlation_region` and :func:`in_directional_region`. Since 2026-12-05 each
cut is applied in one place: the rule is :class:`LocusQuantities`, which the predicates and
:func:`classify_level_locus` read, its level-share cuts are ``_level_share_region``, which
:func:`level_share_region_rate` reads too, and the main-set outcome composer audits a Phase-3
record's locus through it against the quantities the record carries. The §7.4 outcome
assembly's module, :mod:`gcpsig.supervised.outcome`, calls :func:`classify_level_locus` through
``locus_for``, whose caller is the real Phase-3 run (``scripts/study1_phase3_run.py`` →
``phase3.driver.run_phase3`` → ``phase3.run.phase3_verdict``), which records the locus; the
assembly takes the locus from its caller, the main-set outcome composer, which reads it from that
record (registry: ``s1-level-locus-rule``, implemented). Until 2026-11-14 ``locus_for`` had no
caller, and the ``supervised/`` round's chunk 2, lens 1, K3 had marked the entry implemented and
unwired. This said the assembly lived in the lock-in aggregator and had never
read a level-locus verdict; all three parts were false (review, seams lens, 2026-09-25). The directional verification's criteria 1 and 2 read :func:`classify_level_locus`,
so the directional rule was measured as implemented; its criterion 3, and the persistence
verification's criteria, read the regions' conditions directly, with the adopted predicates
recorded beside them (this said both rules were measured as implemented; review, chunk 5, C3).

The directional region: the sign-breaking share
-----------------------------------------------
The retired region reads the level-5 share. At the locked c = 0.5 a consistent-direction shift
reaches it only when the shift is enormous — about 0.37σ per egg, some 60σ per 900-s window,
roughly 180× the GCP's reported per-event effect — because below that the shift's energy sits at
levels 1 and 3, not 5 (``docs/phase6_diagnostics.md`` 2026-09-17). The rebuilt region reads
:attr:`TestBResult.odd_share`, the fraction of the detected difference carried by the coordinates
that flip sign when the network z-series is negated. Direction-free effects with identically distributed windows give
its numerator expectation exactly 0 at every size (:func:`gcpsig.paths.features.sign_flip_odd_mask`;
an exactly balanced sign-mixed set gives slightly less, review chunk 5, L4); a consistent shift
gives 0.59–1.00 at every size from GCP scale to 1σ per egg. The threshold is fixed by what
"directional dominant" means — the sign-breaking part is the **majority** of the detected
difference, ``odd_share ≥ 0.5`` — not selected from a calibration run. Verified before adoption
(``docs/phase6_diagnostics.md`` 2026-09-18): 200/200 directional in every injected shift from the
netvar-matched 0.0229σ to 1σ and at the GCP scale itself, against at most 1 replicate in 200 of
any direction-free injection.

The correlation region: the 1-second timescale (adopted 2026-09-18, second entry)
---------------------------------------------------------------------------------
The level shares cannot tell inter-egg correlation that is fresh each second — the locus §7.4
names, "consistent with Bancel–Nelson (2008)", whose blocking analysis places the effect "on a
1-second time scale" — from structure that persists across seconds: a shift whose sign varies
evenly across events, within-egg temporal correlation, or inter-egg correlation whose shared
factor persists. All read "correlation" under the 2026-08-24 rule (``docs/phase6_diagnostics.md``
2026-09-17, both entries). The proposed conjunct reads :attr:`TestBResult.persistence_share`,
the fraction of the level-2 second-moment excess carried by cross-second products rather than by
the squared steps — in the population 0 for a fresh-each-second effect, 2/3 for a
window-long shift of either sign, 1 for within-egg temporal correlation, the plug-in being
positive (median 0.12 at ρ_w; review, chunk 5, L5) — and keeps the label
only when the fresh-each-second part is the **majority**: ``persistence_share < 0.5``. The
project lead chose this meaning of the label on 2026-09-17, knowing it also moves within-egg
temporal structure and inter-egg correlation whose shared factor has lag-1 autocorrelation above
0.565 out of the correlation locus. Verified before adoption, conditional on the 2026-08-24 region
holding: **0** labels removed in four fresh-each-second injections, and 100% / 100% / 99.5% removed
in the three persistent ones.

Where the regions meet
----------------------
A profile in the directional region and in the **level-share** correlation region
(:func:`in_level_share_region`, the 2026-08-24 cuts without the persistence conjunct) is reported
as **neither**: abstaining cannot put a single label on a profile that singles out neither
mechanism, and it can only remove a label. The tie-break reads the level-share region, not the
adopted correlation region (amendment 2026-10-01, fourth entry; the owner's decision on review
finding I2, ``controls/runners/`` chunk 5). It read the adopted one, so a persistent profile the
conjunct had removed from the correlation locus, with odd share ≥ 0.5, read *directional* where
both verified rules read neither: a random-sign push at 0.1σ, 10 against 20 windows, read
directional 8 times in 100 against 3. Now each label is exactly the verified rule's: directional is
the 5c82b21 rule, and correlation is the e120f59 conjunct inside it.

References
----------
- ``docs/pre_registration.md`` §7.6 (the rule), §7.4 Outcomes 1, 4 and 12 (what the loci mean).
- ``docs/amendments.md`` 2026-09-18 and its second entry (the two adopted changes).
- ``docs/preregistration_design_notes.md`` 2026-09-17 and 2026-09-18 (the arguments).
- ``docs/phase6_diagnostics.md`` 2026-09-17 and 2026-09-18, both entries each (the measurements
  that prompted the changes and the verifications that checked them).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Final

from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.test_b import TestBResult

#: The depth §7.6 reads — the L = 5 headline (§6.1); the level-5 conjunct needs level 5.
LEVEL_LOCUS_DEPTH: Final[int] = 5
#: The φ scaling §7.6 reads at, fixed: its cuts were derived and its two argued thresholds
#: verified at c = 0.5, and §7.6 is read there whatever c §9.1 locks for Test A (the owner's
#: decision on review finding K3, ``controls/runners/`` chunk 5; amendment 2026-10-01, second
#: entry). It was "the calibrated c", which the exact-M re-run could move, while the cuts could not.
LEVEL_LOCUS_C: Final[float] = 0.5
#: The sub-path scale §7.6 reads: the headline τ_s = 3. The persistence conjunct is defined on
#: 3-second sub-paths and every cut was measured there; a τ_s = 15 result is refused (K5, same
#: entry). §7.8-A6's robustness rung is read per level, not as a §7.6 locus.
LEVEL_LOCUS_TAU: Final[int] = SUBPATH_TAU_HEADLINE
#: Correlation region, level-2 share lower bound (§7.6, re-derived 2026-08-24). Fixed, not
#: recalibrated at lock (amendment 2026-10-06): no rule said how §9.2(e) would set it.
CORRELATION_LEVEL2_MIN: Final[float] = 0.25
#: Correlation region, level-5 share upper bound (§7.6, re-derived 2026-08-24; retained 2026-09-01;
#: fixed 2026-10-06, as the level-2 cut).
CORRELATION_LEVEL5_MAX: Final[float] = 0.15
#: §7.6's lock check (amendment 2026-10-06): at lock, at least this fraction of §9.2(e)'s
#: generator-(ii) replicates at ρ*, read at c = 0.5, must lie in the level-share region, or the
#: lock-in gate refuses. Measured: 94.4% at ρ* (187 of 198), 98.0% at ρ_w; a false failure is at
#: most 4e-6 at the rate's lower 95% bound, and the pre-amendment cuts, set on the level-5 median,
#: read 61.8% and fail with probability 1 − 2e-8 (``docs/phase6_diagnostics.md`` 2026-10-06).
LEVEL_SHARE_LOCK_MIN_RATE: Final[float] = 0.80
#: Correlation region, persistence share strict upper bound — fixed by argument (amendment
#: 2026-09-18, second entry): the fresh-each-second part must be the majority of the level-2 excess.
PERSISTENCE_SHARE_MAX: Final[float] = 0.5
#: Directional region, sign-breaking share lower bound — fixed by argument (amendment 2026-09-18).
DIRECTIONAL_ODD_SHARE_MIN: Final[float] = 0.5


class LevelLocus(str, Enum):
    """§7.6's three readings of a Test-B level decomposition."""

    #: The Outcome 4 / Outcome 1 locus — inter-egg correlation on the 1-second timescale.
    CORRELATION = "correlation"
    #: The Outcome 12 locus — a consistent-direction shift surviving XOR.
    DIRECTIONAL = "directional"
    #: "Total MMD elevated, no single mechanism localised" — including when both regions claim it.
    NEITHER = "neither"


def _level_share_region(total_mmd_squared: float, level_share: Mapping[int, float]) -> bool:
    """Return whether the level-share cuts hold on a positive total: the one place they are applied.

    Read by :meth:`LocusQuantities.in_level_share_region` and by :func:`level_share_region_rate`.
    A share is read only when the total is positive, so no share is needed where none is defined.
    """
    return (
        total_mmd_squared > 0.0
        and level_share[2] >= CORRELATION_LEVEL2_MIN
        and level_share[5] <= CORRELATION_LEVEL5_MAX
    )


@dataclass(frozen=True)
class LocusQuantities:
    """The four quantities §7.6 reads, and §7.6's rule on them.

    The one copy of the rule. :func:`classify_level_locus` and the three region predicates read a
    :class:`~gcpsig.supervised.test_b.TestBResult` through it (:meth:`of`), and the main-set
    outcome composer re-reads a Phase-3 record's own profile through it
    (:func:`gcpsig.supervised.main_set_outcome.locus_profile_failures`), so the rule a record's locus
    was read by and the rule it is audited by cannot drift apart. Factored out of the four
    functions on 2026-12-05, with their behaviour unchanged: ``tests/supervised/test_level_locus.py``
    holds the pre-refactor functions as its oracle.

    It refuses nothing. That the quantities are at the point the cuts are defined (L = 5, c = 0.5,
    τ_s = 3) and carry a sign-flip and persistence split is the caller's to establish:
    :func:`classify_level_locus` refuses a Test-B result that is not, and the composer a record
    profile that is not, or that is not finite.

    Attributes
    ----------
    total_mmd_squared
        The observed total MMD² the shares divide. No share is read unless it is positive.
    level_share
        Each level's share at c = 0.5, keyed by level; §7.6 reads levels 2 and 5.
    odd_share
        The sign-breaking share (:attr:`TestBResult.odd_share`).
    persistence_share
        The persistent part of the level-2 excess (:attr:`TestBResult.persistence_share`).
    """

    total_mmd_squared: float
    level_share: Mapping[int, float]
    odd_share: float
    persistence_share: float

    @classmethod
    def of(cls, result: TestBResult) -> LocusQuantities:
        """Return the quantities ``result`` carries, unchecked."""
        return cls(
            total_mmd_squared=result.total_mmd_squared,
            level_share=result.level_share,
            odd_share=result.odd_share,
            persistence_share=result.persistence_share,
        )

    def in_level_share_region(self) -> bool:
        """Return whether level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15, with a positive total."""
        return _level_share_region(self.total_mmd_squared, self.level_share)

    def in_correlation_region(self) -> bool:
        """Return whether the level-share region holds ∧ persistence share < 0.5."""
        return self.in_level_share_region() and self.persistence_share < PERSISTENCE_SHARE_MAX

    def in_directional_region(self) -> bool:
        """Return whether odd share ≥ 0.5, with a positive total."""
        return self.total_mmd_squared > 0.0 and self.odd_share >= DIRECTIONAL_ODD_SHARE_MIN

    def locus(self) -> LevelLocus:
        """Return §7.6's locus: ``NEITHER`` when the directional and level-share regions both hold.

        Otherwise correlation, then directional, then neither (:func:`classify_level_locus`).
        """
        directional = self.in_directional_region()
        if directional and self.in_level_share_region():
            return LevelLocus.NEITHER
        if self.in_correlation_region():
            return LevelLocus.CORRELATION
        if directional:
            return LevelLocus.DIRECTIONAL
        return LevelLocus.NEITHER


def _require_readable(result: TestBResult) -> None:
    if result.depth != LEVEL_LOCUS_DEPTH:
        raise ValueError(
            f"§7.6 reads the L = {LEVEL_LOCUS_DEPTH} decomposition; got depth={result.depth}"
        )
    if result.c_phi != LEVEL_LOCUS_C:
        raise ValueError(
            f"§7.6 is read at c = {LEVEL_LOCUS_C}, where its cuts were derived; got "
            f"c_phi={result.c_phi}"
        )
    if result.sub_window_tau != LEVEL_LOCUS_TAU:
        raise ValueError(
            f"§7.6 is read at the headline τ_s = {LEVEL_LOCUS_TAU}; got "
            f"sub_window_tau={result.sub_window_tau} (pass Test B its tau)"
        )
    if math.isnan(result.odd_share) or math.isnan(result.persistence_share):
        raise ValueError(
            "result carries no sign-flip or persistence split — its features are not the §5.1 lift"
        )
    read = {
        "total MMD²": result.total_mmd_squared,
        "odd share": result.odd_share,
        "persistence share": result.persistence_share,
        **{f"level-{n} share": share for n, share in result.level_share.items()},
    }
    unreadable = [name for name, value in read.items() if not math.isfinite(value)]
    if unreadable:
        raise ValueError(f"§7.6 reads finite quantities; not finite: {', '.join(unreadable)}")


def in_level_share_region(result: TestBResult) -> bool:
    """Return whether ``result`` meets the correlation region's level-share cuts alone.

    Level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15, with a positive total: the 2026-08-24 correlation
    region, before the persistence conjunct. §7.6's tie-break reads it (amendment 2026-10-01,
    fourth entry).

    Raises
    ------
    ValueError
        As :func:`classify_level_locus`.
    """
    _require_readable(result)
    return LocusQuantities.of(result).in_level_share_region()


def in_correlation_region(result: TestBResult) -> bool:
    """Return whether ``result`` lies in the adopted §7.6 correlation region.

    Level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15 ∧ persistence share < 0.5, with a positive total.

    Raises
    ------
    ValueError
        As :func:`classify_level_locus`.
    """
    _require_readable(result)
    return LocusQuantities.of(result).in_correlation_region()


def in_directional_region(result: TestBResult) -> bool:
    """Return whether ``result`` lies in the §7.6 directional region (adopted 2026-09-18).

    Odd share ≥ 0.5, with a positive total.

    Raises
    ------
    ValueError
        As :func:`classify_level_locus`.
    """
    _require_readable(result)
    return LocusQuantities.of(result).in_directional_region()


def classify_level_locus(result: TestBResult) -> LevelLocus:
    """Return the §7.6 locus of a Test-B result.

    Read only conditionally on a Test-A rejection (§7.6's heading); this function does not check
    that, because the rejection is Test A's verdict, not Test B's.

    Parameters
    ----------
    result
        A Test-B result at the headline depth, c = 0.5 and τ_s = 3, on the §5.1 feature map
        (§7.6 is read there whatever c §9.1 locks; this said "the locked c").

    Returns
    -------
    LevelLocus
        ``NEITHER`` when the observed total MMD² is not positive (no share is defined), when
        neither region holds, or when the directional region and the level-share region
        (:func:`in_level_share_region`) both do — whatever the persistence share.

    Raises
    ------
    ValueError
        If ``result`` is not at depth 5, c = 0.5 and τ_s = 3 — the only point the cuts are defined
        at — or carries no sign-flip or persistence split (features that are not the §5.1 lift), or
        any quantity the rule reads is not finite: a NaN total is not positive, so it would read
        ``NEITHER``, a result.
    """
    _require_readable(result)
    return LocusQuantities.of(result).locus()


def level_share_region_rate(level_mmds_unscaled: Sequence[Sequence[float]]) -> tuple[int, int]:
    """Count the replicates whose c = 0.5 shares lie in the level-share region: ``(k, n)``.

    §7.6's lock check (amendment 2026-10-06) reads §9.2(e) through this. Each row is one replicate's
    per-level MMD² at c = 1, levels 1..5; level n's MMD² at c = 0.5 is that times 0.5^(2n), exactly
    (the φ-scaling multiplies level n's coordinates by c^n). A replicate is in the region by the
    cuts :func:`in_level_share_region` applies, the same code since 2026-12-05: a positive total, a
    level-2 share of at least :data:`CORRELATION_LEVEL2_MIN` and a level-5 share of at most
    :data:`CORRELATION_LEVEL5_MAX`.

    Raises
    ------
    ValueError
        If there is no row, a row is not five finite numbers, or a value is not a number.
    """
    if not level_mmds_unscaled:
        raise ValueError("no replicate: §7.6's lock check reads §9.2(e)'s per-replicate shares")
    weights = [LEVEL_LOCUS_C ** (2 * n) for n in range(1, LEVEL_LOCUS_DEPTH + 1)]
    k = 0
    for row in level_mmds_unscaled:
        values = list(row)
        if len(values) != LEVEL_LOCUS_DEPTH or not all(
            isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
            for v in values
        ):
            raise ValueError(
                f"a replicate is not {LEVEL_LOCUS_DEPTH} finite level MMD² values: {row!r}"
            )
        # Not strict: the length is the guard above's to refuse, so it is the only refusal.
        scaled = [v * w for v, w in zip(values, weights, strict=False)]
        total = math.fsum(scaled)
        # The shares exist only on a positive total, the only one the cuts read them on.
        shares = {n: s / total for n, s in enumerate(scaled, 1)} if total > 0.0 else {}
        if _level_share_region(total, shares):
            k += 1
    return k, len(level_mmds_unscaled)
