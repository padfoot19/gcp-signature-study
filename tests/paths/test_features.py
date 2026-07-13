"""Tests for the §5.1 sub-path expected-signature feature map."""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    SUBPATH_TAU_ROBUSTNESS,
    subpath_expected_signature,
)
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.transforms import cumulative_sum, lead_lag, time_augment

_RNG = np.random.default_rng(20260711)


def _explicit(net: np.ndarray, tau: int, depth: int, m: int) -> np.ndarray:
    return np.asarray(
        np.mean(
            [
                truncated_signature(
                    lead_lag(
                        time_augment(cumulative_sum(net[j * tau : (j + 1) * tau]), T=float(tau))
                    ),
                    depth,
                )
                for j in range(m)
            ],
            axis=0,
        )
    )


class TestSubpathExpectedSignature:
    def test_matches_explicit_construction(self) -> None:
        net = _RNG.standard_normal(60)
        got = subpath_expected_signature(net, tau=15, depth=4)
        np.testing.assert_allclose(got, _explicit(net, 15, 4, 4), rtol=1e-12)

    def test_trailing_remainder_dropped(self) -> None:
        # §5.1: τ ∤ T drops the trailing T mod τ seconds (never arising on
        # the locked grid; the general contract is disclosed).
        net = _RNG.standard_normal(60)
        got = subpath_expected_signature(net, tau=7, depth=4)
        np.testing.assert_allclose(got, _explicit(net, 7, 4, 8), rtol=1e-12)

    def test_locked_scales_divide_locked_grid(self) -> None:
        for tau in (SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS):
            for t_seconds in (60, 300, 900, 3600):
                assert t_seconds % tau == 0
            # Test-D duration perturbations (±25 %, ±50 % of the locked T's)
            # are multiples of 15 s and hence of both locked scales.
            for t_seconds in (30, 90, 225, 375, 450, 675, 1125, 1350, 1800, 2700, 4500, 5400):
                assert t_seconds % tau == 0

    def test_rejects_degenerate_tau(self) -> None:
        net = _RNG.standard_normal(60)
        with pytest.raises(ValueError):
            subpath_expected_signature(net, tau=1, depth=4)
        with pytest.raises(ValueError):
            subpath_expected_signature(net, tau=61, depth=4)

    def test_dimension_matches_whole_window_signature(self) -> None:
        net = _RNG.standard_normal(60)
        sub = subpath_expected_signature(net, tau=3, depth=5)
        whole = truncated_signature(lead_lag(time_augment(cumulative_sum(net), T=60.0)), 5)
        assert sub.shape == whole.shape == (1364,)
