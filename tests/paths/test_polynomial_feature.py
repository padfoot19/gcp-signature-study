"""Tests for :mod:`gcpsig.paths.polynomial_feature`: the §5.1 feature at τ_s* = 3 as a polynomial.

Oracles, named before the assertions (``docs/testing_instructions.md`` §1):

- **Identities of the lift**, which read neither iisignature nor the derivation's code: level 1
  (``S^{τ} = 1``, ``S^{S} = Σx``), the lead-lag area identity ``S^{13} − S^{31} = Σx²`` with
  ``S^{31} = Σ_{i<j} x_i x_j`` (``gcpsig.paths.features.level2_persistence_words``), a time-only
  word's ``1/n!``, homogeneity (a word is homogeneous of degree its path letters,
  ``gcpsig.paths.features.quadratic_word_mask``), the shuffle product on the exact rational
  coefficients, and that dropping a sub-path is concatenating the others.
- **iisignature**, through :func:`gcpsig.paths.features.subpath_expected_signature`: the
  production path and the reference where the two disagree (``CLAUDE.md``, Library hierarchy).
  It is the agreement tests' reference, their scale, and the exception types' oracle. The fitted
  Phase-4 coefficients are a second iisignature route to the coefficients themselves.
- **The pinned digests** are change-detectors (§5): they say the map is the one fixed, not that
  it is right. The two oracles above say that.

The agreement statistic is per coordinate, against the coordinate's **term scale**
``Σ_k c_k |m_k(x)|``, the sum of the magnitudes of the terms it is a sum of. Every coefficient of
the lift is non-negative (each piece's increments are ``1/3`` and ``+x_i``), so that scale is the
§5.1 feature of the steps' absolute values, which iisignature computes too: the scale, like the
reference, comes from the oracle and not from the code under test. Rounding is relative to it
however much a coordinate's terms cancel, so near-zero coordinates are held to the same standard
as the rest, where an elementwise relative difference would be meaningless and a level-scale one
would let a small coordinate be wrong.

Tolerance
---------
``_TOL = 1e-11``. The largest term-scale difference measured over 900 windows a depth (five laws,
three missing-data patterns, T ∈ {60, 300, 900, 901, 3600}) and 20,000 single sub-paths, at
L = 4, 5, 6, is recorded in ``docs/phase2_diagnostics.md`` 2026-12-10; the headroom is stated
there. :class:`TestCheckHasPower` asserts that the tolerance still catches a transposed word, a
reversed word order, lead and lag swapped, and one coefficient 1e-9 off.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Iterator
from dataclasses import replace
from fractions import Fraction
from typing import Final

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.anomaly.scan import _SCAN_SIGNATURE_DEPTH
from gcpsig.paths import polynomial_feature as pfm
from gcpsig.paths.features import (
    NoCompleteSubpathError,
    level2_persistence_words,
    subpath_expected_signature,
)
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    MAP_RANKS,
    POLYNOMIAL_FEATURE_DIGEST,
    POLYNOMIAL_MAP_DIGESTS,
    SPAN_DEPTH,
    SPAN_RANK,
    PolynomialMap,
    combined_digest,
    feature_span,
    map_digest,
    map_rank,
    monomial_exponents,
    polynomial_feature,
    polynomial_features,
    polynomial_map,
)
from gcpsig.paths.signature import _level_offsets
from gcpsig.paths.transforms import network_average, z_score

F64 = npt.NDArray[np.float64]
B = npt.NDArray[np.bool_]

_TOL: Final[float] = 1e-11
_DEPTHS: Final[tuple[int, ...]] = (4, 5, 6)
_SEED: Final[int] = 20261210


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _draw(law: str, missing: str, n_seconds: int, rng: np.random.Generator) -> tuple[F64, B]:
    """One network series and its reported flags.

    A binomial network of N eggs goes through production's z-score and network average, so a
    second with every egg null carries ``0.0`` and is unreported. A Gaussian outage's seconds
    carry ``NaN``, which the mask must keep out of both forms.
    """
    outage = np.zeros(n_seconds, dtype=bool)
    if missing == "outage":
        for start in rng.integers(0, n_seconds, size=3):
            outage[int(start) : int(start) + int(rng.integers(1, 20))] = True
    if law.startswith("binomial-"):
        trials = rng.binomial(200, 0.5, size=(n_seconds, int(law.split("-")[1]))).astype(float)
        if missing == "cells":
            trials[rng.random(trials.shape) < 0.1] = np.nan
        trials[outage] = np.nan
        valid = ~np.isnan(trials)
        return network_average(z_score(trials), valid), valid.any(axis=1)
    net = rng.standard_normal(n_seconds)
    if missing == "cells":
        outage |= rng.random(n_seconds) < 0.02
    net[outage] = np.nan
    return net, ~outage


def _deviation(reference: F64, candidate: F64, scale: F64) -> float:
    """Return ``max |reference − candidate| / scale`` over the coordinates with a positive scale.

    ``reference`` and ``scale`` are iisignature's: the feature, and the feature of the steps'
    absolute values. Where the scale is zero (a word no lift reaches) the two must be equal
    exactly, and an inequality there returns ``inf``.
    """
    if reference.shape != candidate.shape:
        raise AssertionError(f"shape {candidate.shape} against iisignature's {reference.shape}")
    diff = np.abs(candidate - reference)
    positive = scale > 0
    if np.any(diff[~positive] > 0):
        return math.inf
    if not positive.any():
        return 0.0
    return float((diff[positive] / scale[positive]).max())


def _iisignature(net: F64, reported: B | None, depth: int) -> tuple[F64, F64]:
    """iisignature's feature of ``net`` and its term scale, the feature of ``|net|``."""
    reference = subpath_expected_signature(net, tau=3, depth=depth, reported=reported)
    scale = subpath_expected_signature(np.abs(net), tau=3, depth=depth, reported=reported)
    return reference, scale


def _words(depth: int) -> Iterator[tuple[int, ...]]:
    """Every word of levels 1…depth in signature order (first letter most significant)."""
    for n in range(1, depth + 1):
        yield from itertools.product(range(4), repeat=n)


@pytest.fixture
def fresh_cache() -> Iterator[None]:
    """Clear the map caches before and after, so a test's patched derivation does not leak."""
    pfm.polynomial_map.cache_clear()
    pfm._exact_rational_map.cache_clear()
    yield
    pfm.polynomial_map.cache_clear()
    pfm._exact_rational_map.cache_clear()


# ---------------------------------------------------------------------------
# The map: identities of the lift
# ---------------------------------------------------------------------------


class TestTheMapIsTheLiftsSignature:
    """Oracle: identities every §5.1 sub-path satisfies, computed here without iisignature."""

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_level_one(self, depth: int) -> None:
        """``S^{τ_lead} = S^{τ_lag} = 1`` and ``S^{S_lead} = S^{S_lag} = x₁ + x₂ + x₃``."""
        coef = polynomial_map(depth).coef
        exps = monomial_exponents(depth)
        constant = np.zeros(len(exps))
        constant[exps.index((0, 0, 0))] = 1.0
        linear = np.zeros(len(exps))
        for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            linear[exps.index(e)] = 1.0
        for word, expected in ((0, constant), (1, linear), (2, constant), (3, linear)):
            np.testing.assert_array_equal(coef[:, word], expected)

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_the_lead_lag_area_identity(self, depth: int) -> None:
        """``S^{lead,lag} − S^{lag,lead} = Σ x_i²`` and ``S^{lag,lead} = Σ_{i<j} x_i x_j``, exactly."""
        coef = polynomial_map(depth).coef
        exps = monomial_exponents(depth)
        lead_lag, lag_lead = (4 + w for w in level2_persistence_words())
        squares = np.zeros(len(exps))
        crosses = np.zeros(len(exps))
        for e in ((2, 0, 0), (0, 2, 0), (0, 0, 2)):
            squares[exps.index(e)] = 1.0
        for e in ((1, 1, 0), (1, 0, 1), (0, 1, 1)):
            crosses[exps.index(e)] = 1.0
        np.testing.assert_array_equal(coef[:, lead_lag] - coef[:, lag_lead], squares)
        np.testing.assert_array_equal(coef[:, lag_lead], crosses)

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_a_time_only_word_is_one_over_n_factorial(self, depth: int) -> None:
        """Either time channel rises by 1 over the sub-path, so ``S^{0…0} = S^{2…2} = 1/n!``."""
        coef = polynomial_map(depth).coef
        constant = monomial_exponents(depth).index((0, 0, 0))
        for n, (start, _) in enumerate(_level_offsets(4, depth), start=1):
            for letter in (0, 2):
                word = start + sum(letter * 4**k for k in range(n))
                assert coef[constant, word] == float(Fraction(1, math.factorial(n)))
                assert np.count_nonzero(coef[:, word]) == 1

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_each_word_is_homogeneous_of_its_path_letters(self, depth: int) -> None:
        """A word with k path letters (S_lead, S_lag) is a polynomial of degree exactly k."""
        coef = polynomial_map(depth).coef
        degree = np.array([sum(e) for e in monomial_exponents(depth)])
        for column, word in enumerate(_words(depth)):
            k = sum(letter in (1, 3) for letter in word)
            assert set(degree[coef[:, column] != 0]) <= {k}

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_every_coefficient_is_non_negative(self, depth: int) -> None:
        """Each piece's increments are ``1/3`` and ``+x_i``, so no term carries a sign.

        What makes the agreement tests' scale iisignature's feature of ``|x|``.
        """
        assert (polynomial_map(depth).coef >= 0).all()

    def test_the_shuffle_product(self) -> None:
        """``S^u · S^v = Σ_{w ∈ u ⧢ v} S^w`` as polynomials, on the exact rational coefficients.

        Oracle: the shuffle identity, which holds for the signature of every path. Checked on every
        pair of words of total length ≤ 4 from a fixed sample, at L = 5.
        """
        depth = 5
        exps = monomial_exponents(depth)
        index = {e: i for i, e in enumerate(exps)}
        words = list(_words(depth))
        position = {w: i for i, w in enumerate(words)}
        exact = pfm._exact_rational_map(depth)

        def poly(word: tuple[int, ...]) -> dict[tuple[int, ...], Fraction]:
            return {exps[mono]: value for mono, value in exact[position[word]]}

        def shuffles(u: tuple[int, ...], v: tuple[int, ...]) -> Iterator[tuple[int, ...]]:
            n = len(u) + len(v)
            for slots in itertools.combinations(range(n), len(u)):
                out, iu, iv = [], iter(u), iter(v)
                for k in range(n):
                    out.append(next(iu) if k in slots else next(iv))
                yield tuple(out)

        rng = np.random.default_rng(_SEED)
        pairs = []
        for _ in range(60):
            lu = int(rng.integers(1, 4))
            lv = int(rng.integers(1, 5 - lu))
            u = tuple(int(c) for c in rng.integers(0, 4, size=lu))
            v = tuple(int(c) for c in rng.integers(0, 4, size=lv))
            pairs.append((u, v))
        for u, v in pairs:
            product: dict[tuple[int, ...], Fraction] = {}
            for eu, cu in poly(u).items():
                for ev, cv in poly(v).items():
                    e = tuple(a + b for a, b in zip(eu, ev, strict=True))
                    product[e] = product.get(e, Fraction(0)) + cu * cv
            total: dict[tuple[int, ...], Fraction] = {}
            for w in shuffles(u, v):
                for e, c in poly(w).items():
                    total[e] = total.get(e, Fraction(0)) + c
            assert {e: c for e, c in product.items() if c} == {
                e: c for e, c in total.items() if c
            }, (u, v)
            assert all(e in index for e in product)

    def test_the_exact_coefficients_are_what_a_fit_to_iisignature_finds(self) -> None:
        """Oracle: Phase 4's least-squares fit of the L = 5 map to iisignature on 500 sub-paths.

        Measured agreement 4.9e-15 (``docs/phase2_diagnostics.md`` 2026-12-10).
        """
        assert np.abs(polynomial_map(5).coef - feature_span().coef).max() < 1e-12


class TestRank:
    """The span's dimension: Phase 4's 44 at L = 5 (``docs/phase4_diagnostics.md`` 2026-09-18)."""

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_each_depth_has_its_pinned_rank(self, depth: int) -> None:
        assert map_rank(polynomial_map(depth).coef) == MAP_RANKS[depth]

    def test_the_rank_at_five_is_phase_fours(self) -> None:
        """Oracle: the 44 the scan's variance norm keeps (``tests/anomaly/test_scan.py``)."""
        assert MAP_RANKS[5] == SPAN_RANK == 3 + 6 + 10 + 14 + 11

    def test_the_span_is_fitted_at_the_scans_depth(self) -> None:
        """``paths`` does not import ``anomaly``, so the two depths are pinned equal here."""
        assert SPAN_DEPTH == _SCAN_SIGNATURE_DEPTH


# ---------------------------------------------------------------------------
# Digest
# ---------------------------------------------------------------------------


class TestDigest:
    """Change-detectors on the map's bytes (§5): the identities above are what make it right."""

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_the_pinned_digest_is_what_the_map_computes(self, depth: int) -> None:
        derived = pfm._derive_map(depth)
        assert map_digest(depth, derived.exponents, derived.coef) == POLYNOMIAL_MAP_DIGESTS[depth]
        assert polynomial_map(depth).digest == POLYNOMIAL_MAP_DIGESTS[depth]

    def test_the_feature_digest_covers_every_depth(self) -> None:
        computed = {d: pfm._derive_map(d).digest for d in _DEPTHS}
        assert combined_digest(computed) == POLYNOMIAL_FEATURE_DIGEST
        assert combined_digest(dict(POLYNOMIAL_MAP_DIGESTS)) == POLYNOMIAL_FEATURE_DIGEST

    def test_the_forms_are_named(self) -> None:
        assert (FEATURE_FORM_POLYNOMIAL, FEATURE_FORM_IISIGNATURE) == ("polynomial", "iisignature")

    def test_the_digest_sees_one_ulp_a_reordering_and_the_depth(self) -> None:
        derived = pfm._derive_map(5)
        base = map_digest(5, derived.exponents, derived.coef)
        coef = derived.coef.copy()
        coef[1, 1] = np.nextafter(coef[1, 1], 2.0)
        assert map_digest(5, derived.exponents, coef) != base
        exps = derived.exponents[[0, 2, 1, *range(3, derived.exponents.shape[0])]]
        assert map_digest(5, exps, derived.coef) != base
        assert map_digest(6, derived.exponents, derived.coef) != base

    def test_a_changed_derivation_is_refused_by_the_feature(
        self, fresh_cache: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through the real entry point: one coefficient off by 1/10⁹ of itself, rank unchanged.

        The rank guard cannot see this change, so only the digest guard can raise; the mirror
        case below drives the rank guard alone.
        """
        real = pfm._exact_rational_map.__wrapped__

        def perturbed(depth: int) -> tuple[tuple[tuple[int, Fraction], ...], ...]:
            words = list(real(depth))
            mono, value = words[5][0]
            words[5] = ((mono, value * (1 + Fraction(1, 10**9))), *words[5][1:])
            return tuple(words)

        monkeypatch.setattr(pfm, "_exact_rational_map", perturbed)
        assert map_rank(pfm._derive_map(5).coef) == MAP_RANKS[5]
        with pytest.raises(RuntimeError):
            polynomial_features(np.zeros((1, 9)), tau=3, depth=5)

    def test_a_changed_rank_is_refused_by_the_feature(
        self, fresh_cache: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(pfm.MAP_RANKS, 5, 43)
        with pytest.raises(RuntimeError):
            polynomial_features(np.zeros((1, 9)), tau=3, depth=5)

    def test_the_unchanged_map_is_accepted(self, fresh_cache: None) -> None:
        """The mirror case: a guard that refused every map would fail here."""
        assert polynomial_features(np.zeros((1, 9)), tau=3, depth=5).shape == (1, 1364)


# ---------------------------------------------------------------------------
# Agreement with iisignature
# ---------------------------------------------------------------------------


_LAWS: Final[tuple[str, ...]] = ("binomial-10", "binomial-30", "binomial-65", "gaussian")
_MISSING: Final[tuple[str, ...]] = ("none", "cells", "outage")


class TestAgreesWithIisignature:
    """Oracle: :func:`subpath_expected_signature`, per coordinate against its term scale."""

    @pytest.mark.parametrize("depth", _DEPTHS)
    @pytest.mark.parametrize("n_seconds", [60, 300, 900, 3600])
    @pytest.mark.parametrize("missing", _MISSING)
    @pytest.mark.parametrize("law", _LAWS)
    def test_a_batch_of_windows(self, law: str, missing: str, n_seconds: int, depth: int) -> None:
        rng = np.random.default_rng(
            [_SEED, _LAWS.index(law), _MISSING.index(missing), n_seconds, depth]
        )
        draws = [_draw(law, missing, n_seconds, rng) for _ in range(3)]
        nets = np.stack([d[0] for d in draws])
        reported = np.stack([d[1] for d in draws])
        got = polynomial_features(nets, tau=3, depth=depth, reported=reported)
        for row, (net, flags) in enumerate(draws):
            reference, scale = _iisignature(net, flags, depth)
            assert _deviation(reference, got[row], scale) < _TOL

    @pytest.mark.parametrize("depth", _DEPTHS)
    def test_one_series_through_the_drop_in(self, depth: int) -> None:
        rng = np.random.default_rng([_SEED, 1, depth])
        net, flags = _draw("binomial-30", "outage", 900, rng)
        reference, scale = _iisignature(net, flags, depth)
        got = polynomial_feature(net, tau=3, depth=depth, reported=flags)
        assert _deviation(reference, got, scale) < _TOL
        reference, scale = _iisignature(net, None, depth)
        assert _deviation(reference, polynomial_feature(net, tau=3, depth=depth), scale) < _TOL

    @pytest.mark.parametrize("n_seconds", [61, 302, 901])
    def test_the_trailing_seconds_are_dropped(self, n_seconds: int) -> None:
        """``T mod 3`` trailing seconds belong to no sub-path, as in iisignature's path."""
        net = np.random.default_rng([_SEED, 2, n_seconds]).standard_normal(n_seconds)
        reference, scale = _iisignature(net, None, 5)
        assert _deviation(reference, polynomial_feature(net, tau=3, depth=5), scale) < _TOL
        whole = polynomial_feature(net[: n_seconds - n_seconds % 3], tau=3, depth=5)
        np.testing.assert_array_equal(polynomial_feature(net, tau=3, depth=5), whole)


class TestMask:
    """Oracle: the mask's definition — an incomplete sub-path contributes nothing (§5.1)."""

    def test_an_unreported_seconds_value_never_reaches_the_feature(self) -> None:
        rng = np.random.default_rng([_SEED, 3])
        net, flags = _draw("gaussian", "outage", 900, rng)
        assert not flags.all()
        other = net.copy()
        other[~flags] = 1e300
        np.testing.assert_array_equal(
            polynomial_feature(net, tau=3, depth=5, reported=flags),
            polynomial_feature(other, tau=3, depth=5, reported=flags),
        )
        assert np.isfinite(polynomial_feature(net, tau=3, depth=5, reported=flags)).all()

    def test_dropping_a_sub_path_is_concatenating_the_others(self) -> None:
        """The mean over the complete sub-paths divides by the count kept, not by ``m``."""
        rng = np.random.default_rng([_SEED, 4])
        net = rng.standard_normal(30)
        flags = np.ones(30, dtype=bool)
        flags[[4, 13, 14]] = False  # sub-paths 1 and 4
        kept = np.concatenate([net[0:3], net[6:12], net[15:30]])
        expected = polynomial_feature(kept, tau=3, depth=6)
        got = polynomial_feature(net, tau=3, depth=6, reported=flags)
        reference, scale = _iisignature(kept, None, 6)
        assert _deviation(reference, got, scale) < _TOL
        assert _deviation(expected, got, scale) < 1e-14

    def test_a_row_is_the_drop_in_on_that_row(self) -> None:
        """Batching changes nothing a row reads: each row against the one-series form."""
        rng = np.random.default_rng([_SEED, 5])
        draws = [_draw("binomial-10", "outage", 300, rng) for _ in range(5)]
        nets = np.stack([d[0] for d in draws])
        flags = np.stack([d[1] for d in draws])
        got = polynomial_features(nets, tau=3, depth=4, reported=flags)
        for row, (net, f) in enumerate(draws):
            _, scale = _iisignature(net, f, 4)
            single = polynomial_feature(net, tau=3, depth=4, reported=f)
            assert _deviation(single, got[row], scale) < 1e-14


# ---------------------------------------------------------------------------
# The check has power
# ---------------------------------------------------------------------------


def _permuted_words(
    depth: int, letter_map: Callable[[tuple[int, ...]], tuple[int, ...]]
) -> list[int]:
    """Column order taking each word to ``letter_map(word)``'s position."""
    words = list(_words(depth))
    position = {w: i for i, w in enumerate(words)}
    return [position[letter_map(w)] for w in words]


class TestCheckHasPower:
    """A comparison that cannot fail is not a check. Each fault below must exceed ``_TOL``.

    The faults are applied to the map that :func:`polynomial_features` reads, so the feature goes
    through its real entry point with the fault inside it.
    """

    @staticmethod
    def _fixture() -> tuple[F64, B, F64, F64]:
        rng = np.random.default_rng([_SEED, 6])
        net, flags = _draw("binomial-30", "outage", 900, rng)
        reference, scale = _iisignature(net, flags, 5)
        return net, flags, reference, scale

    def _with_coef(self, monkeypatch: pytest.MonkeyPatch, coef: F64, net: F64, flags: B) -> F64:
        real = polynomial_map(5)
        faulty = replace(real, coef=coef)
        monkeypatch.setattr(pfm, "polynomial_map", lambda depth: faulty)
        got: F64 = polynomial_features(net[None, :], tau=3, depth=5, reported=flags[None, :])[0]
        monkeypatch.undo()
        return got

    def test_the_unfaulted_map_agrees(self) -> None:
        net, flags, reference, scale = self._fixture()
        got = polynomial_features(net[None, :], tau=3, depth=5, reported=flags[None, :])[0]
        assert _deviation(reference, got, scale) < _TOL

    def test_a_transposed_word(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """``S^{13}`` and ``S^{31}`` exchanged: the order of two letters within one word."""
        net, flags, reference, scale = self._fixture()
        coef = polynomial_map(5).coef.copy()
        lead_lag, lag_lead = (4 + w for w in level2_persistence_words())
        coef[:, [lead_lag, lag_lead]] = coef[:, [lag_lead, lead_lag]]
        assert _deviation(reference, self._with_coef(monkeypatch, coef, net, flags), scale) > _TOL

    def test_the_word_order_reversed(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Last letter most significant instead of first: the classic ordering mismatch."""
        net, flags, reference, scale = self._fixture()
        order = _permuted_words(5, lambda w: tuple(reversed(w)))
        coef = polynomial_map(5).coef[:, order]
        assert _deviation(reference, self._with_coef(monkeypatch, coef, net, flags), scale) > _TOL

    def test_lead_and_lag_swapped(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Channels (τ_lead, S_lead) and (τ_lag, S_lag) exchanged in every word."""
        net, flags, reference, scale = self._fixture()
        swap = {0: 2, 1: 3, 2: 0, 3: 1}
        order = _permuted_words(5, lambda w: tuple(swap[c] for c in w))
        coef = polynomial_map(5).coef[:, order]
        assert _deviation(reference, self._with_coef(monkeypatch, coef, net, flags), scale) > _TOL

    def test_one_coefficient_one_part_in_a_billion_off(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A precision fault far below any convention fault: ``S^{S_lead}``'s ``x₁`` term."""
        net, flags, reference, scale = self._fixture()
        coef = polynomial_map(5).coef.copy()
        coef[monomial_exponents(5).index((1, 0, 0)), 1] *= 1 + 1e-9
        assert _deviation(reference, self._with_coef(monkeypatch, coef, net, flags), scale) > _TOL


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


def _raised(call: Callable[[], object]) -> type[BaseException] | None:
    try:
        call()
    except Exception as exc:  # the type is what the test compares
        return type(exc)
    return None


_GOOD: Final[F64] = np.random.default_rng(_SEED).standard_normal(30)
_NONE_REPORTED: Final[B] = np.zeros(30, dtype=bool)

#: Each bad input: (net_z, tau, depth, reported). Oracle: the type iisignature's path raises.
_BAD: Final[dict[str, tuple[F64, int, int, B | npt.NDArray[np.int64] | None]]] = {
    "tau below two": (_GOOD, 1, 5, None),
    "series shorter than tau": (_GOOD[:2], 3, 5, None),
    "reported of another length": (_GOOD, 3, 5, np.ones(29, dtype=bool)),
    "reported not boolean": (_GOOD, 3, 5, np.ones(30, dtype=np.int64)),
    "no complete sub-path": (_GOOD, 3, 5, _NONE_REPORTED),
    "depth not locked": (_GOOD, 3, 7, None),
    "depth three": (_GOOD, 3, 3, None),
    "depth not locked and no complete sub-path": (_GOOD, 3, 7, _NONE_REPORTED),
}


class TestExceptions:
    """Oracle: the exception type :func:`subpath_expected_signature` raises on the same input."""

    @pytest.mark.parametrize("case", sorted(_BAD))
    def test_the_drop_in_raises_iisignatures_type(self, case: str) -> None:
        net, tau, depth, reported = _BAD[case]
        expected = _raised(
            lambda: subpath_expected_signature(net, tau=tau, depth=depth, reported=reported)  # type: ignore[arg-type]
        )
        assert expected is not None
        got = _raised(
            lambda: polynomial_feature(net, tau=tau, depth=depth, reported=reported)  # type: ignore[arg-type]
        )
        assert got is expected

    def test_no_complete_sub_path_is_its_own_type(self) -> None:
        """The case §6.4 and §6.6 act on, distinct from a refusal of bad input."""
        with pytest.raises(NoCompleteSubpathError):
            polynomial_feature(_GOOD, tau=3, depth=5, reported=_NONE_REPORTED)

    def test_one_empty_row_refuses_the_batch(self) -> None:
        """A batch is refused as ``stack_window_features`` refuses a window with no feature."""
        nets = np.stack([_GOOD, _GOOD])
        flags = np.stack([np.ones(30, dtype=bool), _NONE_REPORTED])
        with pytest.raises(NoCompleteSubpathError):
            polynomial_features(nets, tau=3, depth=5, reported=flags)
        assert polynomial_features(nets[:1], tau=3, depth=5, reported=flags[:1]).shape == (
            1,
            1364,
        )

    @pytest.mark.parametrize("tau", [2, 15])
    def test_another_tau_is_refused(self, tau: int) -> None:
        """Any other τ_s goes through iisignature (amendment 2026-12-10, sixth entry), which
        computes it."""
        assert subpath_expected_signature(_GOOD, tau=tau, depth=5).shape == (1364,)
        with pytest.raises(ValueError):
            polynomial_feature(_GOOD, tau=tau, depth=5)
        with pytest.raises(ValueError):
            polynomial_features(_GOOD[None, :], tau=tau, depth=5)

    def test_each_form_refuses_the_others_shape(self) -> None:
        with pytest.raises(ValueError):
            polynomial_feature(np.stack([_GOOD, _GOOD]), tau=3, depth=5)
        with pytest.raises(ValueError):
            polynomial_features(_GOOD, tau=3, depth=5)

    def test_a_locked_depth_outside_the_map_is_refused_by_the_map(self) -> None:
        with pytest.raises(ValueError):
            polynomial_map(7)


class TestPolynomialMapIsFrozen:
    """Records carry the digest, so the arrays it digests must not be writable."""

    def test_the_arrays_are_read_only(self) -> None:
        pmap: PolynomialMap = polynomial_map(5)
        with pytest.raises(ValueError):
            pmap.coef[0, 0] = 1.0
        with pytest.raises(ValueError):
            pmap.exponents[0, 0] = 1
