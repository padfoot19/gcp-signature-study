"""§7.6 — which mechanism locus a Test-B rejection points to: correlation, directional, or neither.

Status — proposed, not yet adopted
----------------------------------
This module implements §7.6 in the form **proposed on 2026-09-17**
(``docs/preregistration_design_notes.md`` 2026-09-17). §7.6 as written still carries the
directional cut re-derived 2026-08-24 (level-5 share ≳ 0.45 ∧ level-2 share ≲ 0.10), and it
keeps carrying it until the verification pre-committed in that note has run and
``docs/amendments.md`` records the change. Nothing on the confirmatory path calls this module
yet; the verification does, so that it measures the rule as implemented rather than a copy of
its thresholds typed into a harness.

Why the directional region is rebuilt
-------------------------------------
The retired region reads the level-5 share. At the locked c = 0.5 a consistent-direction shift
reaches it only when the shift is enormous — about 0.37σ per egg, some 60σ per 900-s window,
roughly 180× the GCP's reported per-event effect — because below that the shift's energy sits
at levels 1 and 3, not 5 (``docs/phase6_diagnostics.md`` 2026-09-17). A directional effect at
the scale the study is built for was routed to "neither", so Outcome 12 was unreachable where
it would matter.

The rebuilt region reads a different quantity, :attr:`TestBResult.odd_share`: the fraction of
the detected difference carried by the signature coordinates that flip sign when the network
z-series is negated. That quantity is tied to the mechanism by an identity rather than by a
calibrated spread across levels:

- **Direction-free effects give it expectation exactly 0**, at every size — inter-egg
  correlation, variance inflation, temporal correlation, and a shift whose sign varies evenly
  across events (:func:`gcpsig.paths.features.sign_flip_odd_mask`).
- **A consistent-direction shift gives it 0.59–1.00** in expectation across every size from
  GCP scale to 1σ per egg, tending to 1 as the shift shrinks.

So the threshold is fixed by what "directional dominant" means — the sign-breaking part is the
**majority** of the detected difference, ``odd_share ≥ 0.5`` — not selected from a calibration
run. The verification checks that choice; it does not make it.

The correlation region is unchanged
-----------------------------------
Level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15, at c = 0.5, re-derived 2026-08-24 and retained
2026-09-01. The one new interaction: a profile both regions claim (a correlational level
profile whose detected difference is nonetheless mostly sign-breaking — a mixture of the two
mechanisms) is reported as **neither**. The alternatives were to hand it to either branch;
abstaining is the only choice that cannot put a label on a mechanism the profile does not
single out, and it can only *remove* a correlational label, never add one — the safe
direction for the branch that carries the study's expected outcome.

What this rule does not do: a shift whose sign varies evenly across events has no consistent
direction, so it is correctly not directional — but its level profile matches inter-egg
correlation, and the correlation region labels it correlational. That is a limitation of the
correlation branch, measured and recorded in ``docs/phase6_diagnostics.md`` 2026-09-17, and
left as a decision of its own.

References
----------
- ``docs/pre_registration.md`` §7.6 (the rule), §7.4 Outcomes 4 and 12 (what the loci mean).
- ``docs/preregistration_design_notes.md`` 2026-09-17 (the proposal and its verification).
- ``docs/phase6_diagnostics.md`` 2026-09-17 (the measurements behind it).
"""

from __future__ import annotations

import math
from enum import Enum
from typing import Final

from gcpsig.supervised.test_b import TestBResult

#: The depth §7.6 reads — the L = 5 headline (§6.1); the level-5 conjunct needs level 5.
LEVEL_LOCUS_DEPTH: Final[int] = 5
#: The φ scaling the correlation cuts were derived at (§9.1 selection, provisional pre-lock).
LEVEL_LOCUS_C: Final[float] = 0.5
#: Correlation region, level-2 share lower bound (§7.6, re-derived 2026-08-24).
CORRELATION_LEVEL2_MIN: Final[float] = 0.25
#: Correlation region, level-5 share upper bound (§7.6, re-derived 2026-08-24; retained 2026-09-01).
CORRELATION_LEVEL5_MAX: Final[float] = 0.15
#: Directional region, sign-breaking share lower bound — fixed by argument, not calibrated.
DIRECTIONAL_ODD_SHARE_MIN: Final[float] = 0.5


class LevelLocus(str, Enum):
    """§7.6's three readings of a Test-B level decomposition."""

    #: The Outcome 4 / Outcome 1 locus — the inter-egg-correlation structure.
    CORRELATION = "correlation"
    #: The Outcome 12 locus — a consistent-direction shift surviving XOR.
    DIRECTIONAL = "directional"
    #: "Total MMD elevated, no single mechanism localised" — including when both regions claim it.
    NEITHER = "neither"


def classify_level_locus(result: TestBResult) -> LevelLocus:
    """Return the §7.6 locus of a Test-B result.

    Read only conditionally on a Test-A rejection (§7.6's heading); this function does not
    check that, because the rejection is Test A's verdict, not Test B's.

    Parameters
    ----------
    result
        A Test-B result at the headline depth and the locked c, on the §5.1 feature map.

    Returns
    -------
    LevelLocus
        ``NEITHER`` when the observed total MMD² is not positive (no share is defined), or when
        the correlation and directional regions both hold.

    Raises
    ------
    ValueError
        If ``result`` is not at depth 5 and c = 0.5 — the only point the correlation cuts are
        defined at — or carries no sign-flip split (features that are not the §5.1 lift).
    """
    if result.depth != LEVEL_LOCUS_DEPTH:
        raise ValueError(
            f"§7.6 reads the L = {LEVEL_LOCUS_DEPTH} decomposition; got depth={result.depth}"
        )
    if result.c_phi != LEVEL_LOCUS_C:
        raise ValueError(
            f"§7.6's cuts are defined at the locked c = {LEVEL_LOCUS_C}; got c_phi={result.c_phi}"
        )
    if math.isnan(result.odd_share):
        raise ValueError(
            "result carries no sign-flip split — its features are not the §5.1 4-channel lift"
        )
    if result.total_mmd_squared <= 0.0:
        return LevelLocus.NEITHER
    correlation = (
        result.level_share[2] >= CORRELATION_LEVEL2_MIN
        and result.level_share[5] <= CORRELATION_LEVEL5_MAX
    )
    directional = result.odd_share >= DIRECTIONAL_ODD_SHARE_MIN
    if correlation and directional:
        return LevelLocus.NEITHER
    if correlation:
        return LevelLocus.CORRELATION
    if directional:
        return LevelLocus.DIRECTIONAL
    return LevelLocus.NEITHER
