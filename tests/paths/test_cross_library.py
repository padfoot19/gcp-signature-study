r"""Cross-library validation of the signature backend: pySigLib against iisignature.

**Why this exists.** ``CLAUDE.md`` promised, from the initial scaffold, that "if pySigLib
is installed, an optional cross-library check runs in CI; iisignature is treated as the
reference if they disagree." No such check was ever written — the sentence was corrected on
2026-08-04 and this module was written to make the original claim true rather than to
retract it.

**What it is worth, and what it is not.** ``CLAUDE.md``'s cross-validation strategy is
explicit that iisignature is validated by *mathematical identities* (Chen, shuffle,
time-reversal, Brownian reference — see :mod:`tests.paths.test_signature`), not by
agreement with another library: two libraries implementing the same textbook recursion can
share a misreading of the convention, and agreement would then confirm nothing. This check
is therefore a **secondary** guard, and it covers a specific hazard the identities do not:

- Study 2 computes its ~385k bin signatures on the **GPU via pySigLib**
  (``proposal_study2.tex`` §Compute), while Study 1's locked protocol computes them on the
  CPU via iisignature. Both studies read the *same* frozen configuration, ``d = 4, L = 5,
  dim = 1364``. If the two libraries order words differently, or differ on whether the
  level-0 scalar is present, the two studies would silently be computing different feature
  vectors from the same specification. That is a convention mismatch, not an arithmetic
  error, and no single-library identity test can see it.

**iisignature is the reference.** Where the two disagree, iisignature's value is correct by
project policy (``CLAUDE.md``, "Library hierarchy"): pySigLib is the optional cross-check,
never the arbiter. :func:`_deviation_from_reference` takes the arguments in that order and
the failure messages say so, so a future reader cannot mistake which side is authoritative.

Tolerance
---------
``_TOL`` is measured, not guessed. Over 48 configurations — four path families
(``gaussian``, ``brownian``, ``line``, ``cumsum-drift``) × ``d ∈ {2, 3, 4, 7}`` ×
``L ∈ {4, 5, 6}`` — the worst scale-relative deviation observed on 2026-08-04 was
**2.646e-15**, i.e. float64 round-off. ``_TOL = 1e-11`` leaves ~4000× headroom over that
while still failing on a single entry perturbed by 1e-10 relative, which
:func:`test_tolerance_detects_realistic_faults` asserts rather than assumes. Recorded in
``docs/phase2_diagnostics.md``.

The statistic is ``max|reference - candidate| / max|reference|``, *not* elementwise
``np.allclose``. Signature entries within one vector span many orders of magnitude — level
``n`` components decay roughly like ``1/n!`` — so an elementwise relative tolerance is
dominated by near-zero entries where relative error is meaningless. Deviation relative to
the scale of the vector is the quantity that matters for a feature vector consumed whole.

References
----------
- ``CLAUDE.md`` — "Library hierarchy" (iisignature primary, pySigLib optional cross-check)
  and "Cross-validation strategy".
- ``docs/gcp3_exploratory_design_notes.md`` §Compute — Study 2's ``d = 4, L = 5, dim = 1364``.
- Reizenstein & Graham (2018), "The iisignature library".
"""

from __future__ import annotations

import math
from typing import Final

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.paths.signature import (
    LOCKED_DEPTHS,
    phi_scaled_signature,
    signature_levels,
    truncated_signature,
)

pysiglib = pytest.importorskip(
    "pysiglib",
    reason="pySigLib not installed; the cross-library check is optional (`--extra crosslib`)",
)

#: Scale-relative agreement required between the two libraries. See the module docstring:
#: measured worst case 2.646e-15 over 48 configurations, so this is ~4000x headroom, and
#: `test_tolerance_detects_realistic_faults` pins the other end — it still catches a 1e-10
#: relative perturbation of a single entry.
_TOL: Final[float] = 1e-11

#: Fixed so a failure is reproducible. Not `gcpsig.config.RNG_SEED`: nothing here feeds a
#: pre-registered quantity, and a distinct seed keeps that boundary obvious.
_SEED: Final[int] = 20260804

#: Study 2's frozen signature configuration (`docs/gcp3_exploratory_design_notes.md`).
#: `dim` is `sum(d**n for n in 1..L)` — the level-0 scalar is excluded, which is itself
#: part of what `test_length_convention_matches` checks.
_STUDY2_D: Final[int] = 4
_STUDY2_L: Final[int] = 5
_STUDY2_DIM: Final[int] = 1364


def _make_path(kind: str, n_samples: int, d: int, seed: int = _SEED) -> npt.NDArray[np.float64]:
    """Build one path of the named family.

    Four families, chosen so agreement is not an artefact of a single regime: ``gaussian``
    (rough, non-monotone increments), ``brownian`` (the analytical reference regime of the
    identity tests), ``line`` (degenerate — the signature has the closed form
    ``Δ^{⊗n}/n!``), and ``cumsum-drift`` (a drifting cumulative sum, the shape a GCP
    network path actually takes).
    """
    rng = np.random.default_rng(seed)
    if kind == "gaussian":
        return rng.normal(size=(n_samples, d))
    if kind == "brownian":
        return np.cumsum(rng.normal(scale=1 / np.sqrt(n_samples), size=(n_samples, d)), axis=0)
    if kind == "line":
        return np.linspace(0.0, 1.0, n_samples)[:, None] * rng.normal(size=(1, d))
    if kind == "cumsum-drift":
        return np.cumsum(rng.normal(loc=0.01, scale=1.0, size=(n_samples, d)), axis=0)
    raise ValueError(f"unknown path family: {kind!r}")


def _pysiglib_signature(path: npt.NDArray[np.float64], depth: int) -> npt.NDArray[np.float64]:
    """Compute the truncated signature via pySigLib in iisignature's convention.

    ``scalar_term=False`` drops the level-0 ``1``, matching iisignature and therefore
    :func:`gcpsig.paths.signature.truncated_signature`. Passed explicitly rather than
    relying on the default: it is the convention this whole module is checking, so it
    should be visible at the call site.
    """
    raw = pysiglib.sig(np.ascontiguousarray(path, dtype=np.float64), depth, scalar_term=False)
    return np.asarray(raw, dtype=np.float64)


def _deviation_from_reference(
    reference: npt.NDArray[np.float64],
    candidate: npt.NDArray[np.float64],
) -> float:
    """Return ``max|reference - candidate| / max|reference|``.

    Argument order encodes the policy: ``reference`` is always iisignature.
    """
    if reference.shape != candidate.shape:
        raise AssertionError(
            f"shape mismatch: iisignature (reference) {reference.shape} vs "
            f"pySigLib {candidate.shape} — a convention mismatch, not a numerical one"
        )
    scale = float(np.max(np.abs(reference)))
    if scale == 0.0:
        return float(np.max(np.abs(candidate)))
    return float(np.max(np.abs(reference - candidate)) / scale)


def _assert_agrees(
    reference: npt.NDArray[np.float64],
    candidate: npt.NDArray[np.float64],
    *,
    context: str,
) -> None:
    """Fail with a message naming iisignature as the authority."""
    deviation = _deviation_from_reference(reference, candidate)
    assert deviation < _TOL, (
        f"{context}: pySigLib deviates from iisignature by {deviation:.3e} "
        f"(scale-relative), above the {_TOL:.0e} tolerance. iisignature is the "
        f"reference (CLAUDE.md, Library hierarchy) — treat its value as correct and "
        f"investigate pySigLib, the convention flags, or the installed versions."
    )


class TestConventionAgreement:
    """The two libraries must agree on *shape and ordering*, not merely on arithmetic."""

    @pytest.mark.parametrize("d", [2, 3, 4])
    @pytest.mark.parametrize("depth", sorted(LOCKED_DEPTHS))
    def test_length_convention_matches(self, d: int, depth: int) -> None:
        """Both libraries emit ``sum(d**n for n in 1..L)`` entries, level-0 excluded."""
        expected = sum(d**n for n in range(1, depth + 1))
        path = _make_path("gaussian", 40, d)

        assert truncated_signature(path, depth).shape == (expected,)
        assert _pysiglib_signature(path, depth).shape == (expected,)

        # And the level-0 scalar is a *choice*, not an accident: asking for it adds
        # exactly one leading entry, equal to 1. If this ever changes, the `False` above
        # stops meaning what this module assumes it means.
        with_scalar = np.asarray(
            pysiglib.sig(np.ascontiguousarray(path), depth, scalar_term=True), dtype=np.float64
        )
        assert with_scalar.shape == (expected + 1,)
        assert with_scalar[0] == pytest.approx(1.0, abs=1e-12)
        assert _deviation_from_reference(_pysiglib_signature(path, depth), with_scalar[1:]) < _TOL

    @pytest.mark.parametrize("kind", ["gaussian", "brownian", "line", "cumsum-drift"])
    @pytest.mark.parametrize("d", [2, 3, 4])
    @pytest.mark.parametrize("depth", sorted(LOCKED_DEPTHS))
    def test_truncated_signature_matches(self, kind: str, d: int, depth: int) -> None:
        """The production wrapper agrees with pySigLib across families, dims and depths.

        Deliberately exercises :func:`truncated_signature` rather than ``iisignature.sig``
        directly: the wrapper is what every consumer calls, and its validation and dtype
        coercion are part of what "the signature backend" means here.
        """
        path = _make_path(kind, 60, d)
        _assert_agrees(
            truncated_signature(path, depth),
            _pysiglib_signature(path, depth),
            context=f"{kind} path, d={d}, L={depth}",
        )

    def test_study2_frozen_configuration(self) -> None:
        """The one configuration where a mismatch would silently split the two studies.

        Study 1 computes this on the CPU via iisignature; Study 2 computes the same
        ``d = 4, L = 5`` signature on the GPU via pySigLib. ``dim`` is asserted against the
        frozen 1364 so a convention change is caught as a number, not as a shape error
        somewhere downstream.
        """
        path = _make_path("cumsum-drift", 96, _STUDY2_D)
        reference = truncated_signature(path, _STUDY2_L)
        assert reference.shape == (_STUDY2_DIM,)
        _assert_agrees(
            reference,
            _pysiglib_signature(path, _STUDY2_L),
            context=f"Study 2 frozen config d={_STUDY2_D}, L={_STUDY2_L}, dim={_STUDY2_DIM}",
        )

    @pytest.mark.slow
    def test_higher_dimension(self) -> None:
        """A dimension well above the frozen ``d = 4``, where ordering bugs have more room."""
        path = _make_path("brownian", 50, 7)
        _assert_agrees(
            truncated_signature(path, 5),
            _pysiglib_signature(path, 5),
            context="d=7, L=5",
        )

    def test_level_boundaries_agree(self) -> None:
        """Per-level decomposition splits pySigLib's flat vector at the same offsets.

        ``signature_levels`` is what Test B (level-decomposed MMD, §6.2) consumes. Agreement
        on the concatenated vector does not by itself establish that the *blocks* line up
        — that requires the level sizes to match, which is what this checks.
        """
        d, depth = 3, 5
        path = _make_path("gaussian", 45, d)
        levels = signature_levels(path, depth)
        flat = _pysiglib_signature(path, depth)

        assert [lvl.size for lvl in levels] == [d**n for n in range(1, depth + 1)]
        cursor = 0
        for n, level in enumerate(levels, start=1):
            block = flat[cursor : cursor + level.size]
            _assert_agrees(level, block, context=f"level {n} block, d={d}, L={depth}")
            cursor += level.size
        assert cursor == flat.size


class TestDerivedFeatures:
    """φ-scaling is ours, not the library's — check it against an independent signature."""

    @pytest.mark.parametrize("c", [0.5, 1.0, 2.0])
    def test_phi_scaling_matches_independent_computation(self, c: float) -> None:
        """``phi_scaled_signature`` equals pySigLib's signature with level ``n`` times ``c**n``.

        This is the one place the cross-library comparison tests *our* arithmetic rather
        than the backend's: the level weights are applied by
        :func:`gcpsig.paths.signature.phi_scaled_signature`, and here they are reapplied
        by hand to a signature the other library computed. A wrong exponent, or weights
        applied to the wrong block, fails.
        """
        d, depth = 3, 5
        path = _make_path("brownian", 45, d)

        expected = _pysiglib_signature(path, depth).copy()
        cursor = 0
        for n in range(1, depth + 1):
            size = d**n
            expected[cursor : cursor + size] *= c**n
            cursor += size

        _assert_agrees(
            phi_scaled_signature(path, depth, c),
            expected,
            context=f"phi-scaled signature, c={c}, d={d}, L={depth}",
        )


class TestCheckHasPower:
    """A comparison that cannot fail is not a check. These assert it can."""

    def test_tolerance_detects_realistic_faults(self) -> None:
        """Convention and precision faults must exceed ``_TOL``.

        Each mutation below is a *plausible* way the two libraries could disagree, not an
        arbitrary corruption:

        - a reversed level block — the classic word-ordering mismatch;
        - two adjacent words transposed — a subtler index-arithmetic error;
        - level ``n`` divided by ``n!`` — the ``c**n`` vs ``c**n / n!`` φ-scaling
          convention this codebase explicitly chose between (see
          :func:`gcpsig.paths.signature.phi_scaled_signature`);
        - one entry perturbed by 1e-10 relative — a precision regression far below
          anything a convention bug would cause.

        If any of these passed, agreement in the tests above would be evidence of nothing.
        """
        d, depth = 4, 5
        path = _make_path("gaussian", 60, d)
        reference = truncated_signature(path, depth)
        candidate = _pysiglib_signature(path, depth)
        scale = float(np.max(np.abs(reference)))

        # Baseline: they really do agree, so the failures below are caused by the mutation.
        assert _deviation_from_reference(reference, candidate) < _TOL

        reversed_block = candidate.copy()
        reversed_block[d : d + d**2] = reversed_block[d : d + d**2][::-1]
        assert _deviation_from_reference(reference, reversed_block) > _TOL

        transposed = candidate.copy()
        transposed[d + 1], transposed[d + 2] = transposed[d + 2], transposed[d + 1]
        assert _deviation_from_reference(reference, transposed) > _TOL

        factorial_scaled = candidate.copy()
        cursor = 0
        for n in range(1, depth + 1):
            size = d**n
            factorial_scaled[cursor : cursor + size] /= math.factorial(n)
            cursor += size
        assert _deviation_from_reference(reference, factorial_scaled) > _TOL

        perturbed = candidate.copy()
        perturbed[100] += 1e-10 * scale
        assert _deviation_from_reference(reference, perturbed) > _TOL

    def test_shape_mismatch_is_reported_as_a_convention_error(self) -> None:
        """A length difference must fail loudly, not broadcast or silently truncate.

        The realistic cause is the level-0 scalar: one library including it and the other
        not differs by exactly one entry, and numpy would happily compare the wrong pairs
        if the arrays were sliced to a common length first.
        """
        path = _make_path("gaussian", 40, 3)
        reference = truncated_signature(path, 4)
        with_scalar = np.asarray(
            pysiglib.sig(np.ascontiguousarray(path), 4, scalar_term=True), dtype=np.float64
        )
        assert with_scalar.size == reference.size + 1
        with pytest.raises(AssertionError, match="convention mismatch"):
            _deviation_from_reference(reference, with_scalar)
