r"""What the whole-week shift lattice does to §6.8.5's 0.01 tail and to its reported K–S.

Why this exists
---------------
The §6.8.5 re-run (``docs/phase4_diagnostics.md`` 2026-10-16) is the first control read under the
adopted §6.6 test: the min-p of the ``full`` and ``central`` rules under whole-week shifts, 783
positions on the main set (amendment 2026-10-10). Its p-values sit on the 1/783 lattice and almost
only on its even steps, because the identity's min-p ties the other rule's top shifts. Two readings
of the verdict depend on that lattice and neither was measured on it:

- **the 0.01 tail's size.** A calibrated test's size is at most 7/783 (amendment 2026-10-10,
  "Measurements affected"); the ties lower it by an amount the 2026-10-08 entry named and did not
  measure;
- **the arms' K–S p**, reported and not gated, whose calibration (``TypeIArm.ks_p``: 0.057 at 0.05)
  was measured on the 5,479-shift lattice of the whole-day null.

What it computes
----------------
Two exchangeable models bracket the test, which correlates its two rules (``central``'s window lies
inside ``full``'s). The bracket holds under any dependence: each step in m adds at most two
positions to the union of the two rules' top-m sets, so 6 or 7 positions reach C <= 7, and the size
lies in [6/783, 7/783]. The independent model is not the most tied: negatively dependent rules sit
at 6/783 (the ``scripts/`` round, lens 6, F2; ``docs/phase4_diagnostics.md`` 2026-10-16).

The two models:

- **one rule**: the two rules agree, so p is uniform on {1, ..., 783}/783 and has no ties;
- **independent rules**: the identity's ranks ``a`` and ``b`` in the two rules are independent and
  uniform, ``m = min(a, b)``, and p is ``C / 783`` with ``C`` the shifts whose min-p is at most the
  identity's, ``2m - X``, ``X`` the hypergeometric overlap of the two rules' top-``m`` sets.

For each it prints the exact size at 0.01 (the independent model by enumerating ``(a, b)``) and the
rate at which the arms' K–S (``ks_uniformity_test``, the function the verdict calls) rejects at 0.05
on 9,900 null p-values, over 2,000 replicates. Nothing here reads data.

Usage::

    python scripts/study1_phase4_week_lattice.py
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import numpy.typing as npt
from scipy import stats

from gcpsig.controls.calibration_utils import ks_uniformity_test

#: Positions of the main set's week circle: 783 weeks, the identity and 782 shifts.
POSITIONS = 783
#: Replicates per arm in the §6.8.5 verdict.
N_REPS = 9_900
#: K–S replicates per model.
KS_REPLICATES = 2_000
#: This measurement's own seed (CLAUDE.md, amendment 2026-10-08), fixed before any replicate.
SEED = 20261016

Draw = Callable[[np.random.Generator, int], npt.NDArray[np.float64]]


def size_one_rule(alpha: float = 0.01) -> float:
    """``P(p < alpha)`` when p is uniform on the lattice."""
    return float(np.sum(np.arange(1, POSITIONS + 1) / POSITIONS < alpha) / POSITIONS)


def size_independent(alpha: float = 0.01) -> float:
    """``P(p < alpha)`` under independent rules, exactly, by enumerating the identity's ranks."""
    k_max = int(np.ceil(alpha * POSITIONS)) - 1  # the largest C with C / 783 < alpha
    total = 0.0
    for m in range(1, k_max + 1):  # C >= m, since the overlap X is at most m
        # a != b with min(a, b) = m: the identity is in one top-m set; X ~ H(782, m - 1, m).
        x = np.arange(0, m + 1)
        unequal = stats.hypergeom(POSITIONS - 1, m - 1, m).pmf(x)
        total += 2 * (POSITIONS - m) * float(np.sum(unequal[2 * m - x <= k_max]))
        # a == b == m: both sets hold it; X = 1 + H(782, m - 1, m - 1).
        y = np.arange(0, m)
        equal = stats.hypergeom(POSITIONS - 1, m - 1, m - 1).pmf(y)
        total += float(np.sum(equal[2 * m - (1 + y) <= k_max]))
    return total / POSITIONS**2


def draw_one_rule(rng: np.random.Generator, n: int) -> npt.NDArray[np.float64]:
    """``n`` null p-values of a single rule on the lattice."""
    return rng.integers(1, POSITIONS + 1, size=n) / POSITIONS


def draw_independent(rng: np.random.Generator, n: int) -> npt.NDArray[np.float64]:
    """``n`` null p-values of the min-p of two independent rules on the lattice."""
    a = rng.integers(1, POSITIONS + 1, size=n)
    b = rng.integers(1, POSITIONS + 1, size=n)
    m = np.minimum(a, b)
    equal = a == b
    others = POSITIONS - 1
    x = np.where(
        equal,
        1 + rng.hypergeometric(np.maximum(m - 1, 0), others - (m - 1), np.maximum(m - 1, 0)),
        # a != b keeps m <= 782; the clip only guards the branch np.where also evaluates.
        rng.hypergeometric(np.maximum(m - 1, 0), others - (m - 1), np.minimum(m, others)),
    )
    return (2 * m - x) / POSITIONS


def ks_rejection_rate(draw: Draw, rng: np.random.Generator) -> float:
    """Fraction of ``KS_REPLICATES`` arms of ``N_REPS`` null p whose K–S p is below 0.05."""
    hits = sum(
        int(ks_uniformity_test(draw(rng, N_REPS)).p_value < 0.05) for _ in range(KS_REPLICATES)
    )
    return hits / KS_REPLICATES


def main() -> int:
    """Print both models' size at 0.01 and K–S rejection rate at 0.05."""
    rng = np.random.default_rng(SEED)
    for name, size, draw in (
        ("one rule", size_one_rule(), draw_one_rule),
        ("independent rules", size_independent(), draw_independent),
    ):
        rate = ks_rejection_rate(draw, rng)
        se = np.sqrt(rate * (1 - rate) / KS_REPLICATES)
        print(f"{name}: size at 0.01 = {size:.5f}; K-S rejects at 0.05 in {rate:.4f} (SE {se:.4f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
