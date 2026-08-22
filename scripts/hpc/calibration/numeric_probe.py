"""Cross-environment bit-identity check on the calibration's real numeric path.

Run this in two environments and compare the output line for line. It exists
because the §9 calibration had to move to a machine whose environment could not
be built the same way as the development one, and "the versions match" is not
the same claim as "the numbers match".

The §9 outputs feed locked values. Substituting an environment is therefore a
provenance question, not a convenience one: a different BLAS backend can move
floating-point results in the last bits, which is enough to shift a permutation
p-value across a threshold or change a level share in the digit that gets
reported. `docs/phase6_diagnostics.md` (2026-08-22) records the measurement this
script produced when the run moved to NUS Atlas.

What it covers is the path the calibration actually walks — synthetic
generators → §5.1 sub-path expected signature → linear and RBF MMD² →
permutation null at the pre-registered seed — rather than a generic numpy
smoke test. Arrays are compared by SHA-256 of their raw bytes, so agreement is
bitwise and not to a tolerance.

**What it does not establish.** It is one geometry at one seed, and a small one:
depth 4, twelve windows, 120 seconds, five eggs, B = 200. It would not catch a
divergence that only appears at production scale, in a code path this does not
touch (Test C's solver, the Phase-5 Gram), or under a different worker count.
It is evidence that the two environments agree on this computation, which is the
narrowest claim that still bears on the decision.

Usage::

    <env-a>/bin/python scripts/hpc/calibration/numeric_probe.py
    <env-b>/bin/python scripts/hpc/calibration/numeric_probe.py
"""

from __future__ import annotations

import hashlib

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.synthetic import BinomialNullGenerator, InterEggCorrelationGenerator
from gcpsig.mmd.permutation import permutation_test
from gcpsig.mmd.statistic import linear_mmd_squared, rbf_mmd_squared
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature


def digest(a: npt.NDArray[np.floating]) -> str:
    """SHA-256 of the array's raw float64 bytes — bitwise, not to a tolerance."""
    return hashlib.sha256(np.ascontiguousarray(a, dtype=np.float64).tobytes()).hexdigest()[:16]


def main() -> None:
    """Print the probe's six quantities, one per line, for diffing across hosts."""
    event = np.vstack(
        [
            subpath_expected_signature(
                BinomialNullGenerator().generate(120, 5, seed=1000 + k).mean(axis=1),
                tau=SUBPATH_TAU_HEADLINE,
                depth=4,
            )[None, :]
            for k in range(12)
        ]
    )
    baseline = np.vstack(
        [
            subpath_expected_signature(
                InterEggCorrelationGenerator(rho=0.05).generate(120, 5, seed=2000 + k).mean(axis=1),
                tau=SUBPATH_TAU_HEADLINE,
                depth=4,
            )[None, :]
            for k in range(12)
        ]
    )

    print(f"  sig(event)    {digest(event)}")
    print(f"  sig(baseline) {digest(baseline)}")
    print(f"  linear MMD2   {linear_mmd_squared(event, baseline):.17g}")
    print(f"  rbf MMD2      {rbf_mmd_squared(event, baseline):.17g}")
    res = permutation_test(event, baseline, linear_mmd_squared, B=200, seed=RNG_SEED)
    print(f"  perm p        {res.p_value:.17g}")
    print(f"  perm dist     {digest(res.permutation_distribution)}")

    # Informational only. The BLAS *label* differs between a PyPI-wheel numpy
    # and a conda-forge one even when every number above is identical, so it is
    # reported but is not the check.
    blas = np.__config__.show(mode="dicts")["Build Dependencies"]["blas"]
    print(f"  blas (label)  {blas.get('name')}")


if __name__ == "__main__":
    main()
