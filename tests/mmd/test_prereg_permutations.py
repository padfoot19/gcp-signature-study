"""Tests for the pre-registered permutation-count guard.

``B_PREREG`` was pinned from the project's first weeks, but nothing enforced it: every
permutation entry point guarded only ``B < 1``. Pinning a constant and enforcing it are
different acts, and the gap between them is invisible until someone reports a
pre-registered verdict computed at B = 200. These tests pin the second act.

This file tested the guard's wiring into the second study's sweep too, until 2026-12-06, when those
tests moved to a private file with the code they drive (the repository split, step 1). Which
modules reach a permutation and whether each is guarded is
``tests/audit/test_permutation_floor_wiring.py``'s.
"""

from __future__ import annotations

import pytest

from gcpsig.mmd.permutation import (
    B_PREREG,
    ProtocolViolationError,
    require_prereg_permutations,
)


def test_the_floor_is_the_pre_registered_constant() -> None:
    assert B_PREREG == 10_000


def test_at_or_above_the_floor_passes() -> None:
    require_prereg_permutations(B_PREREG, context="ok")
    require_prereg_permutations(B_PREREG + 1, context="ok")


def test_below_the_floor_raises_and_names_both_numbers() -> None:
    with pytest.raises(ProtocolViolationError) as excinfo:
        require_prereg_permutations(200, context="time-split replication verdict")
    message = str(excinfo.value)
    assert "200" in message and str(B_PREREG) in message
    assert "time-split replication verdict" in message, "the error must say what was refused"


def test_the_escape_hatch_is_a_reason_not_a_boolean() -> None:
    """A reason string is greppable and self-documenting; a bare flag would not be.

    This is the design point: sub-floor runs are legitimate (calibration, unit tests) and
    only need to be *visible*, so the opt-out is deliberately awkward to write thoughtlessly.
    """
    require_prereg_permutations(10, context="calibration", exploratory_reason="reduced-B sweep")
    with pytest.raises(TypeError):
        require_prereg_permutations(10, context="x", exploratory_reason=True)  # type: ignore[arg-type]


def test_an_empty_reason_still_counts_as_marked() -> None:
    """Documented behaviour: only ``None`` triggers the floor.

    An empty string is a poor reason but an explicit one, and silently rejecting it would
    make the guard's contract turn on a distinction callers cannot see in the signature.
    """
    require_prereg_permutations(10, context="x", exploratory_reason="")
