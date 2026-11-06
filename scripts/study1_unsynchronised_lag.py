"""What the unsynchronised eggs cost and buy: lag-0 excess and lag contamination, closed form and measured.

``errors.html`` names seven eggs "probably off by a few seconds". §4.2 excludes them from Phases 3-5
(amendment 2026-11-05). This script records what that does to the second moments Phase 3 reads, on
a network carrying a shared per-second factor at correlation ``rho``:

    z_i(t) = sqrt(rho) f(t - d_i) + sqrt(1 - rho) e_i(t),   Z(t) = N^(-1/2) sum_i z_i(t).

With ``k`` eggs at offset ``d`` and ``N - k`` at 0, the lag-m autocovariance of ``Z`` is

    gamma_0 = 1 + rho [k(k-1) + (N-k)(N-k-1)] / N,    gamma_d = rho k (N-k) / N,

and 0 at any other lag. An offset egg's pair with an unshifted egg moves from lag 0 to lag ``d``,
and a pair of eggs sharing an offset stays at lag 0. Excluding the ``k`` eggs gives
``gamma_0 = 1 + rho (N-k-1)`` and nothing elsewhere. With no offset at all, ``gamma_0 = 1 + rho (N-1)``.

Each cell is measured through the production path: ``subpath_expected_signature`` then
``lag_moment_readout``, at the headline ``tau = 3``, ``T = 900``, ``L = 5``. ``rho`` is set far
above the GCP scale so that a few hundred windows resolve the moments. The moments are linear in
``rho``, and that linearity is what lets the recorded table scale them down to the anchor.

The seed is this measurement's own (``CLAUDE.md``, the dated-measurement exception), fixed here
before any replicate.

References
----------
- ``docs/phase2_diagnostics.md`` 2026-11-05 (the result).
- ``docs/pre_registration.md`` §4.2, §7.6, §7.8-C2, §6.8.7.
"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt

from gcpsig.paths.features import lag_moment_readout, subpath_expected_signature

SEED = 20_261_105
RHO = 0.05
T = 900
TAU = 3
DEPTH = 5
N_WINDOWS = 400
K = 7
NETWORKS = (30, 65)
OFFSETS = (1, 2, 3)

#: The §6.8.7 anchor, ``rho_w(N, 900 s)``, at the two calibration network sizes.
ANCHOR = {30: 5.4e-4, 65: 2.5e-4}
#: Headline event count (nominal) and matched baselines per event (§4.5, §6.8.7).
N_EVENTS = 450
N_BASELINES = 10


def closed_form(n: int, k: int, offset: int) -> tuple[float, float, float]:
    """Return ``(gamma_0, gamma_1, gamma_2)`` for ``k`` of ``n`` eggs at ``offset``; 0 means none."""
    if offset == 0 or k == 0:
        return 1.0 + RHO * (n - 1), 0.0, 0.0
    gamma_0 = 1.0 + RHO * (k * (k - 1) + (n - k) * (n - k - 1)) / n
    gamma_lag = RHO * k * (n - k) / n
    return gamma_0, gamma_lag if offset == 1 else 0.0, gamma_lag if offset == 2 else 0.0


def network_series(
    rng: np.random.Generator, n: int, k: int, offset: int
) -> npt.NDArray[np.float64]:
    """Draw one window's ``Z(t)``: ``k`` of the ``n`` eggs read the shared factor ``offset`` late."""
    shared = rng.standard_normal(T + offset)
    on_time = shared[offset:]
    late = shared[:T]
    noise = rng.standard_normal((T, n))
    z = math.sqrt(1.0 - RHO) * noise
    z[:, : n - k] += math.sqrt(RHO) * on_time[:, None]
    z[:, n - k :] += math.sqrt(RHO) * late[:, None]
    series: npt.NDArray[np.float64] = z.sum(axis=1) / math.sqrt(n)
    return series


def measure(
    rng: np.random.Generator, n: int, k: int, offset: int
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return the mean and standard error over windows of the production readout's three lags."""
    readout = lag_moment_readout(tau=TAU, depth=DEPTH)
    moments = np.stack(
        [
            readout
            @ subpath_expected_signature(network_series(rng, n, k, offset), tau=TAU, depth=DEPTH)
            for _ in range(N_WINDOWS)
        ]
    )
    return moments.mean(axis=0), moments.std(axis=0, ddof=1) / math.sqrt(N_WINDOWS)


def excess_standard_errors() -> tuple[float, float, float]:
    """Return the standard errors of the event-minus-baseline excesses: ``gamma_1``, ``gamma_2``, ``d``.

    Under the null a one-second step's lag-1 product over ``m = T / TAU`` disjoint sub-paths has
    variance ``1 / (2m)``, and its lag-2 product ``1 / m``, and the two are uncorrelated.
    """
    m = T // TAU
    scale = (1.0 + 1.0 / N_BASELINES) / N_EVENTS
    var_1, var_2 = scale / (2 * m), scale / m
    return math.sqrt(var_1), math.sqrt(var_2), math.sqrt(var_2 + var_1 / 4.0)


def main() -> None:
    """Print the measured cells beside the closed form, then the scaling to the anchor."""
    rng = np.random.default_rng(SEED)
    print(f"seed {SEED}, rho {RHO}, T {T}, tau {TAU}, L {DEPTH}, {N_WINDOWS} windows per cell")
    print(f"{'cell':28}{'lag':>4}{'closed':>10}{'measured':>10}{'se':>9}{'z':>7}")
    for n in NETWORKS:
        cells = [
            (f"N={n} no offset", n, K, 0),
            (f"N={n} excluded (N={n - K})", n - K, 0, 0),
            *[(f"N={n} k={K} at +{d} s", n, K, d) for d in OFFSETS],
        ]
        for name, size, k, offset in cells:
            expected = closed_form(size, k, offset)
            mean, se = measure(rng, size, k, offset)
            for lag in range(TAU):
                z = (mean[lag] - expected[lag]) / se[lag]
                print(
                    f"{name:28}{lag:>4}{expected[lag]:>10.4f}{mean[lag]:>10.4f}{se[lag]:>9.4f}{z:>7.2f}"
                )

    se_1, se_2, se_d = excess_standard_errors()
    print(
        f"\nexcess standard errors at {N_EVENTS} events: gamma_1 {se_1:.5f}  gamma_2 {se_2:.5f}  d {se_d:.5f}"
    )
    print(
        f"{'N':>4}{'excess, no offset':>19}{'retained, offset':>18}{'excluded':>10}{'gamma_d':>10}{'share +1':>10}{'share +2':>10}"
    )
    for n in NETWORKS:
        none = n - 1
        retained = (K * (K - 1) + (n - K) * (n - K - 1)) / n
        excluded = n - K - 1
        lagged = K * (n - K) / n
        # §7.6's persistence share: the part of the level-2 total carried by products of different
        # seconds, 2(2 gamma_1 + gamma_2) over 3 gamma_0-excess + 2(2 gamma_1 + gamma_2).
        share_1 = 4 * lagged / (3 * retained + 4 * lagged)
        share_2 = 2 * lagged / (3 * retained + 2 * lagged)
        print(
            f"{n:>4}{none:>19.2f}{retained:>18.2f}{excluded:>10.2f}{lagged:>10.2f}{share_1:>10.3f}{share_2:>10.3f}"
        )
    print("\nscaled to the §6.8.7 anchor, worst case (all seven active, one common offset):")
    for n in NETWORKS:
        gamma = ANCHOR[n] * K * (n - K) / n
        print(
            f"  N={n}: rho_w {ANCHOR[n]:.1e}  gamma_d {gamma:.5f}  z(+1 s) {gamma / se_1:.2f}  "
            f"z(+2 s) {gamma / se_2:.2f}  z(d, +1 s) {0.5 * gamma / se_d:.2f}  "
            f"size for a resolved DECAYING read {2 * 1.96 * se_d / gamma:.1f} x anchor"
        )


if __name__ == "__main__":
    main()
