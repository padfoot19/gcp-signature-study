"""Tests for the §5.1 sub-path expected-signature feature map."""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime, timezone

import numpy as np
import pytest

from gcpsig.paths.features import (
    SUBPATH_TAU_HEADLINE,
    SUBPATH_TAU_ROBUSTNESS,
    NoCompleteSubpathError,
    complete_subpaths,
    lag_moment_readout,
    level2_persistence_words,
    pair_moment_readout,
    phi_weight,
    quadratic_word_mask,
    sign_flip_odd_mask,
    subpath_expected_signature,
    whole_window_echo,
    window_feature,
)
from gcpsig.paths.signature import _level_offsets, truncated_signature
from gcpsig.paths.transforms import cumulative_sum, lead_lag, time_augment
from gcpsig.paths.window import Window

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


class TestOnlyCompleteSubPathsEnterTheFeature:
    """A sub-window holding a second no egg reports is left out of the mean (§5.1).

    Amendment 2026-11-11, fourth entry. The series carries ``0.0`` at such a second, which is a
    placeholder and not a draw of the network: read as an increment it shrank the sub-path's
    second moment, and a network outage in one arm of a contrast read as an effect. Oracles: the
    explicit construction over the complete sub-windows, the same series with those sub-windows
    cut out, and a series whose sub-paths are all alike, where the mean is any one of them.
    """

    @staticmethod
    def _reported(n_seconds: int, unreported: tuple[int, ...]) -> np.ndarray:
        flags = np.ones(n_seconds, dtype=bool)
        flags[list(unreported)] = False
        return flags

    def test_with_every_second_reported_it_is_the_feature_to_the_byte(self) -> None:
        net = _RNG.standard_normal(60)
        for tau in (SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS):
            masked = subpath_expected_signature(
                net, tau=tau, depth=4, reported=np.ones(60, dtype=bool)
            )
            assert np.array_equal(masked, subpath_expected_signature(net, tau=tau, depth=4))

    def test_it_is_the_mean_over_the_complete_sub_windows(self) -> None:
        # Seconds 4, 30-32 and 59 unreported: sub-windows 1, 10 and 19 of 20 are incomplete.
        net = _RNG.standard_normal(60)
        reported = self._reported(60, (4, 30, 31, 32, 59))
        kept = [j for j in range(20) if j not in (1, 10, 19)]
        expected = np.mean(
            [_explicit(net[j * 3 : (j + 1) * 3], 3, 4, 1) for j in kept],
            axis=0,
        )
        got = subpath_expected_signature(net, tau=3, depth=4, reported=reported)
        np.testing.assert_allclose(got, expected, rtol=1e-12)
        # And it is not the mean over all 20 with the unreported seconds read as they stand.
        assert not np.allclose(got, subpath_expected_signature(net, tau=3, depth=4), rtol=1e-6)

    def test_it_is_the_feature_of_the_series_with_those_sub_windows_cut_out(self) -> None:
        net = _RNG.standard_normal(60)
        reported = self._reported(60, (4, 30, 31, 32, 59))
        cut = np.concatenate([net[j * 3 : (j + 1) * 3] for j in range(20) if j not in (1, 10, 19)])
        assert np.array_equal(
            subpath_expected_signature(net, tau=3, depth=4, reported=reported),
            subpath_expected_signature(cut, tau=3, depth=4),
        )

    def test_an_unreported_second_takes_its_whole_sub_window_and_no_other(self) -> None:
        net = _RNG.standard_normal(60)
        reported = self._reported(60, (4,))
        base = subpath_expected_signature(net, tau=3, depth=4, reported=reported)
        # Second 4 is in sub-window 1 (seconds 3-5): none of its three values is read.
        for second in (3, 4, 5):
            moved = net.copy()
            moved[second] += 1.0
            assert np.array_equal(
                subpath_expected_signature(moved, tau=3, depth=4, reported=reported), base
            )
        # Its neighbours on either side still are.
        for second in (2, 6):
            moved = net.copy()
            moved[second] += 1.0
            assert not np.array_equal(
                subpath_expected_signature(moved, tau=3, depth=4, reported=reported), base
            )

    @pytest.mark.parametrize("tau", [SUBPATH_TAU_HEADLINE, SUBPATH_TAU_ROBUSTNESS])
    def test_an_outage_leaves_the_scale_alone(self, tau: int) -> None:
        """Every sub-path of a ``tau``-periodic series is the same path, so the mean is that path.

        With a third of the series unreported and carried as zeros, the mean over the complete
        sub-paths is still that one signature, on every draw. Read as increments, the zeros pull
        the level-2 energy down, which is the artefact §4.5 said coverage does not cost.

        The pull is a tendency, not a law of every draw: at tau = 3 one draw in about 26 leaves
        the level-2 norm above 0.9 of the true one (20,000 draws, 2026-12-06, max 0.999; at
        tau = 15 none, max 0.741). So the contrast is read as the mean over 64 draws (median
        about 0.70 at either scale), from a generator of the test's own: drawn from the module's
        shared generator, the period depended on which tests ran first, and xdist's grouping of
        2026-12-06 handed it a draw at 0.905 (Vanda gate job 1699693).
        """
        rng = np.random.default_rng(20261206 + tau)
        start, end = _level_offsets(4, 4)[1]
        ratios = []
        for _ in range(64):
            period = rng.standard_normal(tau)
            net = np.tile(period, 12)
            one = subpath_expected_signature(period, tau=tau, depth=4)
            reported = np.ones(net.size, dtype=bool)
            reported[4 * tau : 8 * tau] = False
            outage = net.copy()
            outage[~reported] = 0.0  # what Window.network_z_series carries there
            np.testing.assert_allclose(
                subpath_expected_signature(outage, tau=tau, depth=4, reported=reported),
                one,
                rtol=1e-12,
                atol=1e-12,
            )
            imputed = subpath_expected_signature(outage, tau=tau, depth=4)
            ratios.append(np.linalg.norm(imputed[start:end]) / np.linalg.norm(one[start:end]))
        assert np.mean(ratios) < 0.9

    def test_a_series_with_no_complete_sub_window_has_no_feature(self) -> None:
        net = _RNG.standard_normal(60)
        every_third = self._reported(60, tuple(range(0, 60, 3)))
        with pytest.raises(NoCompleteSubpathError):
            subpath_expected_signature(net, tau=3, depth=4, reported=every_third)
        # One complete sub-window is enough.
        every_third[0] = True
        np.testing.assert_allclose(
            subpath_expected_signature(net, tau=3, depth=4, reported=every_third),
            _explicit(net[:3], 3, 4, 1),
            rtol=1e-12,
        )

    def test_no_feature_is_a_value_error_a_caller_can_tell_apart(self) -> None:
        assert issubclass(NoCompleteSubpathError, ValueError)

    def test_the_dropped_remainder_is_not_read(self) -> None:
        # tau = 7 leaves seconds 56-59 outside every sub-window; unreported, they change nothing.
        net = _RNG.standard_normal(60)
        reported = self._reported(60, (56, 57, 58, 59))
        assert np.array_equal(
            subpath_expected_signature(net, tau=7, depth=4, reported=reported),
            subpath_expected_signature(net, tau=7, depth=4),
        )

    @pytest.mark.parametrize(
        "reported",
        [
            np.ones(59, dtype=bool),
            np.ones((60, 1), dtype=bool),
            np.ones(60, dtype=np.float64),
        ],
        ids=["short", "two-dimensional", "not-boolean"],
    )
    def test_reported_is_one_boolean_per_second(self, reported: np.ndarray) -> None:
        with pytest.raises(ValueError):
            subpath_expected_signature(_RNG.standard_normal(60), tau=3, depth=4, reported=reported)


class TestCompleteSubpaths:
    """Which sub-windows are complete, read from the per-second flags."""

    def test_a_sub_window_is_complete_when_every_second_is_reported(self) -> None:
        reported = np.ones(12, dtype=bool)
        reported[[4, 9, 10]] = False
        assert complete_subpaths(reported, tau=3).tolist() == [True, False, True, False]
        assert complete_subpaths(reported, tau=4).tolist() == [True, False, False]

    def test_the_trailing_remainder_belongs_to_no_sub_window(self) -> None:
        reported = np.ones(11, dtype=bool)
        reported[10] = False
        assert complete_subpaths(reported, tau=5).tolist() == [True, True]

    def test_a_series_shorter_than_tau_has_none(self) -> None:
        assert complete_subpaths(np.ones(2, dtype=bool), tau=3).tolist() == []

    @pytest.mark.parametrize(
        ("reported", "tau"),
        [
            (np.ones(6, dtype=bool), 1),
            (np.ones((6, 2), dtype=bool), 3),
            (np.ones(6, dtype=np.int64), 3),
        ],
        ids=["tau-below-two", "two-dimensional", "not-boolean"],
    )
    def test_malformed_input_is_refused(self, reported: np.ndarray, tau: int) -> None:
        with pytest.raises(ValueError):
            complete_subpaths(reported, tau=tau)


class TestLevelOneIsTheWindowIncrementOverM:
    """Level 1 of the §5.1 feature is the whole-window level-1 block divided by m.

    Oracle: level 1 of a path's signature is its total increment (Chen's identity at level 1),
    and each sub-path's lift runs its time channels 0 → 1 and its value channels 0 → the segment
    sum. So the mean over m sub-paths is (1, S/m, 1, S/m), S the sum of the m·τ seconds used,
    against the whole window's (1, S, 1, S). A per-level permutation p-value is invariant to that
    rescaling, so level-1 verdicts do not depend on the construction. §6.8 item 4 said the
    sub-path "partially restores the level-1-null property"; it cannot (review, chunk 3, C1;
    amendment 2026-09-26, sixth entry).
    """

    @pytest.mark.parametrize(("tau", "n_seconds"), [(3, 900), (15, 60), (7, 60), (60, 60)])
    def test_level_one_is_the_increment_over_m(self, tau: int, n_seconds: int) -> None:
        net = _RNG.standard_normal(n_seconds)
        m = n_seconds // tau
        s = float(net[: m * tau].sum())
        level_1 = subpath_expected_signature(net, tau=tau, depth=4)[:4]
        np.testing.assert_allclose(level_1, [1.0, s / m, 1.0, s / m], rtol=1e-12, atol=1e-12)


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


class TestQuadraticWordMask:
    """The coordinates exactly quadratic in the z-steps (the lag readout's inputs).

    Oracle — degree: a word with ``k`` path letters is homogeneous of degree ``k`` in the steps,
    so scaling the series by ``s`` scales exactly the ``k = 2`` coordinates by ``s²``. The count
    oracle is combinatorial: choose the two path positions, two path channels for each, two time
    channels for each of the other ``n − 2`` letters.
    """

    def test_the_marked_coordinates_scale_as_the_square_and_no_others_do(self) -> None:
        """At τ_s = 15 every coordinate is live (asserted), so every mask entry is tested."""
        net = np.random.default_rng(20260918).standard_normal(4 * SUBPATH_TAU_ROBUSTNESS)
        base = subpath_expected_signature(net, tau=SUBPATH_TAU_ROBUSTNESS, depth=5)
        scaled = subpath_expected_signature(2.0 * net, tau=SUBPATH_TAU_ROBUSTNESS, depth=5)
        assert np.all(base != 0.0)
        mask = quadratic_word_mask(depth=5)
        np.testing.assert_allclose(scaled[mask], 4.0 * base[mask], rtol=1e-12, atol=0.0)
        assert not np.any(np.isclose(scaled[~mask], 4.0 * base[~mask], rtol=1e-9, atol=0.0))

    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_the_count_per_level_is_combinatorial(self, depth: int) -> None:
        mask = quadratic_word_mask(depth=depth)
        for level, (start, end) in enumerate(_level_offsets(4, depth), start=1):
            expected = math.comb(level, 2) * 2**level
            assert int(mask[start:end].sum()) == expected, level


class TestPairMomentReadout:
    """The exact inverse from §5.1 features to the sub-path second moments.

    Oracle — the moments themselves, computed from the steps with no signature code. A single
    sub-path's feature is that path's signature, so its readout must return ``x_i x_j``; a
    window's is the mean over sub-paths. The two design claims the §7.8-C2 argument rests on —
    level 2 sees only the totals, levels 2–3 are blind exactly to the middle step's variance
    against the outer two — are tested on pairs of windows constructed by hand to differ only
    in what the claim says is invisible.
    """

    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_it_returns_the_products_of_the_steps(self, depth: int) -> None:
        readout, pairs = pair_moment_readout(tau=SUBPATH_TAU_HEADLINE, depth=depth)
        assert pairs == ((0, 0), (1, 1), (2, 2), (0, 1), (0, 2), (1, 2))
        rng = np.random.default_rng(20260918 + depth)
        for _ in range(50):
            # Unequal scales: the identity must not lean on stationarity.
            x = rng.standard_normal(3) * rng.uniform(0.2, 3.0, 3)
            feature = subpath_expected_signature(x, tau=SUBPATH_TAU_HEADLINE, depth=depth)
            direct = np.array([x[i] * x[j] for i, j in pairs])
            np.testing.assert_allclose(readout @ feature, direct, rtol=0.0, atol=1e-10)

    def test_on_a_window_it_returns_the_mean_over_sub_paths(self) -> None:
        readout, pairs = pair_moment_readout(tau=SUBPATH_TAU_HEADLINE, depth=5)
        z = np.random.default_rng(3).standard_normal(900)
        blocks = z.reshape(300, 3)
        direct = np.array([np.mean(blocks[:, i] * blocks[:, j]) for i, j in pairs])
        feature = subpath_expected_signature(z, tau=SUBPATH_TAU_HEADLINE, depth=5)
        np.testing.assert_allclose(readout @ feature, direct, rtol=0.0, atol=1e-12)

    def test_level_two_sees_only_the_totals(self) -> None:
        """(1, 1, 0) and (1, 0, 1): equal Σx² and Σ_{i<j} x_i x_j, lag-1 against lag-2."""
        lag1 = subpath_expected_signature(np.array([1.0, 1.0, 0.0]), tau=3, depth=5)
        lag2 = subpath_expected_signature(np.array([1.0, 0.0, 1.0]), tau=3, depth=5)
        mask = quadratic_word_mask(depth=5)
        (l2_start, l2_end), (l3_start, l3_end) = _level_offsets(4, 5)[1:3]
        l2, l3 = slice(l2_start, l2_end), slice(l3_start, l3_end)
        np.testing.assert_allclose(lag1[l2][mask[l2]], lag2[l2][mask[l2]], rtol=0.0, atol=1e-14)
        assert not np.allclose(lag1[l3][mask[l3]], lag2[l3][mask[l3]], rtol=0.0, atol=1e-6)
        readout, pairs = pair_moment_readout(tau=3, depth=5)
        assert dict(zip(pairs, readout @ lag1, strict=True))[(0, 1)] == pytest.approx(1.0)
        assert dict(zip(pairs, readout @ lag2, strict=True))[(0, 2)] == pytest.approx(1.0)

    def test_levels_two_and_three_are_blind_to_the_middle_step_variance(self) -> None:
        """Windows whose mean moments differ by exactly (−½, 1, −½, 0, 0, 0)·1: equal at levels
        2–3, told apart at level 4 — which is why depth 4 is the least that inverts."""
        outer = subpath_expected_signature(np.array([1.0, 0, 0, 0, 0, 1.0]), tau=3, depth=5)
        middle = subpath_expected_signature(np.array([0, 1.0, 0, 0, 1.0, 0]), tau=3, depth=5)
        mask = quadratic_word_mask(depth=5)
        offsets = _level_offsets(4, 5)
        low = np.zeros_like(mask)
        low[offsets[1][0] : offsets[2][1]] = True
        np.testing.assert_allclose(outer[mask & low], middle[mask & low], rtol=0.0, atol=1e-14)
        level4 = np.zeros_like(mask)
        level4[offsets[3][0] : offsets[3][1]] = True
        assert not np.allclose(outer[mask & level4], middle[mask & level4], rtol=0.0, atol=1e-6)

    def test_the_readout_is_read_only(self) -> None:
        readout, _ = pair_moment_readout(tau=3, depth=5)
        with pytest.raises(ValueError):
            readout[0, 0] = 1.0

    def test_the_robustness_rung_is_refused(self) -> None:
        """τ_s = 15: 444 quadratic coordinates cannot carry 120 moments."""
        with pytest.raises(ValueError):
            pair_moment_readout(tau=SUBPATH_TAU_ROBUSTNESS, depth=5)


class TestLagMomentReadout:
    """Per-lag means of the sub-path products.

    Oracle — the same products computed from the series directly: row ``k`` of the readout
    applied to a window's feature equals the mean over sub-paths of
    ``(1/(τ−k)) Σ_i x_i x_{i+k}``.
    """

    def test_rows_are_the_per_lag_means_over_the_window(self) -> None:
        z = np.random.default_rng(11).standard_normal(900)
        blocks = z.reshape(300, 3)
        direct = [
            np.mean(blocks**2),
            np.mean(blocks[:, :2] * blocks[:, 1:]),
            np.mean(blocks[:, 0] * blocks[:, 2]),
        ]
        feature = subpath_expected_signature(z, tau=3, depth=5)
        np.testing.assert_allclose(
            lag_moment_readout(tau=3, depth=5) @ feature, direct, rtol=0.0, atol=1e-12
        )

    def test_a_window_long_offset_adds_its_square_to_every_lag(self) -> None:
        """The mechanism the reading calls flat: a constant μ adds μ² to every lag, plus a cross
        term with mean zero."""
        z = np.random.default_rng(12).standard_normal(900)
        readout = lag_moment_readout(tau=3, depth=5)
        base = readout @ subpath_expected_signature(z, tau=3, depth=5)
        shifted = readout @ subpath_expected_signature(z + 0.5, tau=3, depth=5)
        blocks = z.reshape(300, 3)
        # μ² plus the cross term μ·(mean of the two steps in each product), computed directly.
        cross = [
            2 * np.mean(blocks),
            np.mean(blocks[:, :2] + blocks[:, 1:]),
            np.mean(blocks[:, 0] + blocks[:, 2]),
        ]
        np.testing.assert_allclose(
            shifted - base, 0.25 + 0.5 * np.asarray(cross), rtol=0.0, atol=1e-12
        )


def _echo_window(unreported: tuple[int, ...] = (), *, seconds: int = 60, seed: int = 0) -> Window:
    """A three-egg window; at each listed second every egg is silent."""
    rng = np.random.default_rng(seed)
    trial_sums = rng.binomial(200, 0.5, size=(seconds, 3)).astype(np.float32)
    valid = np.ones((seconds, 3), dtype=bool)
    valid[list(unreported), :] = False
    trial_sums[~valid] = np.nan
    return Window(
        t_start=datetime(2020, 1, 1, tzinfo=timezone.utc),
        duration_seconds=seconds,
        egg_ids=(1, 2, 3),
        trial_sums=trial_sums,
        valid_mask=valid,
    )


class TestTheWholeWindowEcho:
    """§5.1's echo reads only windows with every second reported (amendment 2026-11-13, fourth
    entry: it kept such a second as a zero increment). Oracles: the window's own flags written
    by hand, its whole-window path, and the feature map at τ_s = T."""

    def test_it_reads_complete_windows_and_leaves_out_the_rest_by_position(self) -> None:
        windows = [_echo_window(seed=1), _echo_window((17,), seed=2), _echo_window(seed=3)]
        echo = whole_window_echo(windows)
        assert echo.read == (0, 2) and echo.left_out == (1,)
        assert len(echo.paths) == 2
        for path, position in zip(echo.paths, echo.read, strict=True):
            assert np.array_equal(path, windows[position].network_path())

    @pytest.mark.parametrize("second", [0, 30, 59])
    def test_one_unreported_second_anywhere_leaves_the_window_out(self, second: int) -> None:
        echo = whole_window_echo([_echo_window((second,))])
        assert echo.read == () and echo.left_out == (0,) and echo.paths == ()

    def test_a_second_one_egg_reports_is_reported(self) -> None:
        """One egg is enough: the network average divides by the eggs that reported."""
        window = _echo_window()
        valid = window.valid_mask.copy()
        valid[10, :2] = False
        sums = window.trial_sums.copy()
        sums[~valid] = np.nan
        partial = replace(window, trial_sums=sums, valid_mask=valid)
        assert whole_window_echo([partial]).read == (0,)

    def test_a_read_windows_echo_is_the_feature_at_tau_equal_to_t(self) -> None:
        """§5.1: the echo "is byte-identical to this feature map evaluated at τ_s = T"."""
        window = _echo_window(seed=4)
        (path,) = whole_window_echo([window]).paths
        assert np.array_equal(
            truncated_signature(path, 4),
            window_feature(window, tau=window.duration_seconds, depth=4),
        )

    def test_a_left_out_window_has_no_feature_at_tau_equal_to_t(self) -> None:
        """The echo's rule is the feature's at m = 1, so the two never disagree on a window."""
        window = _echo_window((5,))
        assert whole_window_echo([window]).left_out == (0,)
        with pytest.raises(NoCompleteSubpathError):
            window_feature(window, tau=window.duration_seconds, depth=4)

    def test_no_windows_read_nothing(self) -> None:
        echo = whole_window_echo([])
        assert (echo.paths, echo.read, echo.left_out) == ((), (), ())
