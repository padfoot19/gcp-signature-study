"""Tests for the pre-registered permutation-count guard.

``B_PREREG`` was pinned from the project's first weeks, but nothing enforced it: every
permutation entry point guarded only ``B < 1``. Pinning a constant and enforcing it are
different acts, and the gap between them is invisible until someone reports a
pre-registered verdict computed at B = 200. These tests pin the second act.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.mmd.permutation import (
    B_PREREG,
    ProtocolViolationError,
    require_prereg_permutations,
)
from gcpsig.study2.gdelt.sweep.lattice import default_lattice
from gcpsig.study2.gdelt.sweep.phi import run_phi_sweep
from gcpsig.study2.gdelt.sweep.split import run_time_split
from gcpsig.study2.gdelt.sweep.statistic import MmdReducer
from gcpsig.study2.gdelt.sweep.synthetic import NullSignatureProvider
from gcpsig.study2.gdelt.sweep.universe import FamilyUniverse


def _universe(n: int = 400) -> FamilyUniverse:
    rng = np.random.default_rng(0)
    bins = np.arange(n, dtype=np.int64) * 3
    return FamilyUniverse("guard", bins, rng.normal(size=n), (bins // 4 % 48).astype(np.int16))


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


# ------------------------------------------------- the guard is wired where verdicts are made


def test_time_split_verdict_is_guarded() -> None:
    universe = _universe()
    with pytest.raises(ProtocolViolationError, match="time-split replication verdict"):
        run_time_split(
            universe,
            NullSignatureProvider(16, seed=1),
            MmdReducer(),
            default_lattice(),
            n_permutations=50,
        )


def test_phi_readout_is_guarded() -> None:
    universe = _universe()
    with pytest.raises(ProtocolViolationError, match="phi-axis readout"):
        run_phi_sweep(
            universe,
            NullSignatureProvider(16, seed=1),
            MmdReducer(),
            default_lattice(),
            n_permutations=50,
        )


def test_guarded_entry_points_still_run_when_marked() -> None:
    """The opt-out must actually work, or the guard just breaks calibration."""
    universe = _universe()
    report = run_time_split(
        universe,
        NullSignatureProvider(16, seed=1),
        MmdReducer(),
        default_lattice(),
        n_permutations=50,
        exploratory_reason="unit test",
    )
    assert report.series_id == "guard"


def test_the_engine_itself_is_deliberately_unguarded() -> None:
    """The floor binds on *verdicts*, not on the primitive.

    ``run_sweep`` is the engine every calibration, validation battery and unit test drives;
    guarding it would force an opt-out at ~100 call sites, and a guard that everyone routinely
    bypasses is worse than none — the bypass stops being a signal. So the floor sits at the
    layer that produces a reportable pre-registered verdict.
    """
    from gcpsig.study2.gdelt.sweep.engine import run_sweep

    result = run_sweep(
        _universe(),
        NullSignatureProvider(16, seed=1),
        MmdReducer(),
        default_lattice(),
        n_permutations=20,
        rng=np.random.default_rng(0),
    )
    assert result.n_permutations == 20
