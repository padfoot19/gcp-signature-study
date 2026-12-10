"""Tests for §6.8.6 — the Phase-6 genuineness gate (Outcome-6 / Outcome-7 boundary).

The load-bearing assertion is that a ~33 % tertile **cannot trigger the gate however far
the effect attenuates**. That is not a detail: a genuinely distributed effect is *expected*
to collapse when a third of the evidence is removed, so a gate that let tertiles trigger
would fire on exactly the effects it exists to certify.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls.genuineness import (
    ADMISSIBLE_SHARE,
    ATTENUATION_CUT,
    ROBUSTNESS_SHARES,
    Axis,
    AxisStatus,
    GateVerdict,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.mmd.statistic import unbiased_mmd_squared_from_grams
from gcpsig.supervised.outcome import GenuinenessGate

# Provisional pre-lock §9.2 value, re-measured 2026-08-24 under the origin-restart
# construction (was 8.28e-5). FULL is scaled with it so the FULL/FLOOR ratio these
# tests exercise (~3.6x) is unchanged — the gate's logic is relational, not absolute.
# The floor is 0.276 of FULL, under a third: a subset below the floor here is under the cut too,
# so the tests that tell the two readings apart set their own effect sizes.
FLOOR = 2.587e-4
FULL = 9.37e-4

EGGS = ("egg-1", "egg-2")
YEARS = ("year-2003", "year-2004")


def _subset(family: SubsetFamily, name: str, share: float, es: float) -> SubsetResult:
    return SubsetResult(family=family, name=name, event_window_share=share, es_without=es)


def _roster(full: float = FULL, /, **over: SubsetResult) -> tuple[SubsetResult, ...]:
    """§6.8.6's pre-named roster, every subset healthy at ``full``, overridable by key."""
    base = {
        **{
            f"count{i}": _subset(SubsetFamily.COUNT_TERTILE, f"count-{i}", 0.33, full * 0.7)
            for i in range(3)
        },
        "egg1": _subset(SubsetFamily.SINGLE_EGG, "egg-1", 0.04, full * 0.95),
        "egg2": _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, full * 0.96),
        "year1": _subset(SubsetFamily.CALENDAR_YEAR, "year-2003", 0.08, full * 0.92),
        "year2": _subset(SubsetFamily.CALENDAR_YEAR, "year-2004", 0.08, full * 0.93),
        "decile": _subset(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", 0.10, full * 0.5),
        **{
            f"integrity{i}": _subset(
                SubsetFamily.INTEGRITY_TERTILE, f"integrity-{i}", 0.33, full * 0.7
            )
            for i in range(3)
        },
        "sliver": _subset(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.033, full * 0.9),
    }
    base.update(over)
    return tuple(base.values())


_ROSTER_KEYS = (
    *(f"count{i}" for i in range(3)),
    "egg1",
    "egg2",
    "year1",
    "year2",
    "decile",
    *(f"integrity{i}" for i in range(3)),
    "sliver",
)


def _roster_by_key() -> dict[str, SubsetResult]:
    return dict(zip(_ROSTER_KEYS, _roster(), strict=True))


def _gate(
    subsets: tuple[SubsetResult, ...],
    *,
    es_full: float = FULL,
    es_floor: float = FLOOR,
    **kwargs: Any,
) -> GenuinenessReport:
    return genuineness_gate(
        subsets, es_full=es_full, es_floor=es_floor, eggs=EGGS, years=YEARS, **kwargs
    )


def _axis(report: GenuinenessReport, axis: Axis) -> Any:
    return next(a for a in report.axes if a.axis is axis)


def test_attenuation_statistic_is_the_ratio() -> None:
    s = _subset(SubsetFamily.SINGLE_EGG, "egg-1", 0.05, 1.5e-4)
    assert s.attenuation(3.0e-4) == pytest.approx(0.5)
    with pytest.raises(ValueError, match="es_full must be positive"):
        s.attenuation(0.0)


def test_a_distributed_effect_survives() -> None:
    report = _gate(_roster())
    assert report.verdict is GateVerdict.SURVIVED
    assert report.triggering_subset is None
    assert frozenset(s.axis for s in report.subsets) == frozenset(Axis)


def test_a_single_small_egg_carrying_the_effect_triggers() -> None:
    """Remove one egg holding 4 % of windows and 0.14 of the effect is left -> O7."""
    collapse = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, FLOOR * 0.5)
    report = _gate(_roster(egg2=collapse))
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is collapse


def test_the_integrity_sliver_can_trigger() -> None:
    """Oracle: §6.8.6's trigger list. It is the only instrumental subset that can."""
    collapse = _subset(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.033, FLOOR * 0.5)
    report = _gate(_roster(sliver=collapse))
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is collapse


def test_a_tertile_can_never_trigger_however_far_it_attenuates() -> None:
    """THE DESIGN POINT: a distributed effect is EXPECTED to collapse without a third.

    A gate that let ~33 % tertiles trigger would fire on precisely the genuine, distributed
    effects it exists to certify. Tertiles are diagnostic context only.
    """
    dead = _subset(SubsetFamily.COUNT_TERTILE, "count-0", 0.33, 0.0)
    report = _gate(_roster(count0=dead))
    assert report.verdict is GateVerdict.SURVIVED
    assert not dead.is_admissible()
    # ...but it must still be REPORTED, with its R_s available as context.
    assert dead in report.subsets
    assert dead.attenuation(FULL) == pytest.approx(0.0)


def test_the_leverage_decile_is_direct_removal_in_float64() -> None:
    """Oracle: the statistic recomputed with each window removed. A common effect near 1 against a
    per-window spread of 3e-5, as at the registered geometry (a spread of 1e-4 beside common terms
    near 2, in a statistic near 0.002). Multiplying either common term by m(m-1) or mn instead of dividing leaves the decile in
    exact arithmetic and scrambles it in float64: 10 and 42 of its 45 windows. The campaign classed
    both mutants `invariance` (the ``controls/`` round, chunk 3, lens 8, L2)."""
    rng = np.random.default_rng(4)
    base = rng.standard_normal(32) / math.sqrt(32)
    events = 1.1 * base + 0.01 * rng.standard_normal((450, 32))
    baselines = base + 0.01 * rng.standard_normal((4_500, 32))

    def statistic(x: npt.NDArray[np.float64]) -> float:
        m, n = x.shape[0], baselines.shape[0]
        xs, ys = x.sum(axis=0), baselines.sum(axis=0)
        return float(
            (xs @ xs - (x * x).sum()) / (m * (m - 1))
            + (ys @ ys - (baselines * baselines).sum()) / (n * (n - 1))
            - 2.0 * (xs @ ys) / (m * n)
        )

    full = statistic(events)
    drop = np.array([full - statistic(np.delete(events, i, axis=0)) for i in range(450)])
    expected = set(np.argsort(-drop, kind="stable")[:45].tolist())
    assert set(leverage_decile(events, baselines).tolist()) == expected


def test_the_leverage_decile_can_never_trigger() -> None:
    """Oracle: amendment 2026-10-30, seventh entry. Chosen on the statistic, it collapses a uniform
    effect at GCP scale (``docs/phase6_diagnostics.md`` 2026-10-30), so it is reported only, at a
    share a subset of another family could trigger at."""
    dead = _subset(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", 0.10, 0.0)
    report = _gate(_roster(decile=dead))
    assert report.verdict is GateVerdict.SURVIVED
    assert not dead.is_admissible()
    assert dead in report.subsets


def test_admissibility_is_measured_at_the_boundary_not_assumed() -> None:
    """A single egg triggers only if its MEASURED share is <= 10 % — verified at run time."""
    at_cap = _subset(SubsetFamily.SINGLE_EGG, "egg-2", ADMISSIBLE_SHARE, FLOOR * 0.1)
    over_cap = _subset(SubsetFamily.SINGLE_EGG, "egg-2", ADMISSIBLE_SHARE + 0.001, FLOOR * 0.1)
    assert _gate(_roster(egg2=at_cap)).verdict is GateVerdict.TRIGGERED
    assert _gate(_roster(egg2=over_cap)).verdict is GateVerdict.SURVIVED


def test_a_removal_leaving_the_effect_over_the_floor_and_under_a_third_triggers() -> None:
    """Oracle: §6.8.6 as amended 2026-11-19, second entry, "R_s < 1/3". By hand: 2 floors left of
    10 is a fifth.

    The floor reading called this survived, since what is left would still be a rejection. It is
    the cell that tells the share of the effect from the share of the floor."""
    full = FLOOR * 10.0
    carried = _subset(SubsetFamily.CALENDAR_YEAR, "year-2004", 0.08, FLOOR * 2.0)
    report = _gate(_roster(full, year2=carried), es_full=full)
    assert carried.attenuation(full) == pytest.approx(0.2)
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is carried
    temporal = _axis(report, Axis.TEMPORAL)
    assert temporal.status is AxisStatus.TRIGGERED
    assert temporal.keeps_cut is False
    assert temporal.clears_floor is True, "the reading it replaced, reported beside it"


def test_a_removal_leaving_the_effect_under_the_floor_and_over_a_third_survives() -> None:
    """Oracle: the same sentence. By hand: 0.9 floors left of 1.5 is 0.6 of the effect.

    The case the amendment was made for: an even effect a little over the floor, with a leave-out
    a little under it. The floor reading called it carried by that subset."""
    full = FLOOR * 1.5
    dip = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, FLOOR * 0.9)
    report = _gate(_roster(full, egg2=dip), es_full=full)
    assert dip.attenuation(full) == pytest.approx(0.6)
    assert report.verdict is GateVerdict.SURVIVED
    assert report.triggering_subset is None
    assert report.weakest_admissible is dip
    egg_axis = _axis(report, Axis.EGG_IDENTITY)
    assert egg_axis.status is AxisStatus.SURVIVED
    assert egg_axis.keeps_cut is True
    assert egg_axis.clears_floor is False, "the reading it replaced, reported beside it"


def test_the_cut_is_the_third_the_spec_names() -> None:
    """Oracle: §6.8.6 and Appendix A, "R_s < 1/3". The fixtures below state their own numbers, so
    this is the one place the literal is read."""
    assert ATTENUATION_CUT == 1.0 / 3.0


@pytest.mark.parametrize(
    ("left", "verdict"),
    [
        pytest.param(0.30, GateVerdict.TRIGGERED, id="0.30 left: a cut of a quarter would survive"),
        pytest.param(0.40, GateVerdict.SURVIVED, id="0.40 left: a cut of a half would trigger"),
    ],
)
def test_a_third_is_told_from_a_quarter_and_from_a_half(left: float, verdict: GateVerdict) -> None:
    """Oracle: by hand, on an effect of 1 with a floor of 0.1 that neither number is near."""
    subset = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, left)
    report = _gate(_roster(1.0, egg2=subset), es_full=1.0, es_floor=0.1)
    assert report.verdict is verdict


def test_a_removal_that_leaves_exactly_a_third_survives() -> None:
    """Oracle: "R_s < 1/3" is strict, and the survive arm reads "R_s ≥ 1/3". A third of 3.0 is
    1.0, exactly in float64, so equality is reachable and one ulp under it is under it.

    Read on the verdict, the named subset and the axis, which the same comparison decides."""
    at = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, 1.0)
    report = _gate(_roster(3.0, egg2=at), es_full=3.0, es_floor=0.5)
    assert report.verdict is GateVerdict.SURVIVED
    assert report.triggering_subset is None
    assert report.weakest_admissible is at, "it was seen, not skipped"
    egg_axis = _axis(report, Axis.EGG_IDENTITY)
    assert egg_axis.status is AxisStatus.SURVIVED
    assert egg_axis.min_es_without == 1.0
    assert egg_axis.keeps_cut is True
    under = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, math.nextafter(1.0, 0.0))
    below = _gate(_roster(3.0, egg2=under), es_full=3.0, es_floor=0.5)
    assert below.verdict is GateVerdict.TRIGGERED
    assert below.triggering_subset is under
    assert _axis(below, Axis.EGG_IDENTITY).keeps_cut is False


def test_a_removal_that_leaves_a_negative_effect_triggers() -> None:
    """Oracle: the rule, on the case a carrier gives. Unbiased MMD² without the carrier is noise
    about zero: the median left was −0.03 to −0.06 of the effect in every carried cell
    (``docs/phase6_diagnostics.md`` 2026-11-19)."""
    gone = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, -0.05 * FULL)
    report = _gate(_roster(egg2=gone))
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is gone


def test_the_lowest_of_several_carriers_is_the_one_named() -> None:
    """Oracle: §6.8.6's Reporting, "the triggering subset named": the removal that leaves least."""
    egg = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, 0.2 * FULL)
    year = _subset(SubsetFamily.CALENDAR_YEAR, "year-2003", 0.08, 0.1 * FULL)
    sliver = _subset(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.033, 0.3 * FULL)
    report = _gate(_roster(egg2=egg, year1=year, sliver=sliver))
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is year


def test_robustness_reads_at_five_and_fifteen_percent() -> None:
    """The spec requires the trigger also be reported at the 5 % and 15 % boundaries."""
    twelve = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.12, FLOOR * 0.5)
    report = _gate(_roster(egg2=twelve))
    assert set(report.robustness) == set(ROBUSTNESS_SHARES)
    assert report.verdict is GateVerdict.SURVIVED, "12% > 10% cap"
    assert report.robustness[0.05] is GateVerdict.SURVIVED
    assert report.robustness[0.15] is GateVerdict.TRIGGERED, "the 15% read reveals it"


@pytest.mark.parametrize(
    "drop",
    ["count0", "egg2", "year1", "decile", "integrity1", "sliver"],
)
def test_a_roster_short_of_a_pre_named_subset_is_refused(drop: str) -> None:
    """Oracle: §6.8.6, "all four run; subsets fixed here". A roster without the egg that would
    trigger read as survived, and one tertile satisfied an axis whose trigger is the sliver
    (the ``controls/`` round, chunk 3, lens 1, K5)."""
    full = dict(zip(_ROSTER_KEYS, _roster(), strict=True))
    del full[drop]
    with pytest.raises(ValueError):
        _gate(tuple(full.values()))


def test_a_repeated_or_unnamed_egg_is_refused() -> None:
    """Oracle: ``eggs`` and ``years``, read from the event set by the caller."""
    twin = _subset(SubsetFamily.SINGLE_EGG, "egg-1", 0.04, FULL)
    stray = _subset(SubsetFamily.CALENDAR_YEAR, "year-1999", 0.08, FULL)
    with pytest.raises(ValueError):
        _gate(_roster(twin=twin))  # every egg named, one twice
    with pytest.raises(ValueError):
        _gate(_roster(year2=stray))


@pytest.mark.parametrize(
    ("over", "es_full"),
    [
        pytest.param({"egg2": ("es_without", math.nan)}, FULL, id="NaN effect"),
        pytest.param({"egg2": ("es_without", math.inf)}, FULL, id="infinite effect"),
        pytest.param({"egg2": ("event_window_share", math.nan)}, FULL, id="NaN share"),
        pytest.param({"egg2": ("event_window_share", -0.01)}, FULL, id="negative share"),
        pytest.param({"egg2": ("event_window_share", 1.01)}, FULL, id="share above 1"),
        pytest.param({}, math.nan, id="NaN full effect"),
    ],
)
def test_a_measurement_that_cannot_be_read_is_refused(
    over: dict[str, tuple[str, float]], es_full: float
) -> None:
    """Oracle: nothing compares false into a pass. Each read ``survived``: a NaN is never below
    the floor, and a NaN share is never over the cap."""
    roster = _roster_by_key()
    for key, (field, value) in over.items():
        changes: dict[str, Any] = {field: value}
        roster[key] = replace(roster[key], **changes)
    with pytest.raises(ValueError):
        _gate(tuple(roster.values()), es_full=es_full)


def test_a_floor_that_is_not_positive_is_refused() -> None:
    with pytest.raises(ValueError):
        genuineness_gate(_roster(), es_full=FULL, es_floor=0.0, eggs=EGGS, years=YEARS)
    with pytest.raises(ValueError):
        genuineness_gate(_roster(), es_full=FULL, es_floor=math.nan, eggs=EGGS, years=YEARS)


def test_weakest_admissible_is_reported_even_when_surviving() -> None:
    report = _gate(_roster())
    assert report.weakest_admissible is not None
    assert report.weakest_admissible.axis is Axis.INSTRUMENTAL  # 0.9 x FULL, the lowest


@pytest.mark.parametrize("es_full", [FLOOR * 0.9, 0.0, -FLOOR])
def test_below_the_floor_the_gate_reports_and_does_not_trigger(es_full: float) -> None:
    """Oracle: amendment 2026-10-30, seventh entry (the ``controls/`` round, chunk 3, lens 1, K2).

    A sub-floor effect's worst leave-out is already below the floor, so this triggered with
    nothing dropped and routed to Outcome 7; and ES_full ≤ 0, about 60 % of nulls, raised, though
    the gate runs regardless of the primary test's outcome.
    """
    collapse = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, FLOOR * 0.5)
    report = _gate(_roster(egg2=collapse), es_full=es_full)
    assert report.verdict is GateVerdict.NOT_APPLICABLE
    assert report.triggering_subset is None
    assert set(report.robustness.values()) == {GateVerdict.NOT_APPLICABLE}
    assert report.weakest_admissible is collapse
    egg_axis = next(a for a in report.axes if a.axis is Axis.EGG_IDENTITY)
    assert egg_axis.status is AxisStatus.NOT_APPLICABLE
    assert egg_axis.min_es_without == FLOOR * 0.5
    assert not egg_axis.clears_floor
    attenuations = {row.attenuation is None for row in egg_axis.rows}
    assert attenuations == {es_full <= 0.0}
    # 0.5 floors left of 0.9 is over a third; at or under zero R_s is undefined, and so is this.
    assert egg_axis.keeps_cut is (True if es_full > 0.0 else None)


def test_an_effect_exactly_at_the_floor_can_trigger() -> None:
    """Oracle: "A trigger requires ES_full ≥ floor": the boundary is inclusive. The removal
    leaves a tenth of an effect of one floor."""
    collapse = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, FLOOR * 0.1)
    at_floor = _gate(_roster(egg2=collapse), es_full=FLOOR)
    assert at_floor.verdict is GateVerdict.TRIGGERED
    egg_axis = next(a for a in at_floor.axes if a.axis is Axis.EGG_IDENTITY)
    assert egg_axis.status is AxisStatus.TRIGGERED, "the axis reads the boundary as the verdict"
    below = math.nextafter(FLOOR, 0.0)
    assert _gate(_roster(egg2=collapse), es_full=below).verdict is GateVerdict.NOT_APPLICABLE


def test_the_floor_s_reading_is_still_reported_at_its_own_boundary() -> None:
    """Oracle: §6.8.6's Reporting, "whether it clears the §9.2 floor" beside the rule's reading.
    At the floor clears it; one ulp under does not. Neither decides: both are over a third of an
    effect of 1.5 floors."""
    full = FLOOR * 1.5
    for es_without, clears in ((FLOOR, True), (math.nextafter(FLOOR, 0.0), False)):
        at = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, es_without)
        report = _gate(_roster(full, egg2=at), es_full=full)
        egg_axis = _axis(report, Axis.EGG_IDENTITY)
        assert report.verdict is GateVerdict.SURVIVED
        assert egg_axis.clears_floor is clears
        assert egg_axis.keeps_cut is True


def test_an_axis_no_subset_of_which_can_trigger_is_not_reported_as_survived() -> None:
    """Oracle: §6.8.6 and §4.3 item 2, "non-triggering by construction, not as having survived"
    (the ``controls/`` round, chunk 3, lens 1, K3). Two eggs at N < 10 each hold over 10 %."""
    wide = {
        "egg1": _subset(SubsetFamily.SINGLE_EGG, "egg-1", 0.125, FULL),
        "egg2": _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.125, FULL),
    }
    report = _gate(_roster(**wide))
    by_axis = {a.axis: a for a in report.axes}
    assert by_axis[Axis.EGG_IDENTITY].status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
    assert by_axis[Axis.NETWORK_COMPOSITION].status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
    assert by_axis[Axis.TEMPORAL].status is AxisStatus.SURVIVED
    assert report.verdict is GateVerdict.SURVIVED, "the year and sliver axes could still trigger"


def test_a_gate_with_nothing_that_could_trigger_has_no_verdict() -> None:
    """Oracle: as above. Every subset over the cap read ``survived``, Outcome-6-eligible."""
    over = {
        "egg1": _subset(SubsetFamily.SINGLE_EGG, "egg-1", 0.2, 0.0),
        "egg2": _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.2, 0.0),
        "year1": _subset(SubsetFamily.CALENDAR_YEAR, "year-2003", 0.5, 0.0),
        "year2": _subset(SubsetFamily.CALENDAR_YEAR, "year-2004", 0.5, 0.0),
        "sliver": _subset(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.2, 0.0),
    }
    report = _gate(_roster(**over))
    assert report.verdict is GateVerdict.NOT_APPLICABLE
    assert report.weakest_admissible is None


def test_each_axis_reports_every_subset_its_minimum_and_the_floor() -> None:
    """Oracle: §6.8.6's Reporting paragraph, per axis."""
    report = _gate(_roster())
    temporal = next(a for a in report.axes if a.axis is Axis.TEMPORAL)
    assert {row.subset.name for row in temporal.rows} == {
        "year-2003",
        "year-2004",
        "leverage-decile",
    }
    assert temporal.min_es_without == FULL * 0.92, "the year: the decile cannot trigger"
    assert temporal.keeps_cut is True
    assert temporal.clears_floor is True
    assert temporal.min_es_without_all_subsets == FULL * 0.5
    flags = {row.subset.name: row.admissible for row in temporal.rows}
    assert flags == {"year-2003": True, "year-2004": True, "leverage-decile": False}
    row = next(r for r in temporal.rows if r.subset.name == "year-2003")
    assert row.attenuation == pytest.approx(0.92)
    assert [a.axis for a in report.axes] == list(Axis)


def test_the_verdicts_are_the_outcome_map_s() -> None:
    """Oracle: ``supervised.outcome.GenuinenessGate``, which §7.7's map reads. A not-applicable
    gate must not become a trigger on its way there."""
    assert {v.name: v.value for v in GateVerdict} == {g.name: g.value for g in GenuinenessGate}
    assert GenuinenessGate(GateVerdict.NOT_APPLICABLE.value) is GenuinenessGate.NOT_APPLICABLE
    assert GenuinenessGate(GateVerdict.TRIGGERED.value) is GenuinenessGate.TRIGGERED


class TestIntegritySubsets:
    def test_the_tertiles_partition_the_windows_worst_first(self) -> None:
        """Oracle: a composite in window order, each metric the same ranking."""
        metrics = np.tile(np.arange(450.0)[:, None], (1, 3))
        tertiles, sliver = integrity_subsets(metrics)
        assert [t.size for t in tertiles] == [150, 150, 150]
        assert tertiles[0].tolist() == list(range(449, 299, -1))
        assert sorted(np.concatenate(tertiles).tolist()) == list(range(450))
        assert sliver.tolist() == list(range(449, 434, -1)), "the worst tenth of the worst third"

    def test_the_composite_is_the_mean_of_the_ranks(self) -> None:
        """Oracle: worked by hand. Window 0 ranks 4, 1, 1 (mean 2), window 1 ranks 1, 4, 4 (3),
        window 2 ranks 2, 2, 3 (7/3), window 3 ranks 3, 3, 2 (8/3): a mean of raw values would
        put window 0 first, on its one large metric. The worst tertile is two windows, and a tenth
        of it rounds down to none: the sliver is empty (the owner's decision of 2026-12-08, item
        21 (a); ``max(1, round(0.2))`` kept window 1 until then)."""
        metrics = np.array([[100.0, 0.0, 0.0], [0.0, 3.0, 3.0], [1.0, 1.0, 2.0], [2.0, 2.0, 1.0]])
        tertiles, sliver = integrity_subsets(metrics)
        assert np.concatenate(tertiles).tolist() == [1, 3, 2, 0]
        assert sliver.tolist() == []

    def test_a_clean_archive_has_no_sliver(self) -> None:
        """Oracle: §6.8.6, amendment 2026-10-30 (ninth entry). Every window ties, so none is
        atypical. The sliver was the first windows, and could route to Outcome 7."""
        tertiles, sliver = integrity_subsets(np.zeros((450, 3)))
        assert sliver.size == 0
        assert [t.size for t in tertiles] == [150, 150, 150]

    def test_the_tied_mass_does_not_pad_the_sliver(self) -> None:
        """Oracle: the same rule, on the shape §6.9.4 calls near-zero in most windows. Nine
        damaged windows beside 441 clean ones are the sliver, and no clean window joins them."""
        metrics = np.zeros((450, 3))
        damaged = [200, 201, 300, 301, 400, 401, 410, 420, 430]
        metrics[damaged, 0] = np.arange(1.0, 10.0)
        _, sliver = integrity_subsets(metrics)
        assert sliver.tolist() == damaged[::-1]

    def test_the_sliver_does_not_depend_on_the_window_order(self) -> None:
        """Oracle: the rule. With the tied mass out, a permutation of the windows permutes the
        sliver and nothing else; on the padded sliver it chose other windows."""
        metrics = np.zeros((450, 3))
        metrics[:9, 1] = np.arange(1.0, 10.0)
        order = np.random.default_rng(0).permutation(450)
        _, sliver = integrity_subsets(metrics)
        _, shuffled = integrity_subsets(metrics[order])
        assert sorted(order[shuffled].tolist()) == sorted(sliver.tolist())

    def test_with_no_ties_the_sliver_is_the_worst_tenth(self) -> None:
        """Oracle: the registered 15 of 450. The rule moves nothing where nothing ties, so the
        recorded measurement stands (``docs/phase6_diagnostics.md`` 2026-10-30)."""
        metrics = np.random.default_rng(1).random((450, 3))
        tertiles, sliver = integrity_subsets(metrics)
        assert sliver.tolist() == tertiles[0][:15].tolist()

    @pytest.mark.parametrize(
        ("windows", "tertile"), [(450, 150), (465, 155), (467, 156), (468, 156)]
    )
    def test_the_sliver_is_the_floor_of_a_tenth_of_the_tertile(
        self, windows: int, tertile: int
    ) -> None:
        """Oracle: §6.8.6 as the owner decided on 2026-12-08 (item 21 (a), amendment 2026-12-08,
        thirtieth entry): "The sliver is ⌊tertile/10⌋ windows: 15 at every size from 450 to 468
        windows, so 'at most 15' holds." The tertiles are ``np.array_split``'s, 150, 155 and 156
        windows worst first; Python's ``round`` gave 16 at 155.5 and 15.6, past "at most 15"."""
        metrics = np.random.default_rng(windows).random((windows, 3))
        tertiles, sliver = integrity_subsets(metrics)
        assert tertiles[0].size == tertile
        assert sliver.tolist() == tertiles[0][:15].tolist()

    @pytest.mark.parametrize(("windows", "kept"), [(27, 0), (28, 1), (57, 1), (58, 2)])
    def test_below_a_ten_window_tertile_the_sliver_is_empty(self, windows: int, kept: int) -> None:
        """Oracle: the same rule, ⌊tertile/10⌋, on ``np.array_split``'s tertiles: 27 windows give
        a worst tertile of 9, which keeps none; 28 and 57 one of 10 and 19, which keep one; 58 one
        of 20, which keeps two. ``max(1, …)`` kept one below ten until 2026-12-08."""
        metrics = np.tile(np.arange(float(windows))[:, None], (1, 3))
        tertiles, sliver = integrity_subsets(metrics)
        assert sliver.size == kept == tertiles[0].size // 10

    def test_a_tie_among_atypical_windows_keeps_their_order(self) -> None:
        """Oracle: §6.8.6, "windows tied on the composite keeping their order". Twenty windows
        tied above the rest are all atypical: the rule's order picks 15 of them."""
        metrics = np.zeros((450, 3))
        metrics[:, 0] = np.arange(450.0)
        metrics[100:120] = 1000.0
        _, sliver = integrity_subsets(metrics)
        assert sliver.tolist() == list(range(100, 115))

    @pytest.mark.parametrize("shape", [(30, 2), (30,), (2, 3)])
    def test_a_wrong_shape_is_refused(self, shape: tuple[int, ...]) -> None:
        with pytest.raises(ValueError):
            integrity_subsets(np.zeros(shape))

    def test_a_non_finite_metric_is_refused(self) -> None:
        metrics = np.zeros((30, 3))
        metrics[4, 1] = math.nan
        with pytest.raises(ValueError):
            integrity_subsets(metrics)


class TestTheSliverSize:
    def test_three_windows_are_enough(self) -> None:
        """Oracle: the bound it states, three windows for three tertiles."""
        tertiles, _ = integrity_subsets(np.arange(9.0).reshape(3, 3))
        assert [t.size for t in tertiles] == [1, 1, 1]

    def test_a_tenth_of_the_worst_tertile_not_of_another(self) -> None:
        """Oracle: §6.8.6, "its worst tenth", ⌊tertile/10⌋ (the owner's decision of 2026-12-08,
        item 21 (a)). 58 windows split 20, 19, 19, so a tenth of the worst is 2 and of the others
        1. *(43 windows, 15, 14, 14, until then: rounded to nearest, 2 against 1; rounded down
        both are 1, so the case no longer told the tertiles apart.)*"""
        _, sliver = integrity_subsets(np.random.default_rng(3).random((58, 3)))
        assert sliver.size == 2

    def test_a_window_tied_with_the_tertile_s_last_is_out_though_above_the_next(self) -> None:
        """Oracle: amendment 2026-10-30, ninth entry: tied with the flagged tertile's
        least-atypical window, not with the next tertile's. Nine damaged windows, then 150 tied
        at one level that straddle the tertile's edge, then the rest clean."""
        metrics = np.zeros((450, 3))
        metrics[:9, 0] = np.arange(10.0, 19.0)
        metrics[9:159, 0] = 1.0
        _, sliver = integrity_subsets(metrics)
        assert sorted(sliver.tolist()) == list(range(9))


class TestAnEmptySliver:
    """Oracle: §6.8.6, "an axis with no admissible subset is reported as non-triggering by
    construction" (amendment 2026-10-30, ninth entry)."""

    def _sliver(self, es_without: float) -> SubsetResult:
        return _subset(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.0, es_without)

    def test_it_is_not_admissible(self) -> None:
        assert not self._sliver(FULL).is_admissible()

    def test_it_cannot_trigger(self) -> None:
        report = _gate(_roster(sliver=self._sliver(FLOOR * 0.5)))
        assert report.verdict is GateVerdict.SURVIVED
        assert report.triggering_subset is None

    def test_its_axis_is_non_triggering_by_construction_not_survived(self) -> None:
        report = _gate(_roster(sliver=self._sliver(FULL)))
        axis = next(a for a in report.axes if a.axis is Axis.INSTRUMENTAL)
        assert axis.status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
        assert axis.min_es_without is None
        assert axis.keeps_cut is None
        assert axis.clears_floor is None
        assert axis.min_es_without_all_subsets is not None


class TestTheAxisMinimum:
    """Oracle: §6.8.6's Reporting paragraph, amendment 2026-10-30 (ninth entry): the minimum reads
    the admissible subsets, and the minimum over all of them is reported beside it."""

    def _temporal(self, *, decile: float, cap: float = ADMISSIBLE_SHARE) -> tuple[Any, Any]:
        roster = _roster(
            decile=_subset(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", 0.10, decile)
        )
        report = _gate(roster, share_cap=cap)
        return report, next(a for a in report.axes if a.axis is Axis.TEMPORAL)

    def test_a_subset_that_cannot_trigger_does_not_set_it(self) -> None:
        """A decile below the floor made a surviving axis read as not clearing it."""
        report, axis = self._temporal(decile=FLOOR * 0.1)
        assert report.verdict is GateVerdict.SURVIVED
        assert axis.status is AxisStatus.SURVIVED
        assert axis.keeps_cut is True
        assert axis.clears_floor is True
        assert axis.min_es_without >= FLOOR
        assert axis.min_es_without_all_subsets == FLOOR * 0.1

    def test_status_and_the_cut_s_reading_agree_on_every_axis(self) -> None:
        """An effect of 10 floors with one egg's removal leaving 2: the egg axis triggers and
        clears the floor, so only the cut's reading can agree with every status."""
        full = FLOOR * 10.0
        collapse = _subset(SubsetFamily.SINGLE_EGG, "egg-2", 0.04, FLOOR * 2.0)
        report = _gate(_roster(full, egg2=collapse), es_full=full)
        statuses = {axis.axis: axis.status for axis in report.axes}
        assert statuses[Axis.EGG_IDENTITY] is AxisStatus.TRIGGERED
        assert statuses[Axis.TEMPORAL] is statuses[Axis.INSTRUMENTAL] is AxisStatus.SURVIVED
        for axis in report.axes:
            if axis.status is AxisStatus.SURVIVED:
                assert axis.keeps_cut is True
            if axis.status is AxisStatus.TRIGGERED:
                assert axis.keeps_cut is False

    def test_the_axes_read_the_verdict_s_cap(self) -> None:
        """A cap below every share left the verdict `not_applicable` beside axes reading
        `survived`, with their flags True: the axes read the default."""
        report = _gate(_roster(), share_cap=0.001)
        assert report.verdict is GateVerdict.NOT_APPLICABLE
        for axis in report.axes:
            assert axis.status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
            assert not any(row.admissible for row in axis.rows)


class TestLeverageDecile:
    @pytest.mark.parametrize("bad", [math.nan, math.inf])
    @pytest.mark.parametrize("arm", ["events", "baselines"])
    def test_a_non_finite_feature_is_refused(self, arm: str, bad: float) -> None:
        """Oracle: the sibling builder refuses it. NaN removal ranks in argsort's last place."""
        windows = {"events": np.ones((30, 4)), "baselines": np.ones((30, 4))}
        windows[arm][2, 1] = bad
        with pytest.raises(ValueError):
            leverage_decile(windows["events"], windows["baselines"])

    def test_it_is_the_exact_change_on_removing_a_window(self) -> None:
        """Oracle: ``unbiased_mmd_squared_from_grams`` on the set with each window removed."""
        rng = np.random.default_rng(0)
        x, y = rng.normal(0.2, 1.0, (40, 5)), rng.normal(0.0, 1.0, (200, 5))

        def es(events: npt.NDArray[np.float64]) -> float:
            return float(unbiased_mmd_squared_from_grams(events @ events.T, y @ y.T, events @ y.T))

        change = np.array([es(x) - es(np.delete(x, i, axis=0)) for i in range(40)])
        assert leverage_decile(x, y).tolist() == np.argsort(-change)[:4].tolist()

    def test_too_few_windows_are_refused(self) -> None:
        with pytest.raises(ValueError):
            leverage_decile(np.zeros((2, 5)), np.zeros((10, 5)))
        with pytest.raises(ValueError):
            leverage_decile(np.zeros((10, 5)), np.zeros((1, 5)))

    def test_the_smallest_set_it_reads_has_a_decile_of_one(self) -> None:
        """Oracle: the bounds it states, 3 event windows and 2 baselines; a decile is at least one
        window, though a tenth of 3 rounds to none."""
        rng = np.random.default_rng(1)
        assert leverage_decile(rng.normal(size=(3, 4)), rng.normal(size=(2, 4))).size == 1

    @pytest.mark.parametrize("seed", range(6))
    def test_the_ranking_is_exact_where_every_term_competes(self, seed: int) -> None:
        """Oracle: the exact change, as above, on 60 windows, so the decile is 6 and a tenth that
        rounded otherwise would show. Baselines far from the origin give the cross term weight
        beside the within term, so a mis-weighted term reorders the windows."""
        rng = np.random.default_rng(seed)
        x = rng.normal(0.5, 1.0, (60, 4)) * rng.uniform(0.5, 2.0, (60, 1))
        y = rng.normal(1.0, 1.0, (80, 4))

        def es(events: npt.NDArray[np.float64]) -> float:
            return float(unbiased_mmd_squared_from_grams(events @ events.T, y @ y.T, events @ y.T))

        change = np.array([es(x) - es(np.delete(x, i, axis=0)) for i in range(60)])
        assert leverage_decile(x, y).tolist() == np.argsort(-change)[:6].tolist()


def test_the_admissibility_cap_is_the_ten_percent_the_spec_names() -> None:
    """The boundary test reads the cap symbolically, so it leaves the value free.

    ``test_admissibility_is_measured_at_the_boundary_not_assumed`` builds both of its
    fixtures out of ``ADMISSIBLE_SHARE`` itself, so the constant can be moved anywhere
    and that test still passes — the boundary travels with it. §6.8.6 fixes the number
    and states its reason: the cap is the **decile** boundary, which is why it is one
    tenth and not, say, one eighth. A decile that is not 10 % is not a decile, so the
    reason and the literal move together.
    """
    assert ADMISSIBLE_SHARE == 0.10
    assert ADMISSIBLE_SHARE == pytest.approx(1.0 / 10.0), "the cap is the decile boundary"


class TestTheCapsDisclosure:
    """``excluded_by_share_cap``: the subsets the 10% cap keeps from triggering, disclosed (the
    owner's decision of 2026-12-03). Oracle: §6.8.6's admissibility by hand — a single egg, a
    calendar year or the sliver may trigger only at a share of at most 10% — on rows typed here,
    one of each kind on either side of the cap and at it."""

    ROWS = (
        SubsetResult(SubsetFamily.SINGLE_EGG, "egg-1", 1.0 / 3.0, 0.0),
        SubsetResult(SubsetFamily.SINGLE_EGG, "egg-2", 0.10, 0.0),
        SubsetResult(SubsetFamily.CALENDAR_YEAR, "year-2011", 47 / 464, 0.0),
        SubsetResult(SubsetFamily.CALENDAR_YEAR, "year-2012", 34 / 464, 0.0),
        SubsetResult(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", 0.0, 0.0),
        SubsetResult(SubsetFamily.COUNT_TERTILE, "count-tertile-1", 1.0 / 3.0, 0.0),
        SubsetResult(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", 0.2, 0.0),
    )

    def test_it_lists_the_triggering_families_over_the_cap_in_order(self) -> None:
        from gcpsig.controls.genuineness import excluded_by_share_cap

        names = [s.name for s in excluded_by_share_cap(self.ROWS)]
        assert names == ["egg-1", "year-2011"]

    def test_it_is_the_complement_of_admissibility_within_the_triggering_families(self) -> None:
        """Every triggering row with evidence is either admissible or listed, never both."""
        from gcpsig.controls.genuineness import TRIGGERING_FAMILIES, excluded_by_share_cap

        listed = set(excluded_by_share_cap(self.ROWS))
        for row in self.ROWS:
            if row.family in TRIGGERING_FAMILIES and row.event_window_share > 0.0:
                assert row.is_admissible() != (row in listed), row.name

    def test_it_reads_the_cap_it_is_given(self) -> None:
        from gcpsig.controls.genuineness import excluded_by_share_cap

        names = [s.name for s in excluded_by_share_cap(self.ROWS, share_cap=0.05)]
        assert names == ["egg-1", "egg-2", "year-2011", "year-2012"]
