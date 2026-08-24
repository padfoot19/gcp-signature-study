"""Tests for the §5.1 sub-path expected-signature feature map."""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    SUBPATH_TAU_ROBUSTNESS,
    phi_weight,
    subpath_expected_signature,
)
from gcpsig.paths.signature import _level_offsets, truncated_signature
from gcpsig.paths.transforms import cumulative_sum, lead_lag, time_augment

_RNG = np.random.default_rng(20260711)


def _explicit(net: np.ndarray, tau: int, depth: int, m: int) -> np.ndarray:
    return np.asarray(
        np.mean(
            [
                truncated_signature(
                    lead_lag(
                        time_augment(
                            np.concatenate(([0.0], cumulative_sum(net[j * tau : (j + 1) * tau]))),
                            T=float(tau),
                        )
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


class TestEverySecondEntersTheFeature:
    """The property the 2026-08-19 origin-restart amendment restored.

    A signature is translation-invariant, so a sub-path whose cumulative sum starts at the
    segment's *first value* depends only on the segment's later increments — the sub-window's
    first second sets an origin and is then discarded, exactly and at every level. At the
    headline τ_s\\* = 3 that silently removed a third of every window and left two increments
    where §5.1's rationale ("three increments … both lag-1 and lag-2 dependence") claims three.
    Measured before the fix: perturbing every sub-window's first second moved the 1364-dim
    feature by 2.8e-16, and lag-2-only dependence went undetected at p = 0.79 (p = 0.0005
    after). See ``docs/amendments.md`` 2026-08-19 and ``docs/phase6_diagnostics.md``.
    """

    @pytest.mark.parametrize("tau", [2, 3, 5, 15])
    def test_first_second_of_every_sub_window_moves_the_feature(self, tau: int) -> None:
        net = _RNG.standard_normal(900)
        base = subpath_expected_signature(net, tau=tau, depth=4)
        perturbed = net.copy()
        perturbed[0::tau] += 5.0
        moved = subpath_expected_signature(perturbed, tau=tau, depth=4)
        assert np.abs(base - moved).max() > 1.0, (
            f"tau={tau}: the feature is invariant to each sub-window's first second — "
            "the cumulative sum is starting at the segment's first value again"
        )

    def test_sub_path_carries_tau_increments(self) -> None:
        """Three increments at τ_s\\* = 3, which is what the §5.1 rationale asserts."""
        segment = np.array([7.0, 2.0, -3.0])
        path = time_augment(np.concatenate(([0.0], cumulative_sum(segment))), T=3.0)
        increments = np.diff(path, axis=0)
        assert increments.shape[0] == 3
        np.testing.assert_allclose(increments[:, 1], segment, rtol=1e-12)


class TestFeatureLayerDepthContract:
    """``phi_weight`` validated through ``_level_offsets``, which had no depth guard (F11).

    ``depth = 0`` produced an empty offset list and then
    ``IndexError: list index out of range`` from ``offsets[-1][1]`` — a shape-contract
    violation surfacing as a bare index error — and ``_level_offsets(4, -3)`` silently
    returned ``[]``. Exercised here through ``phi_weight``, the public entry point, rather
    than against ``_level_offsets`` directly: a guard is only real at the call site
    (``docs/testing_instructions.md`` §2.5).
    """

    @pytest.mark.parametrize("depth", [0, -3])
    def test_undescribable_depths_raise_a_value_error(self, depth: int) -> None:
        """The public contract: a ``ValueError``, not an ``IndexError``.

        This does **not** pin ``_level_offsets``' own guard — measured: deleting it leaves
        this green, because ``_validate_feature_dim`` reaches ``truncated_signature_dim``
        first and that raises the same type. Two guards, one exception type
        (``docs/testing_instructions.md`` §2.6). The one below pins the other.
        """
        with pytest.raises(ValueError):
            phi_weight(np.zeros((2, 4)), c=1.0, depth=depth)

    @pytest.mark.parametrize("depth", [0, -3])
    def test_level_offsets_rejects_the_depth_directly(self, depth: int) -> None:
        """Deliberately against the primitive — here it *is* a call-site boundary.

        ``_level_offsets`` is imported directly by ``controls.runners.event_set_calibration``,
        ``controls.runners.era_uniformity`` and ``supervised.test_c``, each of which passes a
        ``spec.depth`` through **without validating it**. For those three the primitive is
        the only guard there is, so §2.5's "test the call site" is satisfied by testing it —
        there is no other layer between them and the empty-offset-list ``IndexError``.
        """
        with pytest.raises(ValueError):
            _level_offsets(4, depth)

    def test_a_small_depth_is_still_allowed(self) -> None:
        """Deliberately **not** restricted to the pre-registered ``{4, 5, 6}``.

        This function re-weights an already-computed matrix rather than computing a
        pre-registered object, and Study 2's sweep tests exercise it at ``depth = 1`` to
        keep a fixture small — the same reasoning ``signature.LOCKED_PHI_C_GRID`` records
        for not enforcing the c-grid at the primitive. Enforcement lives in
        ``truncated_signature``, which every real feature passes through.
        """
        out = phi_weight(np.ones((2, 4)), c=2.0, depth=1)
        np.testing.assert_allclose(out, np.full((2, 4), 2.0))
