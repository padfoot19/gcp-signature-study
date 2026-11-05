"""Tests for the §6.8.7 anchor bracket (gcpsig.controls.anchor)."""

from __future__ import annotations

import math
from itertools import pairwise

import numpy as np
import pytest
from scipy import integrate, stats

from gcpsig.controls.anchor import (
    GCP_ANCHOR_XI0,
    GCP_ANCHOR_Z0,
    RETIRED_REALISTIC_RHO,
    bracket_grid,
    rho_window_equivalent,
)


class TestRhoWindowEquivalent:
    def test_headline_value_n30(self) -> None:
        # ρ_w(30, 900) = 0.334 / (29 · √450) ≈ 5.4293e-4 (§6.8.7).
        assert rho_window_equivalent(30, 900) == pytest.approx(
            0.334 / (29 * math.sqrt(450.0)), rel=1e-12
        )
        assert rho_window_equivalent(30, 900) == pytest.approx(5.43e-4, rel=1e-2)

    def test_late_era_value_n65(self) -> None:
        assert rho_window_equivalent(65, 900) == pytest.approx(2.46e-4, rel=1e-2)

    @pytest.mark.parametrize("n_eggs", [30, 65])
    def test_rho_w_reproduces_z0_under_the_gcp_event_z(self, n_eggs: int) -> None:
        """At ρ_w the GCP's own event Z has expectation Z₀, to 1% (the ``controls/`` round, F2).

        Oracle: the event Z as Bancel & Nelson (2008) p. 10 define it, the normal score of the
        network-variance χ² over T seconds ("derived from the signed, one-tailed probability
        values of the chi-squared variance statistics"). Under an equicorrelation ρ the network
        z has variance s = 1 + (N − 1)ρ, so the χ² is s·χ²_T and E[Z] = ∫ Φ⁻¹(F_T(s·x)) f_T(x) dx.
        The tests above re-type the formula; this checks the claim it encodes. The (N − 1) form
        gives −0.54% at both N, Bancel 2015's √(N(N − 1)) form −2.2% and −1.3%, the N form
        −3.8% and −2.1%.
        """
        t_w = 900.0
        s = 1.0 + (n_eggs - 1) * rho_window_equivalent(n_eggs, t_w)
        lo, hi = stats.chi2.ppf([1e-12, 1.0 - 1e-12], t_w)
        expected_z, _ = integrate.quad(
            lambda x: stats.norm.ppf(stats.chi2.cdf(s * x, t_w)) * stats.chi2.pdf(x, t_w),
            lo,
            hi,
            limit=400,
        )
        assert expected_z == pytest.approx(GCP_ANCHOR_Z0, rel=0.01)

    def test_scales_inversely_with_sqrt_t_w(self) -> None:
        assert rho_window_equivalent(30, 3600) == pytest.approx(
            rho_window_equivalent(30, 900) / 2.0, rel=1e-12
        )

    def test_rejects_degenerate_inputs(self) -> None:
        with pytest.raises(ValueError):
            rho_window_equivalent(1, 900)
        with pytest.raises(ValueError):
            rho_window_equivalent(30, 0.0)

    @pytest.mark.parametrize(
        ("n_eggs", "t_w", "z0"),
        [
            (30, math.inf, 0.334),
            (30, math.nan, 0.334),
            (math.inf, 900.0, 0.334),
            (2.5, 900.0, 0.334),
            (True, 900.0, 0.334),
            (30, 900.0, -0.334),
            (30, 900.0, 0.0),
            (30, 900.0, math.nan),
        ],
    )
    def test_rejects_non_finite_fractional_or_negative_inputs(
        self, n_eggs: float, t_w: float, z0: float
    ) -> None:
        """ρ_w came back 0.0 (the null) at an infinite duration or count, NaN at a NaN (lens 3, I5)."""
        with pytest.raises(ValueError):
            rho_window_equivalent(n_eggs, t_w, z0=z0)  # type: ignore[arg-type]

    def test_retired_anchor_is_far_above_bracket(self) -> None:
        # The documented ~123× / ~1,573× excess (§6.8.7).
        assert RETIRED_REALISTIC_RHO / rho_window_equivalent(30, 900) == pytest.approx(
            123.4, rel=0.01
        )
        assert RETIRED_REALISTIC_RHO / GCP_ANCHOR_XI0 == pytest.approx(1573.0, rel=0.01)

    def test_z0_matches_bancel(self) -> None:
        assert GCP_ANCHOR_Z0 == 0.334

    def test_xi0_is_the_registered_value(self) -> None:
        """§6.8.7 and Appendix A register ξ₀ = 4.26×10⁻⁵, the anchor every §9 value derives from.

        It was pinned only through a 1% ratio test, which 4.3e-5 (the "0.000043" §6.8.7 also quotes)
        and 4.28e-5 passed, while the gate's registered grid is computed from the same constant, so
        no audit would see it move (review, controls/runners chunk 4, K5).
        """
        assert GCP_ANCHOR_XI0 == 4.26e-5


class TestBracketGrid:
    def test_contains_both_anchors_and_is_sorted(self) -> None:
        grid = bracket_grid(n_eggs=30, T_w_seconds=900.0)
        rho_w = rho_window_equivalent(30, 900.0)
        assert any(abs(g - GCP_ANCHOR_XI0) < 1e-15 for g in grid)
        assert any(abs(g - rho_w) < 1e-15 for g in grid)
        assert list(grid) == sorted(grid)
        assert grid[0] == pytest.approx(GCP_ANCHOR_XI0 / 3.0, rel=1e-12)
        assert grid[-1] == pytest.approx(3.0 * rho_w, rel=1e-12)

    def test_default_point_count(self) -> None:
        # 9 log points + 2 anchors, no collisions at the headline geometry.
        assert len(bracket_grid(n_eggs=30, T_w_seconds=900.0)) == 11

    def test_rejects_tiny_grid(self) -> None:
        with pytest.raises(ValueError):
            bracket_grid(n_eggs=30, T_w_seconds=900.0, n_log_points=1)

    def test_a_nan_duration_is_refused_not_gridded(self) -> None:
        """It returned eleven points, nine of them NaN, the count §6.8.7 registers (lens 3, I5)."""
        with pytest.raises(ValueError):
            bracket_grid(n_eggs=30, T_w_seconds=math.nan)

    def test_two_log_points_is_the_smallest_legal_grid(self) -> None:
        """Only the rejected side of ``n_log_points >= 2`` was covered.

        Two log points is exactly the bracket endpoints, which is a degenerate but
        well-defined §9.2 grid; tightening the guard to ``< 3`` would refuse it and
        nothing failed.
        """
        grid = bracket_grid(n_eggs=30, T_w_seconds=900.0, n_log_points=2)
        rho_w = rho_window_equivalent(30, 900.0)
        assert len(grid) == 4  # both endpoints + both anchors, no collisions
        assert grid[0] == pytest.approx(GCP_ANCHOR_XI0 / 3.0, rel=1e-12)
        assert grid[-1] == pytest.approx(3.0 * rho_w, rel=1e-12)

    def test_the_grid_stays_strictly_increasing_across_geometries(self) -> None:
        """The property the dedup pass exists to guarantee, asserted where it holds.

        The near-duplicate filter at `anchor.py:130` carried eight surviving mutants
        in the 2026-08 audit, when the branch fired at no geometry searched. Searched
        exhaustively over ``n_log_points`` 2..59 at the headline geometry and 2..39
        across ``n_eggs`` in {10, 30, 50, 100} x ``T_w`` in {60, 300, 900, 3600} —
        roughly 600 combinations, zero collisions. The anchors ξ₀ and ρ_w simply do
        not land within 1e-9 relative of a geomspace point, so the filter is
        defensive rather than live.

        That is an empirical finding, not a proof: an exact coincidence needs the log
        spacing to divide the anchor offset exactly, which is not impossible, only
        absent everywhere it was looked for. So instead of contorting a test around a
        dead branch, this asserts the invariant the branch is there to protect — the
        grid comes back strictly increasing — which stays true whether or not a future
        geometry makes the filter fire.

        *(The coincidence can be built, 2026-10-30, the ``controls/`` round, chunk 1,
        lens 4, S2: the filter fires, and kept the log point over the anchor, at the
        geometries of the test below. Since 2026-11-05 two tests build it, and the
        filter's mutants are killed there; this paragraph said "none of them is
        killable" in the present tense, at a line number since moved, until lens 8, L8.)*
        """
        for n_eggs in (10, 30, 65, 100):
            for t_w in (60.0, 300.0, 900.0, 3600.0):
                for n_log in (2, 5, 9, 17):
                    grid = bracket_grid(n_eggs=n_eggs, T_w_seconds=t_w, n_log_points=n_log)
                    assert all(b > a for a, b in pairwise(grid)), (
                        f"grid not strictly increasing at N={n_eggs}, T_w={t_w}, n={n_log}"
                    )
                    assert len(grid) == n_log + 2, "a collision here would need the dedup pass"

    @pytest.mark.parametrize(
        "c",
        [1.0 / (1.0 - 1e-10), 1.0 - 1e-10],
        ids=["log-point-below-rho_w", "log-point-below-xi0"],
    )
    def test_an_anchor_a_log_point_collides_with_stays_exact(self, c: float) -> None:
        """Both anchors stay exact grid points where a log point lands within 1e-9 of each (S2).

        The grid is symmetric in log space. With ``hi / lo = (3c)⁴`` the log ratio ``r`` has
        ``r² = 3c``, so log point 2 is ``ξ₀·c`` and log point 6 is ``ρ_w / c``, and ρ_w is
        ``9·ξ₀·c⁴``. A log point sorting just below its anchor was kept and the anchor dropped:
        ρ_w at ``c > 1``, ξ₀ at ``c < 1``. The curve's ``power_at(ρ_w)`` and the gate's ρ_w
        lookup, both at 1e-12, then found no point (the ``controls/`` round, chunk 1, lens 4).
        """
        t_w = 2.0 * (GCP_ANCHOR_Z0 / (29 * 9.0 * GCP_ANCHOR_XI0 * c**4)) ** 2
        rho_w = rho_window_equivalent(30, t_w)
        log_points = np.geomspace(GCP_ANCHOR_XI0 / 3.0, 3.0 * rho_w, num=9)
        for anchor in (GCP_ANCHOR_XI0, rho_w):  # the geometry collides at both anchors
            assert np.min(np.abs(log_points - anchor)) <= 1e-9 * anchor
            assert anchor not in log_points
        grid = bracket_grid(n_eggs=30, T_w_seconds=t_w)
        assert GCP_ANCHOR_XI0 in grid
        assert rho_w in grid
        assert len(grid) == 9  # nine log points, two displaced by the two anchors
        expected = [float(p) for p in log_points]
        for anchor in (GCP_ANCHOR_XI0, rho_w):
            expected[int(np.argmin(np.abs(log_points - anchor)))] = anchor
        assert grid == tuple(expected), "each anchor takes its own log point's place, no other"

    @pytest.mark.parametrize("k", [1.0 + 5e-10, 1.0 - 5e-10], ids=["rho_w-above", "rho_w-below"])
    def test_two_anchors_within_the_tolerance_are_both_kept(self, k: float) -> None:
        """Where ρ_w lands within 1e-9 of ξ₀, neither anchor displaces the other.

        Oracle: ρ_w is ``ξ₀·k``, so the middle log point, ``√(ξ₀·ρ_w)``, sits between the two
        anchors and within 1e-9 of both. It is dropped; the second anchor then meets the first,
        and the grid keeps both. Reading the kept point before the last (a log point) instead
        of the last (an anchor) would put the second anchor in the first's place.
        """
        t_w = 2.0 * (GCP_ANCHOR_Z0 / (29 * GCP_ANCHOR_XI0 * k)) ** 2
        rho_w = rho_window_equivalent(30, t_w)
        assert 0.0 < abs(rho_w - GCP_ANCHOR_XI0) <= 1e-9 * GCP_ANCHOR_XI0
        log_points = [float(p) for p in np.geomspace(GCP_ANCHOR_XI0 / 3.0, 3.0 * rho_w, num=9)]
        far = [p for p in log_points if min(abs(p - GCP_ANCHOR_XI0), abs(p - rho_w)) > 1e-9 * p]
        assert len(far) == 8  # the middle log point is the one near the anchors
        grid = bracket_grid(n_eggs=30, T_w_seconds=t_w)
        assert grid == tuple(sorted([*far, GCP_ANCHOR_XI0, rho_w]))
