"""Tests for ``gcpsig.paths.transforms``."""

from __future__ import annotations

import math

import iisignature
import numpy as np
import pytest

from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    network_average,
    time_augment,
    z_score,
)

SQRT_50 = math.sqrt(50.0)


# ---------------------------------------------------------------------------
# z_score
# ---------------------------------------------------------------------------


class TestZScore:
    def test_basic_formula_1d(self) -> None:
        arr = np.array([100.0, 110.0, 90.0, 100.0 + SQRT_50], dtype=np.float64)
        out = z_score(arr)
        np.testing.assert_allclose(out, np.array([0.0, 10.0 / SQRT_50, -10.0 / SQRT_50, 1.0]))

    def test_basic_formula_2d_vectorised(self) -> None:
        arr = np.full((10, 3), 100.0, dtype=np.float32)
        arr[0, 0] = 100.0 + SQRT_50
        arr[5, 2] = 100.0 - 2.0 * SQRT_50
        out = z_score(arr)
        assert out.shape == (10, 3)
        assert out.dtype == np.float64
        assert out[0, 0] == pytest.approx(1.0)
        assert out[5, 2] == pytest.approx(-2.0)
        # Untouched cells are exactly 0.
        np.testing.assert_array_equal(out[1, :], np.zeros(3))

    def test_nan_imputed_to_zero(self) -> None:
        arr = np.array([100.0, np.nan, 110.0, np.nan], dtype=np.float64)
        out = z_score(arr)
        assert np.isfinite(out).all()
        assert out[1] == 0.0
        assert out[3] == 0.0
        assert out[2] == pytest.approx(10.0 / SQRT_50)

    def test_nan_imputation_preserves_non_nan(self) -> None:
        # A NaN in row 0, col 1 must not contaminate other cells.
        arr = np.array([[100.0, np.nan, 110.0], [90.0, 105.0, np.nan]], dtype=np.float64)
        out = z_score(arr)
        assert out[0, 1] == 0.0
        assert out[1, 2] == 0.0
        assert out[0, 0] == pytest.approx(0.0)
        assert out[0, 2] == pytest.approx(10.0 / SQRT_50)
        assert out[1, 1] == pytest.approx(5.0 / SQRT_50)

    def test_dtype_is_float64(self) -> None:
        arr = np.full(5, 100.0, dtype=np.float32)
        assert z_score(arr).dtype == np.float64

    def test_empty_input(self) -> None:
        out = z_score(np.array([], dtype=np.float64))
        assert out.shape == (0,)
        assert out.dtype == np.float64

    def test_all_nan_input(self) -> None:
        arr = np.full(5, np.nan, dtype=np.float64)
        out = z_score(arr)
        np.testing.assert_array_equal(out, np.zeros(5))

    def test_reproducibility(self) -> None:
        rng = np.random.default_rng(0)
        arr = rng.normal(100.0, math.sqrt(50.0), size=(50, 4)).astype(np.float64)
        np.testing.assert_array_equal(z_score(arr), z_score(arr))


# ---------------------------------------------------------------------------
# cumulative_sum
# ---------------------------------------------------------------------------


class TestCumulativeSum:
    def test_1d_basic(self) -> None:
        out = cumulative_sum(np.array([1.0, 2.0, 3.0]))
        np.testing.assert_array_equal(out, np.array([1.0, 3.0, 6.0]))

    def test_2d_along_axis_zero(self) -> None:
        arr = np.array([[1.0, 10.0], [2.0, 20.0], [3.0, 30.0]])
        out = cumulative_sum(arr)
        np.testing.assert_array_equal(out[:, 0], np.array([1.0, 3.0, 6.0]))
        np.testing.assert_array_equal(out[:, 1], np.array([10.0, 30.0, 60.0]))

    def test_dtype_is_float64(self) -> None:
        arr = np.array([1.0, 2.0], dtype=np.float32)
        assert cumulative_sum(arr).dtype == np.float64

    def test_single_sample(self) -> None:
        out = cumulative_sum(np.array([3.5]))
        np.testing.assert_array_equal(out, np.array([3.5]))

    def test_empty(self) -> None:
        out = cumulative_sum(np.array([], dtype=np.float64))
        assert out.shape == (0,)


# ---------------------------------------------------------------------------
# time_augment
# ---------------------------------------------------------------------------


class TestTimeAugment:
    def test_1d_shape_and_columns(self) -> None:
        x = np.array([7.0, 8.0, 9.0])
        out = time_augment(x, T=3.0)
        assert out.shape == (3, 2)
        np.testing.assert_array_equal(out[:, 0], np.array([0.0, 1.0 / 3.0, 2.0 / 3.0]))
        np.testing.assert_array_equal(out[:, 1], x)

    def test_2d_shape_and_columns(self) -> None:
        x = np.array([[7.0, 70.0], [8.0, 80.0]])
        out = time_augment(x, T=2.0)
        assert out.shape == (2, 3)
        np.testing.assert_array_equal(out[:, 0], np.array([0.0, 0.5]))
        np.testing.assert_array_equal(out[:, 1:], x)

    def test_2d_non_square_shape_and_columns(self) -> None:
        """Rows and channels must be distinguishable — the square fixture above is not.

        The output buffer is allocated as ``(n, arr.shape[1] + 1)``. With a 2x2
        fixture ``arr.shape[0]`` and ``arr.shape[1]`` are the same number, so a
        row/channel mix-up in that allocation is invisible. Three seconds of four
        eggs separates them, and is also the shape the Phase-2 pipeline actually
        feeds this function.
        """
        x = np.arange(12.0).reshape(3, 4)
        out = time_augment(x, T=3.0)
        assert out.shape == (3, 5)
        np.testing.assert_array_equal(out[:, 0], np.array([0.0, 1.0 / 3.0, 2.0 / 3.0]))
        np.testing.assert_array_equal(out[:, 1:], x)

    def test_time_in_unit_half_open(self) -> None:
        # τ ∈ [0, 1) when n == T.
        x = np.zeros(60)
        out = time_augment(x, T=60.0)
        assert out[0, 0] == 0.0
        assert out[-1, 0] == pytest.approx(59.0 / 60.0)
        assert out[-1, 0] < 1.0

    def test_t_validation(self) -> None:
        with pytest.raises(ValueError, match="strictly positive"):
            time_augment(np.zeros(3), T=0.0)
        with pytest.raises(ValueError, match="strictly positive"):
            time_augment(np.zeros(3), T=-1.0)

    def test_3d_rejected(self) -> None:
        with pytest.raises(ValueError, match="1-D or 2-D"):
            time_augment(np.zeros((2, 2, 2)), T=1.0)

    def test_single_sample(self) -> None:
        out = time_augment(np.array([42.0]), T=1.0)
        assert out.shape == (1, 2)
        assert out[0, 0] == 0.0
        assert out[0, 1] == 42.0

    def test_dtype_is_float64(self) -> None:
        out = time_augment(np.array([1.0], dtype=np.float32), T=1.0)
        assert out.dtype == np.float64


# ---------------------------------------------------------------------------
# lead_lag
# ---------------------------------------------------------------------------


class TestLeadLag:
    def test_length_invariant_1d(self) -> None:
        for n in (1, 2, 3, 5, 10):
            out = lead_lag(np.zeros(n))
            assert out.shape == (2 * n - 1, 2)

    def test_endpoints_match_original(self) -> None:
        x = np.array([3.0, 5.0, 7.0, 11.0])
        out = lead_lag(x)
        # First sample: (lead, lag) = (x_0, x_0).
        assert out[0, 0] == 3.0
        assert out[0, 1] == 3.0
        # Last sample: (lead, lag) = (x_{n-1}, x_{n-1}).
        assert out[-1, 0] == 11.0
        assert out[-1, 1] == 11.0

    def test_explicit_small_example(self) -> None:
        # x = (a, b, c). Length 2*3 - 1 = 5.
        x = np.array([10.0, 20.0, 30.0])
        out = lead_lag(x)
        expected = np.array(
            [
                [10.0, 10.0],  # j=0: (x_0, x_0)
                [20.0, 10.0],  # j=1: (x_1, x_0)
                [20.0, 20.0],  # j=2: (x_1, x_1)
                [30.0, 20.0],  # j=3: (x_2, x_1)
                [30.0, 30.0],  # j=4: (x_2, x_2)
            ]
        )
        np.testing.assert_array_equal(out, expected)

    def test_single_sample(self) -> None:
        out = lead_lag(np.array([42.0]))
        np.testing.assert_array_equal(out, np.array([[42.0, 42.0]]))

    def test_multivariate_shape(self) -> None:
        x = np.zeros((6, 3))
        out = lead_lag(x)
        assert out.shape == (2 * 6 - 1, 2 * 3)

    def test_multivariate_block_ordering_columns(self) -> None:
        # Morrill 2021 §3.2 block layout: leads in cols [0, d), lags in [d, 2d).
        # Two channels: x[:, 0] = (1, 2), x[:, 1] = (10, 20).
        x = np.array([[1.0, 10.0], [2.0, 20.0]])
        out = lead_lag(x)
        # Expected length 2*2 - 1 = 3.
        # j=0: lead = lag = x_0 = (1, 10)  → row [1, 10, 1, 10]
        # j=1: lead = x_1 = (2, 20), lag = x_0 = (1, 10) → row [2, 20, 1, 10]
        # j=2: lead = lag = x_1 = (2, 20)  → row [2, 20, 2, 20]
        expected = np.array(
            [
                [1.0, 10.0, 1.0, 10.0],
                [2.0, 20.0, 1.0, 10.0],
                [2.0, 20.0, 2.0, 20.0],
            ]
        )
        np.testing.assert_array_equal(out, expected)

    def test_per_channel_independence(self) -> None:
        # Lead-lag of a 2-D path equals stacking per-channel lead-lags column-wise
        # under the Morrill block layout: leads in cols [0, d), lags in [d, 2d).
        rng = np.random.default_rng(42)
        x = rng.normal(size=(7, 4))
        d = x.shape[1]
        out = lead_lag(x)
        for c in range(d):
            ll_c = lead_lag(x[:, c])
            np.testing.assert_array_equal(out[:, c], ll_c[:, 0])
            np.testing.assert_array_equal(out[:, d + c], ll_c[:, 1])

    def test_zero_length_rejected(self) -> None:
        with pytest.raises(ValueError, match="at least one sample"):
            lead_lag(np.array([], dtype=np.float64))

    def test_3d_rejected(self) -> None:
        with pytest.raises(ValueError, match="1-D or 2-D"):
            lead_lag(np.zeros((2, 2, 2)))

    def test_dtype_is_float64(self) -> None:
        out = lead_lag(np.array([1.0, 2.0], dtype=np.float32))
        assert out.dtype == np.float64

    @pytest.mark.parametrize("n", [2, 3, 5, 9, 20])
    def test_level_two_antisymmetry_is_the_quadratic_variation(self, n: int) -> None:
        r"""The published *purpose* of the transform, not its published layout.

        Morrill et al. 2021 introduce lead-lag because the level-2 signature of
        the transformed path exposes the quadratic variation of the original
        series, which a plain signature cannot see:

        .. math::

           S^{(1,2)}(\varphi(x)) - S^{(2,1)}(\varphi(x))
             = \sum_k (x_{k+1} - x_k)^2.

        Every other assertion in this class is a *transcription* check — the
        explicit small examples and the block-ordering test pin our reading of
        the paper's column layout against itself. They cannot catch the failure
        mode that matters here: the literature carries several lead-lag variants
        (different lag depths, different orderings), and a self-consistent
        transcription of the *wrong* one would satisfy all of them. This
        identity is convention-free — it holds for the lead-lag transform and
        fails for a path that merely looks like one — which is the same reason
        ``CLAUDE.md`` prefers mathematical identities over cross-implementation
        agreement.

        **What it does not establish:** any mutation coverage beyond the layout
        tests, which already pin ``lead_lag`` exactly. Its value is that it
        checks the transform against the paper's *claim* rather than our reading
        of the paper's notation.
        """
        rng = np.random.default_rng(100 + n)
        x = rng.normal(size=n)
        sig = iisignature.sig(lead_lag(x), 2)
        # Level 1 occupies the first 2 entries; level 2 is (11, 12, 21, 22).
        _s11, s12, s21, _s22 = (float(v) for v in sig[2:6])
        quadratic_variation = float(np.sum(np.diff(x) ** 2))
        assert s12 - s21 == pytest.approx(quadratic_variation, rel=1e-10, abs=1e-12)

    @pytest.mark.parametrize("n", [2, 5, 9])
    def test_level_two_symmetry_is_the_squared_total_increment(self, n: int) -> None:
        """The shuffle-product companion — a control on the identity above.

        ``S^{(1,2)} + S^{(2,1)} = S^{(1)} · S^{(2)}`` is the shuffle identity, and
        for a lead-lag path both channels share their first and last values, so
        the product is ``(x_n - x_1)²``. This quantity is *symmetric* in the two
        channels, so unlike the antisymmetric part it is invariant under swapping
        leads with lags — measured, not assumed: under that swap all five
        antisymmetry cases fail and all three of these still pass.

        That invariance is what makes it useful as a control rather than a
        second orientation check. It says the two channels carry the right
        endpoints and the level-1 terms are right, which is the part of the
        construction the quadratic-variation identity is insensitive to; the
        orientation is pinned by the antisymmetric test on its own.
        """
        rng = np.random.default_rng(200 + n)
        x = rng.normal(size=n)
        sig = iisignature.sig(lead_lag(x), 2)
        _s11, s12, s21, _s22 = (float(v) for v in sig[2:6])
        assert s12 + s21 == pytest.approx(float((x[-1] - x[0]) ** 2), rel=1e-10, abs=1e-12)


# ---------------------------------------------------------------------------
# network_average
# ---------------------------------------------------------------------------


class TestNetworkAverage:
    def test_uniform_eggs_no_nulls(self) -> None:
        # All eggs valid, all eggs share the same z-score → Z_net = √N · z.
        z = np.full((4, 3), 2.0)
        mask = np.ones_like(z, dtype=bool)
        out = network_average(z, mask)
        assert out.shape == (4,)
        np.testing.assert_allclose(out, np.full(4, 2.0 * math.sqrt(3.0)))

    def test_uses_pre_imputation_count(self) -> None:
        # Egg 2 is null at every second → mask=False → contributions=0.
        # The remaining two eggs each carry z=1 → sum=2, count=2,
        # Z_net = 2/√2 = √2.
        z = np.array(
            [
                [1.0, 1.0, 0.0],  # egg 2 imputed (z=0)
                [1.0, 1.0, 0.0],
                [1.0, 1.0, 0.0],
            ]
        )
        mask = np.array(
            [
                [True, True, False],
                [True, True, False],
                [True, True, False],
            ]
        )
        out = network_average(z, mask)
        np.testing.assert_allclose(out, np.full(3, math.sqrt(2.0)))

    def test_per_second_normalisation_changes_when_mask_changes(self) -> None:
        # First half: 2 valid eggs (count=2). Second half: 1 valid egg (count=1).
        # All valid eggs share z=1 → Z_net first half = 2/√2 = √2,
        # second half = 1/√1 = 1.
        z = np.array(
            [
                [1.0, 1.0],
                [1.0, 1.0],
                [1.0, 0.0],  # egg 1 dropped out, imputed
                [1.0, 0.0],
            ]
        )
        mask = np.array(
            [
                [True, True],
                [True, True],
                [True, False],
                [True, False],
            ]
        )
        out = network_average(z, mask)
        np.testing.assert_allclose(out, np.array([math.sqrt(2.0), math.sqrt(2.0), 1.0, 1.0]))

    def test_all_null_second_emits_zero(self) -> None:
        z = np.zeros((3, 2))
        mask = np.array(
            [
                [True, True],
                [False, False],  # all-null second
                [True, True],
            ]
        )
        # Make sum of valid contributions zero deliberately.
        z[0, :] = 0.5
        z[2, :] = -0.5
        out = network_average(z, mask)
        assert out[1] == 0.0
        assert out[0] == pytest.approx(0.5 * 2.0 / math.sqrt(2.0))
        assert out[2] == pytest.approx(-0.5 * 2.0 / math.sqrt(2.0))

    def test_shape_mismatch_raises(self) -> None:
        with pytest.raises(ValueError, match="does not match"):
            network_average(np.zeros((4, 3)), np.ones((4, 2), dtype=bool))

    def test_1d_input_rejected(self) -> None:
        with pytest.raises(ValueError, match="2-D"):
            network_average(np.zeros(4), np.ones(4, dtype=bool))

    def test_dtype_is_float64(self) -> None:
        z = np.array([[1.0, 2.0]], dtype=np.float32)
        mask = np.array([[True, True]])
        assert network_average(z, mask).dtype == np.float64

    def test_reproducibility(self) -> None:
        rng = np.random.default_rng(7)
        z = rng.normal(size=(20, 5))
        mask = rng.random(size=(20, 5)) > 0.1
        np.testing.assert_array_equal(network_average(z, mask), network_average(z, mask))
