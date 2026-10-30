"""GCP-scale effect-size anchor: the §6.8.7 two-quantity bracket.

Implements ``docs/pre_registration.md`` §6.8.7 (amendment 2026-07-10):
the two anchor quantities that define "GCP scale" for every synthetic
injection, and the log-spaced injection grid that spans them.

* ``GCP_ANCHOR_XI0`` — ξ₀, the *measured* time-averaged inter-RNG pair
  correlation over registered event periods, on Bancel 2015's reduced set
  of 381 events (p. 11; p. 8 gives 0.000043 "for the event data", and
  Table 1's ξ̄ = 4.2×10⁻⁵ ± 0.7×10⁻⁵ over 2.1×10¹⁰ pair-products is the
  356 standard-analysis events'). The field-model (M_F) anchor: an average,
  about which Bancel's Test 3 measures minutes-long fluctuations (pp. 12–14).
* ``rho_window_equivalent(N, T_w)`` — ρ_w, the window-equivalent
  equicorrelation that reproduces the mean per-event Z entirely within
  one analyzed §5.3 window: ρ_w = Z₀ / ((N−1)·√(T_w/2)), Z₀ = 0.334, the
  formal result on 439 events. The selection/onset-concentrated (M_S)
  anchor. Convention: the (N−1) form of Bancel & Nelson (2008) Eq. 4.10,
  which under the GCP's event Z (the normal score of the network-variance
  χ²) reproduces Z₀ to 0.5% at N = 30 and 65, T_w = 900 s; Bancel 2015's
  first-order relation Z = ξ·√(T·N(N−1)/2), exact for his pair-product
  statistic, gives a ρ 1.7% lower at N = 30.

*(Until 2026-10-30 this called Bancel's relation "exact" and paired
"ξ₀ = 0.000043 = 4.26×10⁻⁵" with Z₀ as one event set's values:
``docs/amendments.md`` 2026-10-30, second entry, findings F2 and F3.)*

The retired anchor ρ = 0.067 = (1/3)/(N−1) at N = 6 (the pre-amendment
``DEFAULT_REALISTIC_RHO``) read the per-*event* Z₀ ≈ 1/3 σ as a
per-*second* sustained correlation, omitting √(T₀/2); it exceeds ρ_w by
~123× (N = 30) and ξ₀ by ~1,573×.

References
----------
- ``docs/pre_registration.md`` §6.8.7 (amendment 2026-07-10).
- ``docs/references/bancel_anchor_provenance.md`` — verbatim extracts,
  page references and SHA-256 hashes of the in-hand sources.
- Bancel & Nelson (2008), JSE 22(4) 481–500, Eqs. 4.1–4.3, 4.10.
- Bancel (2015), "An Analysis of the Global Consciousness Project",
  in *Evidence for Psi* (McFarland), Table 1 and "Field and selection
  models".
"""

from __future__ import annotations

import math
from typing import Final

import numpy as np

#: Z₀ — the mean per-event z-score of the GCP formal experiment
#: (Bancel 2015: "the formal result stood at 0.334, on 439 events").
GCP_ANCHOR_Z0: Final[float] = 0.334

#: ξ₀ — the measured time-averaged inter-RNG pair correlation over
#: registered event periods (Bancel 2015 p. 11, the reduced 381-event set).
#: The lower (field-model) edge of the §6.8.7 bracket.
GCP_ANCHOR_XI0: Final[float] = 4.26e-5

#: Retired pre-amendment anchor, kept as a named constant so diagnostics
#: can reference it explicitly. Never used as a calibration target.
RETIRED_REALISTIC_RHO: Final[float] = 0.067


def rho_window_equivalent(
    n_eggs: int,
    T_w_seconds: float,
    *,
    z0: float = GCP_ANCHOR_Z0,
) -> float:
    """ρ_w(N, T_w) = Z₀ / ((N−1)·√(T_w/2)) — the §6.8.7 upper anchor.

    Parameters
    ----------
    n_eggs
        Active-egg count N of the analyzed window. An integer ≥ 2.
    T_w_seconds
        Analyzed window duration in seconds. Finite and > 0.
    z0
        Per-event z-score being re-expressed. Finite and > 0. Defaults to
        the measured GCP value Z₀ = 0.334.

    Returns
    -------
    float
        The window-equivalent equicorrelation. At the headline
        geometry: ``rho_window_equivalent(30, 900) ≈ 5.43×10⁻⁴`` and
        ``rho_window_equivalent(65, 900) ≈ 2.46×10⁻⁴``.
    """
    # NaN passed both comparisons, so ρ_w came back NaN, or 0.0 (the null) at an infinite
    # duration or egg count, and a fractional N or a negative Z₀ was read; refused since
    # 2026-10-30 (the ``controls/`` round, chunk 1, lens 3, I5).
    if isinstance(n_eggs, bool) or not isinstance(n_eggs, (int, np.integer)) or n_eggs < 2:
        raise ValueError(f"n_eggs must be an integer ≥ 2; got {n_eggs!r}")
    if not (math.isfinite(T_w_seconds) and T_w_seconds > 0.0):
        raise ValueError(f"T_w_seconds must be finite and > 0; got {T_w_seconds}")
    if not (math.isfinite(z0) and z0 > 0.0):
        raise ValueError(f"z0 must be finite and > 0; got {z0}")
    return float(z0 / ((n_eggs - 1) * math.sqrt(T_w_seconds / 2.0)))


def bracket_grid(
    *,
    n_eggs: int,
    T_w_seconds: float,
    n_log_points: int = 9,
) -> tuple[float, ...]:
    """Build the §9.2 injection ρ-grid: log-spaced over [ξ₀/3, 3·ρ_w] + anchors.

    Per ``docs/pre_registration.md`` §6.8.7/§9.2: a log-spaced grid
    spanning ``[ξ₀/3, 3·ρ_w(n_eggs, T_w)]`` with **both bracket anchors
    included as named grid points** (ξ₀ and ρ_w are inserted exactly; a log
    point within relative tolerance 1e-9 of a kept point is dropped, so an
    anchor is never the one displaced).

    Returns
    -------
    tuple of float
        Sorted, deduplicated grid. With the default ``n_log_points = 9``
        and headline geometry (N = 30, T_w = 900) this yields 11 points.
    """
    if n_log_points < 2:
        raise ValueError(f"n_log_points must be ≥ 2; got {n_log_points}")
    rho_w = rho_window_equivalent(n_eggs, T_w_seconds)
    lo = GCP_ANCHOR_XI0 / 3.0
    hi = 3.0 * rho_w
    anchors = {GCP_ANCHOR_XI0, rho_w}
    points = sorted({*(float(p) for p in np.geomspace(lo, hi, num=n_log_points)), *anchors})
    deduped: list[float] = []
    for p in points:
        if deduped and abs(p - deduped[-1]) <= 1e-9 * max(abs(p), abs(deduped[-1])):
            # The earlier of two near-equal points was kept, so a log point just below an anchor
            # displaced it, and the consumers' 1e-12 lookups of ρ_w found no point; an anchor
            # displaces the log point since 2026-10-30 (the ``controls/`` round, chunk 1, lens 4, S2).
            if p not in anchors:
                continue
            if deduped[-1] not in anchors:
                deduped[-1] = p
                continue
        deduped.append(p)
    return tuple(deduped)
