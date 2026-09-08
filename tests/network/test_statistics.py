"""Closed-form tests for ``gcpsig.network.statistics``.

The three §6.7 summaries and the §7.8 B1 localisation diagnostic are
validated against matrices with known spectra — identity,
equicorrelation, and a localised rank-1 block — whose off-diagonal
mean, spectral radius, spectral participation ratio and leading-
eigenvector participation are available in closed form. These same
closed forms are the oracle for Study 2's correlation-structure arm,
which imports the identical functions.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.network.statistics import (
    MatrixSummaryTriple,
    correlation_matrix,
    cosine_normalise,
    leading_eigenvector_participation,
    matrix_summary_triple,
    offdiagonal_mean,
    participation_ratio,
    spectral_radius,
)


def _equicorrelation(n: int, rho: float) -> np.ndarray:
    """``(1 − ρ)I + ρ·11ᵀ`` — eigenvalues 1+(n−1)ρ (once), 1−ρ (n−1 times)."""
    return (1.0 - rho) * np.eye(n) + rho * np.ones((n, n))


def _localised_block(n: int, k: int, gain: float) -> np.ndarray:
    """``I + gain·(e eᵀ)`` with unit ``e`` supported on the first ``k`` of ``n``."""
    e = np.zeros(n)
    e[:k] = 1.0 / np.sqrt(k)
    return np.eye(n) + gain * np.outer(e, e)


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------


class TestIdentity:
    @pytest.mark.parametrize("n", [2, 5, 10])
    def test_identity_summaries(self, n: int) -> None:
        identity = np.eye(n)
        assert offdiagonal_mean(identity) == pytest.approx(0.0)
        assert spectral_radius(identity) == pytest.approx(1.0)
        # All eigenvalues 1 → PR = (n·1)² / (n·1²) = n.
        assert participation_ratio(identity) == pytest.approx(float(n))

    def test_triple_matches_individual(self) -> None:
        identity = np.eye(6)
        triple = matrix_summary_triple(identity)
        assert isinstance(triple, MatrixSummaryTriple)
        assert triple.offdiagonal_mean == pytest.approx(offdiagonal_mean(identity))
        assert triple.spectral_radius == pytest.approx(spectral_radius(identity))
        assert triple.participation_ratio == pytest.approx(participation_ratio(identity))
        # Usable as a length-3 feature vector.
        assert np.asarray(triple, dtype=float).shape == (3,)


# ---------------------------------------------------------------------------
# Equicorrelation — one dominant mode as ρ → 1
# ---------------------------------------------------------------------------


class TestEquicorrelation:
    @pytest.mark.parametrize("rho", [0.0, 0.2, 0.8, 0.99])
    def test_closed_form_summaries(self, rho: float) -> None:
        n = 6
        k = _equicorrelation(n, rho)
        lam_max = 1.0 + (n - 1) * rho
        pr_cf = n**2 / ((1.0 + (n - 1) * rho) ** 2 + (n - 1) * (1.0 - rho) ** 2)
        assert offdiagonal_mean(k) == pytest.approx(rho)
        assert spectral_radius(k) == pytest.approx(lam_max)
        assert participation_ratio(k) == pytest.approx(pr_cf)

    def test_participation_ratio_collapses_to_one_dominant_mode(self) -> None:
        # ρ → 1: λ_max → n, the rest → 0, so PR → 1 (one dominant mode).
        pr_high = participation_ratio(_equicorrelation(6, 0.999))
        assert pr_high == pytest.approx(1.0, abs=1e-2)

    def test_leading_eigenvector_is_global(self) -> None:
        # Top eigenvector is ones/√n (non-degenerate for ρ>0): 1/IPR = n.
        assert leading_eigenvector_participation(_equicorrelation(6, 0.5)) == pytest.approx(6.0)


# ---------------------------------------------------------------------------
# Localised block — high spectral radius, low PR, few eggs on the mode
# ---------------------------------------------------------------------------


class TestLocalisedBlock:
    def test_high_spectral_radius_low_participation(self) -> None:
        n, k, gain = 6, 2, 20.0
        matrix = _localised_block(n, k, gain)
        # Eigenvalues: 1 + gain (once), 1 (n−1 times).
        assert spectral_radius(matrix) == pytest.approx(1.0 + gain)
        pr_cf = (n + gain) ** 2 / ((1.0 + gain) ** 2 + (n - 1))
        assert participation_ratio(matrix) == pytest.approx(pr_cf)
        assert participation_ratio(matrix) < 2.0  # one dominant mode

    def test_leading_eigenvector_counts_eggs_on_the_mode(self) -> None:
        # Dominant eigenvector is e (mass on k eggs): 1/IPR = k.
        for k in (2, 3):
            matrix = _localised_block(6, k, 20.0)
            assert leading_eigenvector_participation(matrix) == pytest.approx(float(k))


# ---------------------------------------------------------------------------
# Cross-checks against an explicit eigendecomposition
# ---------------------------------------------------------------------------


class TestAgainstEigendecomposition:
    def test_participation_ratio_matches_eigenvalue_form(self) -> None:
        rng = np.random.default_rng(20260614)
        b = rng.standard_normal((8, 5))
        gram = b @ b.T  # symmetric PSD, rank 5
        w = np.linalg.eigvalsh(gram)
        pr_eig = (w.sum() ** 2) / (w**2).sum()
        assert participation_ratio(gram) == pytest.approx(pr_eig)

    def test_spectral_radius_matches_lambda_max_for_gram(self) -> None:
        rng = np.random.default_rng(7)
        b = rng.standard_normal((6, 6))
        gram = b @ b.T
        assert spectral_radius(gram) == pytest.approx(float(np.linalg.eigvalsh(gram)[-1]))

    def test_spectral_radius_general_real_eigenvalues(self) -> None:
        # Upper-triangular: eigenvalues are the diagonal {1, 2} → radius 2.
        assert spectral_radius(np.array([[1.0, 4.0], [0.0, 2.0]])) == pytest.approx(2.0)

    def test_spectral_radius_general_complex_eigenvalues(self) -> None:
        # 90° rotation: eigenvalues ±i → modulus 1.
        assert spectral_radius(np.array([[0.0, -1.0], [1.0, 0.0]])) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestValidation:
    def test_non_square_rejected(self) -> None:
        with pytest.raises(ValueError, match="square"):
            spectral_radius(np.ones((2, 3)))

    def test_offdiagonal_requires_two(self) -> None:
        with pytest.raises(ValueError, match="side"):
            offdiagonal_mean(np.array([[1.0]]))
        with pytest.raises(ValueError, match="side"):
            matrix_summary_triple(np.array([[1.0]]))

    def test_participation_ratio_rejects_zero_matrix(self) -> None:
        with pytest.raises(ValueError, match="zero matrix"):
            participation_ratio(np.zeros((4, 4)))

    def test_non_finite_rejected(self) -> None:
        bad = np.eye(3)
        bad[0, 0] = np.nan
        with pytest.raises(ValueError, match="finite"):
            spectral_radius(bad)

    def test_single_element_participation_ratio_is_one(self) -> None:
        # N=1 is allowed for PR / spectral radius (just not for off-diagonal).
        assert participation_ratio(np.array([[3.0]])) == pytest.approx(1.0)
        assert spectral_radius(np.array([[3.0]])) == pytest.approx(3.0)


# ---------------------------------------------------------------------------
# cosine_normalise
# ---------------------------------------------------------------------------


class TestCosineNormalise:
    def test_unit_diagonal_and_bounded(self) -> None:
        rng = np.random.default_rng(3)
        b = rng.standard_normal((6, 4))
        b[0] *= 10.0  # one high-magnitude row
        c = cosine_normalise(b @ b.T)
        np.testing.assert_allclose(np.diag(c), 1.0, atol=1e-12)
        np.testing.assert_allclose(c, c.T, atol=1e-12)
        assert float(np.abs(c).max()) <= 1.0 + 1e-9  # correlations in [-1, 1]

    def test_identity_is_fixed_point(self) -> None:
        np.testing.assert_allclose(cosine_normalise(np.eye(5)), np.eye(5), atol=1e-12)

    def test_equicorrelation_recovered_under_diagonal_rescaling(self) -> None:
        # m = D C D (a covariance with correlation C) cosine-normalises back to C.
        n, rho = 5, 0.4
        corr = (1.0 - rho) * np.eye(n) + rho * np.ones((n, n))
        scale = np.diag([1.0, 2.0, 3.0, 4.0, 5.0])
        m = scale @ corr @ scale
        np.testing.assert_allclose(cosine_normalise(m), corr, atol=1e-10)

    def test_preserves_psd(self) -> None:
        rng = np.random.default_rng(5)
        b = rng.standard_normal((5, 7))
        assert float(np.linalg.eigvalsh(cosine_normalise(b @ b.T)).min()) >= -1e-9

    def test_non_positive_diagonal_rejected(self) -> None:
        with pytest.raises(ValueError, match="positive diagonal"):
            cosine_normalise(np.array([[0.0, 0.1], [0.1, 1.0]]))


class TestConstructorDegeneracy:
    """The module's own constructor manufactured the NaN every consumer in it refuses.

    ``_as_square_matrix`` rejects non-finite input for all six summaries, while
    ``correlation_matrix`` returned an all-NaN matrix with only a NumPy
    ``RuntimeWarning``. The reachable case is an egg with no valid trial in the
    window: ``z_score`` imputes nulls to ``0``, so the column is constant.
    """

    def test_a_zero_variance_series_is_refused_and_named(self) -> None:
        increments = np.vstack([np.zeros(10), np.arange(10.0), np.arange(10.0) ** 2])
        with pytest.raises(ValueError) as excinfo:
            correlation_matrix(increments)
        # The row index is the point: the failure is an egg, not a matrix.
        assert "[0]" in str(excinfo.value)

    def test_fewer_than_two_samples_is_refused(self) -> None:
        with pytest.raises(ValueError):
            correlation_matrix(np.zeros((2, 1)))

    def test_zero_columns_is_refused(self) -> None:
        """The only input the ``n_samples < 2`` guard alone can catch.

        ``np.zeros((2, 1))`` above has variance exactly 0.0, so it trips the
        zero-variance guard as well — deleting the sample-count guard left the whole
        surface green. At zero columns ``var`` is ``NaN``, and ``NaN == 0.0`` is False,
        so the zero-variance guard is blind and ``np.corrcoef`` would return an all-NaN
        matrix that only fails hundreds of lines later.
        """
        with pytest.raises(ValueError):
            correlation_matrix(np.zeros((3, 0)))

    def test_non_finite_input_is_refused(self) -> None:
        increments = np.vstack([np.arange(10.0), np.arange(10.0) ** 2])
        increments[0, 3] = np.nan
        with pytest.raises(ValueError):
            correlation_matrix(increments)

    def test_a_well_formed_input_is_unchanged(self) -> None:
        """Byte-identity with ``np.corrcoef`` — which is what "unchanged" means.

        Shape, finiteness and a unit diagonal are all delivered unconditionally by
        ``np.corrcoef`` on non-degenerate input, so the old assertions were satisfied by
        ``np.eye(4)`` — every off-diagonal wrong. The guards added 2026-09-08 are the only
        new code, and the claim is that they change nothing else.
        """
        rng = np.random.default_rng(0)
        increments = rng.normal(size=(4, 200))
        np.testing.assert_array_equal(correlation_matrix(increments), np.corrcoef(increments))


class TestParticipationRatioNumericBoundaries:
    """``tr(M²) == 0.0`` was an exact test on a quantity that overflows and underflows."""

    def test_overflow_raises_instead_of_returning_nan(self) -> None:
        with pytest.raises(ValueError):
            participation_ratio(np.diag([1e200, 1e200]))

    def test_underflow_does_not_claim_the_input_is_the_zero_matrix(self) -> None:
        with pytest.raises(ValueError) as excinfo:
            participation_ratio(np.array([[1e-200, 0.0], [0.0, -1e-200]]))
        assert "zero matrix" not in str(excinfo.value)

    def test_the_genuine_zero_matrix_still_says_so(self) -> None:
        with pytest.raises(ValueError) as excinfo:
            participation_ratio(np.zeros((2, 2)))
        assert "zero matrix" in str(excinfo.value)

    def test_ordinary_matrices_are_unaffected(self) -> None:
        assert participation_ratio(np.eye(2)) == pytest.approx(2.0)
        assert participation_ratio(np.eye(7)) == pytest.approx(7.0)


class TestLeadingEigenvectorNonSymmetricBranch:
    """The ``np.linalg.eig`` branch, which was written deliberately and never tested.

    Until 2026-09-08 it took ``np.real`` of a complex eigenvector where the Anderson IPR
    is defined on the modulus (Bell & Dean 1970; Edwards & Thouless 1972). On a rotation
    that returns ``1.0`` — total localisation — where the truth is ``2.0``, full
    delocalisation across the rotating pair: the maximally misleading answer for a §7.8 B1
    global-vs-clustered discriminant.

    The fix was made without this test, and the mutation campaign caught the omission —
    reverting ``np.abs`` to ``np.real`` left all 81 tests green. `spectral_radius` already
    had its complex-eigenvalue case; this is the sibling's.
    """

    def test_a_rotation_reads_as_delocalised_not_localised(self) -> None:
        rotation = np.array([[0.0, -1.0], [1.0, 0.0]])
        assert leading_eigenvector_participation(rotation) == pytest.approx(2.0)

    def test_a_block_rotation_reads_the_dominant_pair(self) -> None:
        r = np.array([[0.0, -1.0], [1.0, 0.0]])
        block = np.zeros((4, 4))
        block[:2, :2] = 2.0 * r
        block[2:, 2:] = 0.5 * r
        assert leading_eigenvector_participation(block) == pytest.approx(2.0)

    def test_the_symmetric_branch_is_unchanged(self) -> None:
        """Against an oracle, not against its own codomain.

        ``1/IPR = (Σvᵢ²)²/Σvᵢ⁴`` lies in ``[1, N]`` for *every* real vector — power-mean
        below, Cauchy-Schwarz above — so ``1.0 <= value <= 6.0`` was satisfied by any
        eigenvector at all. Selecting the SMALLEST eigenvalue instead of the largest gives
        3.0059 against the correct 3.6660, and both are inside the band; so is the ``1.0``
        that the sibling defect this class exists to punish returned.
        """
        rng = np.random.default_rng(0)
        m = np.corrcoef(rng.normal(size=(6, 400)))
        eigenvalues, eigenvectors = np.linalg.eigh(m)
        leading = eigenvectors[:, int(np.argmax(np.abs(eigenvalues)))]
        expected = float((leading @ leading) ** 2 / np.sum(leading**4))
        assert leading_eigenvector_participation(m) == pytest.approx(expected, rel=1e-12)
