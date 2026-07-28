"""Shared MMD + permutation harness.

Statistic-agnostic infrastructure for the pre-registered MMD-style
two-sample tests. Phase 3 (Tests A, B, D, E), Phase 5 (matrix-level
MMD) and the Phase 6 controls all consume this module; nothing in
here knows about signatures, paths, or events.

The pre-registered objects (``docs/pre_registration.md`` §6.1 and
Appendix A):

- :func:`linear_mmd_squared` — unbiased MMD² with the linear
  kernel ``k(x, y) = ⟨x, y⟩``; the **headline** statistic on the
  φ-weighted truncated signature.
- :func:`rbf_mmd_squared` — unbiased MMD² with the Gaussian
  kernel; **robustness** statistic, σ via the median heuristic on
  the pooled sample by default.
- :func:`median_heuristic_sigma` — pre-registered σ-selection rule
  (median of pairwise Euclidean distances on ``X ∪ Y``).
- :func:`permutation_test` and :class:`PermutationResult` — the
  pooled-permutation null calibration with the
  ``(1 + #ge) / (B + 1)`` empirical p-value.
- :data:`B_PREREG` — locked permutation count ``B = 10,000``, and
  :func:`require_prereg_permutations`, the guard that enforces it where a
  pre-registered verdict is produced.

References
----------
- ``docs/pre_registration.md`` §6.1, Appendix A.
- ``docs/phase3_diagnostics.md`` (formula provenance, seeding
  policy, super-uniformity argument).
"""

from gcpsig.mmd.kernels import (
    linear_gram,
    median_heuristic_sigma,
    pairwise_squared_distances,
    rbf_gram,
)
from gcpsig.mmd.permutation import (
    B_PREREG,
    PermutationResult,
    ProtocolViolationError,
    permutation_test,
    require_prereg_permutations,
)
from gcpsig.mmd.statistic import (
    linear_mmd_squared,
    rbf_mmd_squared,
    unbiased_mmd_squared_from_grams,
)

__all__ = [
    "B_PREREG",
    "PermutationResult",
    "ProtocolViolationError",
    "linear_gram",
    "linear_mmd_squared",
    "median_heuristic_sigma",
    "pairwise_squared_distances",
    "permutation_test",
    "rbf_gram",
    "rbf_mmd_squared",
    "require_prereg_permutations",
    "unbiased_mmd_squared_from_grams",
]
