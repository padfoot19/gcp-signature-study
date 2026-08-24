"""Tests for §6.8.6 — the Phase-6 genuineness gate (Outcome-6 / Outcome-7 boundary).

The load-bearing assertion is that a ~33 % tertile **cannot trigger the gate however far
the effect attenuates**. That is not a detail: a genuinely distributed effect is *expected*
to collapse when a third of the evidence is removed, so a gate that let tertiles trigger
would fire on exactly the effects it exists to certify.
"""

from __future__ import annotations

import math

import pytest

from gcpsig.controls.genuineness import (
    ADMISSIBLE_SHARE,
    ROBUSTNESS_SHARES,
    Axis,
    GateVerdict,
    SubsetResult,
    genuineness_gate,
)

# Provisional pre-lock §9.2 value, re-measured 2026-08-24 under the origin-restart
# construction (was 8.28e-5). FULL is scaled with it so the FULL/FLOOR ratio these
# tests exercise (~3.6x) is unchanged — the gate's logic is relational, not absolute.
FLOOR = 2.587e-4
FULL = 9.37e-4


def _subset(axis: Axis, name: str, share: float, es: float) -> SubsetResult:
    return SubsetResult(axis=axis, name=name, event_window_share=share, es_without=es)


def _all_axes(**over: SubsetResult) -> tuple[SubsetResult, ...]:
    """One healthy subset per axis, overridable by axis name."""
    base = {
        "net": _subset(Axis.NETWORK_COMPOSITION, "count-tertile-1", 0.33, FULL * 0.7),
        "egg": _subset(Axis.EGG_IDENTITY, "egg-042", 0.04, FULL * 0.95),
        "time": _subset(Axis.TEMPORAL, "year-2004", 0.08, FULL * 0.92),
        "instr": _subset(Axis.INSTRUMENTAL, "flagged-tertile-leverage-decile", 0.10, FULL * 0.9),
    }
    base.update(over)
    return tuple(base.values())


def test_attenuation_statistic_is_the_ratio() -> None:
    s = _subset(Axis.EGG_IDENTITY, "egg-1", 0.05, 1.5e-4)
    assert s.attenuation(3.0e-4) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="es_full must be positive"):
        s.attenuation(0.0)


def test_a_distributed_effect_survives() -> None:
    report = genuineness_gate(_all_axes(), es_full=FULL, es_floor=FLOOR)
    assert report.verdict is GateVerdict.SURVIVED
    assert report.triggering_subset is None
    assert report.axes_run == frozenset(Axis)


def test_a_single_small_egg_carrying_the_effect_triggers() -> None:
    """Remove one egg holding 4 % of windows, effect drops below its own floor -> O7."""
    collapse = _subset(Axis.EGG_IDENTITY, "egg-042", 0.04, FLOOR * 0.5)
    report = genuineness_gate(_all_axes(egg=collapse), es_full=FULL, es_floor=FLOOR)
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is not None
    assert report.triggering_subset.name == "egg-042"


def test_a_tertile_can_never_trigger_however_far_it_attenuates() -> None:
    """THE DESIGN POINT: a distributed effect is EXPECTED to collapse without a third.

    A gate that let ~33 % tertiles trigger would fire on precisely the genuine, distributed
    effects it exists to certify. Tertiles are diagnostic context only.
    """
    dead = _subset(Axis.NETWORK_COMPOSITION, "count-tertile-1", 0.33, 0.0)
    report = genuineness_gate(_all_axes(net=dead), es_full=FULL, es_floor=FLOOR)
    assert report.verdict is GateVerdict.SURVIVED
    assert not dead.is_admissible()
    # ...but it must still be REPORTED, with its R_s available as context.
    assert dead in report.subsets
    assert dead.attenuation(FULL) == pytest.approx(0.0)


def test_admissibility_is_measured_at_the_boundary_not_assumed() -> None:
    """A single egg triggers only if its MEASURED share is <= 10 % — verified at run time."""
    at_cap = _subset(Axis.EGG_IDENTITY, "egg-big", ADMISSIBLE_SHARE, FLOOR * 0.1)
    over_cap = _subset(Axis.EGG_IDENTITY, "egg-big", ADMISSIBLE_SHARE + 0.001, FLOOR * 0.1)
    assert genuineness_gate(_all_axes(egg=at_cap), es_full=FULL, es_floor=FLOOR).verdict is (
        GateVerdict.TRIGGERED
    )
    assert genuineness_gate(_all_axes(egg=over_cap), es_full=FULL, es_floor=FLOOR).verdict is (
        GateVerdict.SURVIVED
    )


def test_the_floor_is_the_trigger_line_not_the_attenuation_ratio() -> None:
    """ "Drops below the floor" is the rule — a large R_s drop that stays above it survives."""
    big_drop_above_floor = _subset(Axis.TEMPORAL, "year-2004", 0.08, FLOOR * 1.01)
    report = genuineness_gate(_all_axes(time=big_drop_above_floor), es_full=FULL, es_floor=FLOOR)
    assert report.verdict is GateVerdict.SURVIVED
    assert big_drop_above_floor.attenuation(FULL) < 0.3, "a severe attenuation..."


def test_robustness_reads_at_five_and_fifteen_percent() -> None:
    """The spec requires the trigger also be reported at the 5 % and 15 % boundaries."""
    twelve = _subset(Axis.EGG_IDENTITY, "egg-12pct", 0.12, FLOOR * 0.5)
    report = genuineness_gate(_all_axes(egg=twelve), es_full=FULL, es_floor=FLOOR)
    assert set(report.robustness) == set(ROBUSTNESS_SHARES)
    assert report.verdict is GateVerdict.SURVIVED, "12% > 10% cap"
    assert report.robustness[0.05] is GateVerdict.SURVIVED
    assert report.robustness[0.15] is GateVerdict.TRIGGERED, "the 15% read reveals it"


def test_all_four_axes_are_required() -> None:
    """A gate evaluated on three axes could survive only because the fourth never ran."""
    partial = tuple(s for s in _all_axes() if s.axis is not Axis.INSTRUMENTAL)
    with pytest.raises(ValueError, match="all four axes"):
        genuineness_gate(partial, es_full=FULL, es_floor=FLOOR)
    genuineness_gate(partial, es_full=FULL, es_floor=FLOOR, require_all_axes=False)


def test_weakest_admissible_is_reported_even_when_surviving() -> None:
    report = genuineness_gate(_all_axes(), es_full=FULL, es_floor=FLOOR)
    assert report.weakest_admissible is not None
    assert report.weakest_admissible.axis is Axis.INSTRUMENTAL  # 0.9 x FULL, the lowest


def test_non_positive_full_effect_is_rejected() -> None:
    with pytest.raises(ValueError, match="es_full must be positive"):
        genuineness_gate(_all_axes(), es_full=0.0, es_floor=FLOOR)


def test_the_admissibility_cap_is_the_ten_percent_the_spec_names() -> None:
    """Every other assertion here reads the cap symbolically, so its value was free.

    ``test_admissibility_is_measured_at_the_boundary_not_assumed`` builds both of its
    fixtures out of ``ADMISSIBLE_SHARE`` itself, so the constant can be moved anywhere
    and that test still passes — the boundary travels with it. §6.8.6 fixes the number
    and states its reason: the cap is the leverage-**decile** boundary ("the smallest
    pre-named window-fraction that still holds enough windows to estimate ES_without_s
    stably"), which is why it is one tenth and not, say, one eighth. A decile that is
    not 10 % is not a decile, so the reason and the literal move together.
    """
    assert ADMISSIBLE_SHARE == 0.10
    assert ADMISSIBLE_SHARE == pytest.approx(1.0 / 10.0), "the cap is the decile boundary"


def test_a_subset_landing_exactly_on_the_floor_survives() -> None:
    """§6.8.6's rule is strict: triggers on ``ES_without_s < floor``, survives on ``>=``.

    The existing fixtures sit at ``FLOOR * 0.5`` and ``FLOOR * 1.01``, so the trigger
    line could shift by an epsilon in either direction unnoticed. Equality is the one
    input that separates the two spellings, and it is not a contrived one: the spec
    writes the survive arm as "ES_without_s ≥ the §9.2 floor for every admissible
    subset", so a subset resting exactly on its own detection floor must *not* dissolve
    the rejection. Both readings are exercised — the whole-report verdict and the
    named triggering subset, which is chosen by the same comparison.
    """
    on_floor = _subset(Axis.EGG_IDENTITY, "egg-042", 0.04, FLOOR)
    report = genuineness_gate(_all_axes(egg=on_floor), es_full=FULL, es_floor=FLOOR)
    assert report.verdict is GateVerdict.SURVIVED
    assert report.triggering_subset is None
    # ...and it is still the weakest admissible subset, so it was seen, not skipped.
    assert report.weakest_admissible is on_floor
    # One ulp below the floor is below the floor.
    just_below = _subset(Axis.EGG_IDENTITY, "egg-042", 0.04, math.nextafter(FLOOR, 0.0))
    assert just_below.es_without < FLOOR, "fixture must actually sit below the line"
    triggered = genuineness_gate(_all_axes(egg=just_below), es_full=FULL, es_floor=FLOOR)
    assert triggered.verdict is GateVerdict.TRIGGERED
