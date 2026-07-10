"""Tests for the §6.8.7 anchor bracket (gcpsig.controls.anchor)."""

from __future__ import annotations

import math

import pytest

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

    def test_scales_inversely_with_sqrt_t_w(self) -> None:
        assert rho_window_equivalent(30, 3600) == pytest.approx(
            rho_window_equivalent(30, 900) / 2.0, rel=1e-12
        )

    def test_rejects_degenerate_inputs(self) -> None:
        with pytest.raises(ValueError):
            rho_window_equivalent(1, 900)
        with pytest.raises(ValueError):
            rho_window_equivalent(30, 0.0)

    def test_retired_anchor_is_far_above_bracket(self) -> None:
        # The documented ~123× / ~1,573× excess (§6.8.7).
        assert RETIRED_REALISTIC_RHO / rho_window_equivalent(30, 900) == pytest.approx(
            123.4, rel=0.01
        )
        assert RETIRED_REALISTIC_RHO / GCP_ANCHOR_XI0 == pytest.approx(1573.0, rel=0.01)

    def test_z0_matches_bancel(self) -> None:
        assert GCP_ANCHOR_Z0 == 0.334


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
