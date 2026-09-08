"""Tests for ``gcpsig.network.matrix``.

Properties checked on hand-built per-egg paths (random but seeded — any
valid paths exercise the algebra): the additive level decomposition
``Σ_n K^(n) = K`` (which pins the ``_level_offsets`` block partition — **not**
``truncated_signature`` against ``signature_levels``, since the second calls the
first), per-level and full positive-semidefiniteness,
deterministic egg ordering, varying-N handling, and validation.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.network.matrix import PHASE5_DEPTH, build_kernel_matrices
from gcpsig.paths.signature import truncated_signature


def _random_paths(
    egg_ids: list[int],
    *,
    n_samples: int = 12,
    n_channels: int = 4,
    seed: int = 0,
) -> dict[int, np.ndarray]:
    """Build a deterministic dict ``egg_id -> (n_samples, n_channels)`` path."""
    rng = np.random.default_rng(seed)
    return {egg: rng.standard_normal((n_samples, n_channels)) for egg in egg_ids}


def _min_eigenvalue(matrix: np.ndarray) -> float:
    return float(np.linalg.eigvalsh(matrix).min())


def _is_psd(matrix: np.ndarray) -> bool:
    scale = max(1.0, float(np.abs(matrix).max()))
    return _min_eigenvalue(matrix) >= -1e-9 * scale


class TestStructure:
    def test_shapes_and_depth(self) -> None:
        paths = _random_paths([1, 2, 3, 4], seed=1)
        km = build_kernel_matrices(paths)
        assert km.depth == PHASE5_DEPTH
        assert km.full.shape == (4, 4)
        assert len(km.per_level) == PHASE5_DEPTH
        assert all(level.shape == (4, 4) for level in km.per_level)

    def test_egg_ids_sorted_and_diagonal_maps_to_eggs(self) -> None:
        # Unsorted input; rows/cols must follow ascending egg id.
        paths = _random_paths([9, 2, 5], seed=2)
        km = build_kernel_matrices(paths)
        assert km.egg_ids == (2, 5, 9)
        # K[k, k] = ||S(egg_ids[k])||^2.
        for k, egg in enumerate(km.egg_ids):
            sig = truncated_signature(paths[egg], PHASE5_DEPTH)
            assert km.full[k, k] == pytest.approx(float(sig @ sig), rel=1e-9)

    def test_symmetry(self) -> None:
        km = build_kernel_matrices(_random_paths([1, 2, 3], seed=3))
        np.testing.assert_allclose(km.full, km.full.T, rtol=1e-10, atol=1e-8)
        for level in km.per_level:
            np.testing.assert_allclose(level, level.T, rtol=1e-10, atol=1e-8)


class TestAdditivity:
    def test_levels_sum_to_full(self) -> None:
        km = build_kernel_matrices(_random_paths([1, 2, 3, 4, 5], seed=4))
        summed = np.sum(km.per_level, axis=0)
        # truncated_signature and signature_levels share one iisignature
        # call, so agreement is near machine precision (scale-relative).
        max_abs_err = float(np.abs(summed - km.full).max())
        assert max_abs_err <= 1e-9 * float(np.abs(km.full).max())

    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_additivity_holds_at_each_locked_depth(self, depth: int) -> None:
        km = build_kernel_matrices(_random_paths([1, 2, 3], seed=5), depth=depth)
        assert len(km.per_level) == depth
        summed = np.sum(km.per_level, axis=0)
        assert np.allclose(summed, km.full, rtol=1e-8, atol=1e-6)


class TestPositiveSemidefinite:
    def test_full_and_per_level_psd(self) -> None:
        km = build_kernel_matrices(_random_paths([1, 2, 3, 4], seed=6))
        assert _is_psd(km.full)
        for n, level in enumerate(km.per_level, start=1):
            assert _is_psd(level), f"level {n} not PSD"


class TestVaryingN:
    @pytest.mark.parametrize("n_eggs", [2, 3, 7])
    def test_varying_active_egg_count(self, n_eggs: int) -> None:
        km = build_kernel_matrices(_random_paths(list(range(1, n_eggs + 1)), seed=7))
        assert km.full.shape == (n_eggs, n_eggs)
        assert all(level.shape == (n_eggs, n_eggs) for level in km.per_level)

    def test_different_path_lengths_same_signature_length(self) -> None:
        """Signature length is a function of ``(d, depth)``, not of ``n_samples``.

        The fixture used a SINGLE length and asserted ``km.full.shape == (2, 2)`` — true of
        every input ``build_kernel_matrices`` accepts, so it held even when the result was
        replaced by an all-NaN Gram with the wrong ``egg_ids`` and ``depth``. The property
        the name states is what makes eggs with unequal sample counts stackable at all.
        """
        short = _random_paths([1], n_samples=7, seed=8)[1]
        long = _random_paths([2], n_samples=40, seed=9)[2]
        assert short.shape[0] != long.shape[0]
        assert (
            truncated_signature(short, PHASE5_DEPTH).shape
            == truncated_signature(long, PHASE5_DEPTH).shape
        )
        km = build_kernel_matrices({1: short, 2: long})
        assert km.egg_ids == (1, 2)
        assert km.depth == PHASE5_DEPTH
        assert np.all(np.isfinite(km.full))


class TestDeterminism:
    def test_same_paths_same_matrices(self) -> None:
        paths = _random_paths([1, 2, 3], seed=9)
        a = build_kernel_matrices(paths)
        b = build_kernel_matrices(paths)
        np.testing.assert_array_equal(a.full, b.full)
        for la, lb in zip(a.per_level, b.per_level, strict=True):
            np.testing.assert_array_equal(la, lb)


class TestValidation:
    def test_fewer_than_two_eggs_rejected(self) -> None:
        with pytest.raises(ValueError, match="2 active eggs"):
            build_kernel_matrices(_random_paths([1], seed=10))

    def test_invalid_depth_rejected_by_signature_layer(self) -> None:
        with pytest.raises(ValueError, match="depth"):
            build_kernel_matrices(_random_paths([1, 2], seed=11), depth=3)


class TestKeyCollapse:
    """``int()`` coerced the keys before the ``>= 2`` guard counted them."""

    def test_keys_that_collapse_under_int_are_refused(self) -> None:
        """``{1, 1.5}`` became ``(1, 1)``, and one path was silently stacked twice.

        The lookup on the line below the guard reads the *pre-collapse* keys, so the
        Gram came back rank-1 — ``PR = 1.0``, "one dominant mode" — from a key error.
        """
        paths = _random_paths([1, 2], seed=42)
        collapsing = {1: paths[1], 1.5: paths[2]}
        with pytest.raises(ValueError):
            build_kernel_matrices(collapsing)  # type: ignore[arg-type]

    def test_distinct_integer_keys_are_unaffected(self) -> None:
        km = build_kernel_matrices(_random_paths([1, 2], seed=42))
        assert km.egg_ids == (1, 2)
