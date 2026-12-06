"""Tests pinning the pre-registered φ-scaling grid (§9.1).

Two failures this prevents, both of which already happened once:

- the grid living **only in prose**, where it went stale and kept the pre-amendment
  ``{1.0, 1.5, 2.0, 3.0}`` after §9.1 was extended below 1;
- the grid **silently desyncing** between the places that must agree.

There were three places: Study 1's constant, its power sweep, and the second study's φ axis. The
pin of all three moved to a private test file on 2026-12-06 with the code it reads (the repository
split, step 1); Study 1's two are pinned here.
"""

from __future__ import annotations

import pytest

from gcpsig.controls.runners.power_sweep import DEFAULT_C_GRID
from gcpsig.paths.signature import LOCKED_PHI_C_GRID, require_prereg_c


def test_the_grid_matches_the_amended_section_9_1() -> None:
    """§9.1 as amended 2026-07-11 extends below 1; the pre-amendment grid did not."""
    assert LOCKED_PHI_C_GRID == (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
    assert min(LOCKED_PHI_C_GRID) < 1.0, "must probe level-down-weighting"


def test_study_one_s_two_definitions_agree() -> None:
    """Study 1's constant and its power sweep cannot drift apart."""
    assert LOCKED_PHI_C_GRID == DEFAULT_C_GRID


def test_the_guard_admits_the_grid_and_refuses_the_rest() -> None:
    for c in LOCKED_PHI_C_GRID:
        require_prereg_c(c, context="§9.1 selection")
    with pytest.raises(ValueError, match="outside the pre-registered"):
        require_prereg_c(0.7, context="§9.1 selection")


def test_the_logistic_grid_is_a_different_thing() -> None:
    """The collision that made the φ grid look pinned when it was not.

    ``LOGISTIC_C_GRID`` is Test C's classifier regularisation — the scikit-learn ``C``,
    an inverse regularisation strength — and has nothing to do with φ-scaling.
    """
    from gcpsig.supervised import LOGISTIC_C_GRID

    assert LOGISTIC_C_GRID != LOCKED_PHI_C_GRID
    assert set(LOGISTIC_C_GRID) & set(LOCKED_PHI_C_GRID) == {1.0}, "only the trivial overlap"
