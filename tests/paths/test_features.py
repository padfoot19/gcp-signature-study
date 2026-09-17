"""Tests for the §5.1 sub-path expected-signature feature map."""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    SUBPATH_TAU_ROBUSTNESS,
    level2_persistence_words,
    phi_weight,
    sign_flip_odd_mask,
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


class TestSignFlipOddMask:
    """The sign-flip parity of the §5.1 feature coordinates (§7.6's directional region).

    Oracle — a mathematical identity: an iterated integral is multilinear in the increments of
    the channels its word names, and negating the z-series negates the two path channels of the
    lift while leaving both time channels fixed, so ``S^w(lift(−z)) = (−1)^k S^w(lift(z))`` for
    a word with ``k`` path letters. Every test below checks the mask against that identity on
    the real feature map, or against a count that follows from it, never against the mask's own
    construction.
    """

    @pytest.mark.parametrize("tau", [SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS])
    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_negating_the_series_negates_exactly_the_marked_coordinates(
        self, tau: int, depth: int
    ) -> None:
        """Exact equality: negation is exact in IEEE arithmetic, so no tolerance is needed.

        A coordinate that is zero reads the same under either sign, so it cannot test its mask
        entry. At τ_s = 15 every coordinate is live at every locked depth, which is asserted, so
        that case tests the whole mask. At τ_s = 3 and depth 6 some level-6 words are
        *structurally* zero — the 3-second lift has only six linear pieces — and are exactly
        zero in both directions, so they are consistent with any mask and are covered by the
        τ_s = 15 case instead.
        """
        net = np.random.default_rng(20260917 + tau + depth).standard_normal(4 * tau)
        forward = subpath_expected_signature(net, tau=tau, depth=depth)
        negated = subpath_expected_signature(-net, tau=tau, depth=depth)
        if tau == SUBPATH_TAU_ROBUSTNESS:
            assert np.all(forward != 0.0)
        mask = sign_flip_odd_mask(depth=depth)
        np.testing.assert_array_equal(negated, np.where(mask, -forward, forward))

    def test_a_wrong_channel_assignment_fails_the_identity(self) -> None:
        """The identity has power against the likely transcription error: a wrong column pair."""
        net = np.random.default_rng(7).standard_normal(12)
        forward = subpath_expected_signature(net, tau=3, depth=5)
        negated = subpath_expected_signature(-net, tau=3, depth=5)
        for wrong in [(0, 2), (1, 2), (0, 1), (1,), (3,)]:
            mask = sign_flip_odd_mask(depth=5, path_channels=wrong)
            assert not np.array_equal(negated, np.where(mask, -forward, forward)), wrong

    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_exactly_half_of_every_level_is_marked(self, depth: int) -> None:
        """Counting identity: over a 4-letter alphabet with 2 path letters, the words of length n
        with an odd number of path letters number (4ⁿ − (4 − 2·2)ⁿ) / 2 = 4ⁿ / 2 — the odd
        coefficients of (2 + 2x)ⁿ."""
        mask = sign_flip_odd_mask(depth=depth)
        for level, (start, end) in enumerate(_level_offsets(4, depth), start=1):
            assert int(mask[start:end].sum()) == 4**level // 2

    @pytest.mark.parametrize("bad", [(), (4,), (-1,), (1, 1)])
    def test_rejects_an_undescribable_channel_set(self, bad: tuple[int, ...]) -> None:
        with pytest.raises(ValueError):
            sign_flip_odd_mask(depth=5, path_channels=bad)


class TestLevel2PersistenceWords:
    """The two level-2 coordinates the proposed §7.6 persistence share reads.

    Oracle — two mathematical identities of the lead-lag lift, applied to a single sub-path so
    the feature is that path's signature: the area identity ``S^{lead,lag} − S^{lag,lead} =
    Σ(Δx)²`` (the property lead-lag exists for; ``docs/testing_instructions.md`` §1) and the
    shuffle identity ``S^{lead,lag} + S^{lag,lead} = (ΣΔx)²``. Right-hand sides are computed from
    the steps directly, with no signature code.
    """

    @pytest.mark.parametrize("tau", [SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS])
    def test_the_coordinates_are_the_squared_steps_and_the_cross_products(self, tau: int) -> None:
        lead_lag, lag_lead = level2_persistence_words()
        rng = np.random.default_rng(20260917 + tau)
        for _ in range(20):
            x = rng.standard_normal(tau)
            level2 = subpath_expected_signature(x, tau=tau, depth=4)[4:20]
            squares = float((x**2).sum())
            cross = float((x.sum() ** 2 - squares) / 2)
            assert level2[lead_lag] - level2[lag_lead] == pytest.approx(
                squares, rel=1e-12, abs=1e-12
            )
            assert level2[lag_lead] == pytest.approx(cross, rel=1e-12, abs=1e-12)

    def test_the_positions_are_not_the_symmetric_words(self) -> None:
        """Power check: the lead-lead word (D²/2) satisfies neither identity on a live path."""
        lead_lag, lag_lead = level2_persistence_words()
        x = np.array([0.7, -1.3, 0.4])
        level2 = subpath_expected_signature(x, tau=3, depth=4)[4:20]
        lead_lead = 1 * 4 + 1
        squares = float((x**2).sum())
        cross = float((x.sum() ** 2 - squares) / 2)
        assert level2[lead_lead] != pytest.approx(cross, abs=1e-6)
        assert level2[lead_lag] - level2[lead_lead] != pytest.approx(squares, abs=1e-6)
        assert (lead_lag, lag_lead) == (7, 13)

    @pytest.mark.parametrize("bad", [(1, 1), (4, 1), (-1, 3)])
    def test_rejects_an_undescribable_pair(self, bad: tuple[int, int]) -> None:
        with pytest.raises(ValueError):
            level2_persistence_words(path_channels=bad)
