"""Tests for §6.8.6's two-sided positive control.

Two-sidedness is the whole assertion: a gate that never triggers passes the survive half
trivially, one that always triggers passes the trigger half trivially. Only the pair shows
discrimination. The sharpest check is not that the concentrated arm triggers, but that it
triggers on **the egg that actually carries the anomaly**.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from gcpsig.controls import genuineness_control
from gcpsig.controls.genuineness import (
    Axis,
    AxisStatus,
    GateVerdict,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
)
from gcpsig.controls.genuineness_control import (
    CARRIER_EGG,
    PROVISIONAL_C,
    TwoSidedControlResult,
    build_injected_archive,
    effect_size,
    egg_name,
    run_gate_on_archive,
    two_sided_control,
)
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, stack_window_features


def test_uniform_arm_is_distributed_across_eggs() -> None:
    """No single egg carries the uniform injection — the premise of the survive half."""
    archive = build_injected_archive(concentrated=False, n_windows=8, n_seconds=30, n_eggs=6)
    assert archive.carrier_egg is None
    eggs = np.arange(6, dtype=np.int64)
    full = effect_size(archive)
    for egg in range(6):
        assert effect_size(archive, keep_eggs=eggs[eggs != egg]) > 0.3 * full


def test_concentrated_arm_is_carried_by_one_egg() -> None:
    """Removing the carrier collapses it; removing another egg does not."""
    archive = build_injected_archive(concentrated=True, n_windows=12, n_seconds=30, n_eggs=8)
    assert archive.carrier_egg == CARRIER_EGG
    eggs = np.arange(8, dtype=np.int64)
    full = effect_size(archive)
    assert effect_size(archive, keep_eggs=eggs[eggs != CARRIER_EGG]) < 0.5 * full
    assert effect_size(archive, keep_eggs=eggs[eggs != 5]) > 0.5 * full


def test_a_correlated_pair_is_invisible_to_the_aggregate() -> None:
    """Pins the measured finding that forced the construction away from generator (ii).

    A pair contributes ~2rho/N to the aggregate's variance, so the network average is
    structurally blind to it — which is the study's own aggregate-blindness thesis, and the
    reason the spec's "subset-concentrated generator-(ii)" cannot exercise this gate.
    """
    from gcpsig.controls.genuineness_control import InjectedArchive
    from gcpsig.controls.synthetic import BinomialNullGenerator, InterEggCorrelationGenerator

    rng = np.random.default_rng(3)
    null, corr = BinomialNullGenerator(), InterEggCorrelationGenerator(rho=0.95)
    ev, bl = [], []
    for _ in range(12):
        bl.append(np.asarray(null.generate(30, 8, seed=int(rng.integers(1 << 30))), dtype=float))
        pair = np.asarray(corr.generate(30, 2, seed=int(rng.integers(1 << 30))), dtype=float)
        rest = np.asarray(null.generate(30, 6, seed=int(rng.integers(1 << 30))), dtype=float)
        ev.append(np.hstack([pair, rest]))
    years = np.zeros(12, dtype=np.int64)
    archive = InjectedArchive(np.stack(ev), np.stack(bl), years, None, np.zeros((12, 3)))
    uniform = build_injected_archive(concentrated=False, n_windows=12, n_seconds=30, n_eggs=8)
    assert abs(effect_size(archive)) < 0.05 * effect_size(uniform)


@pytest.mark.slow
def test_a_clean_archive_s_instrumental_axis_cannot_trigger() -> None:
    """Oracle: §6.8.6, amendment 2026-10-30 (ninth entry), through the path that runs the gate.

    With every metric tied the sliver holds no window, so its row is present and inadmissible and
    the axis reads as non-triggering by construction. It read as survived on the first windows.
    """
    archive = build_injected_archive(concentrated=False, n_eggs=12, seed=3)
    clean = replace(archive, integrity=np.zeros_like(archive.integrity))
    report = run_gate_on_archive(clean, es_floor=1.0e-6)
    instrumental = next(a for a in report.axes if a.axis is Axis.INSTRUMENTAL)
    assert instrumental.status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
    sliver = next(s for s in report.subsets if s.family is SubsetFamily.INTEGRITY_SLIVER)
    assert sliver.event_window_share == 0.0
    assert sliver.es_without == report.es_full, "nothing was removed"
    eggs = [s for s in report.subsets if s.family is SubsetFamily.SINGLE_EGG]
    assert {s.event_window_share for s in eggs} == {1.0 / 12}, "§6.8.6: each egg's 1/N"


def test_the_feature_is_the_headline_construction() -> None:
    """Oracle: §5.1 and Appendix A, τ_s* = 3 s at L = 5: the gate's ES is the headline's."""
    assert genuineness_control.CONTROL_TAU == SUBPATH_TAU_HEADLINE
    assert genuineness_control.CONTROL_DEPTH == 5


def test_the_network_aggregate_is_the_floor_s_path() -> None:
    """Oracle: the bridge the floor's baselines take, ``Window.network_z_series`` through
    ``stack_window_features``, on the same trial sums. The control aggregates its eggs itself
    (``_network_z``), so a change to that path would not have reached it (the ``controls/`` round,
    chunk 3, lens 8, L7)."""
    archive = build_injected_archive(concentrated=True)
    eggs = np.arange(archive.events.shape[2], dtype=np.int64)
    windows = _windows_from_trial_sums(np.transpose(archive.events, (1, 0, 2)))
    np.testing.assert_allclose(
        genuineness_control._features(archive.events, eggs=eggs),
        stack_window_features(windows, tau=SUBPATH_TAU_HEADLINE, depth=5),
        rtol=1e-12,
        atol=0,
    )


def test_one_calendar_year_is_enough() -> None:
    archive = build_injected_archive(concentrated=False, n_years=1)
    assert set(archive.years.tolist()) == {0}


@pytest.mark.parametrize(
    ("other", "held"),
    [
        pytest.param(1.0, True, id="exactly a third left"),
        pytest.param(math.nextafter(1.0, 0.0), False, id="one ulp under a third"),
    ],
)
def test_another_egg_leaving_exactly_a_third_does_not_stop_the_carrier_holding(
    other: float, held: bool
) -> None:
    """Oracle: §6.8.6, "no other egg's removal leaving less than a third": a third is not less.
    A third of 3.0 is 1.0, exactly in float64. Both are over the floor of 0.5, which the reading
    before amendment 2026-11-19 (second entry) held them to."""
    eggs = [egg_name(i) for i in range(12)]
    years = ["year-0", "year-1"]
    subsets = [
        *(SubsetResult(SubsetFamily.COUNT_TERTILE, f"c{i}", 0.33, 2.5) for i in range(3)),
        SubsetResult(SubsetFamily.SINGLE_EGG, egg_name(CARRIER_EGG), 1 / 12, 0.6),
        SubsetResult(SubsetFamily.SINGLE_EGG, eggs[1], 1 / 12, other),
        *(SubsetResult(SubsetFamily.SINGLE_EGG, e, 1 / 12, 2.5) for e in eggs[2:]),
        *(SubsetResult(SubsetFamily.CALENDAR_YEAR, y, 0.5, 2.5) for y in years),
        SubsetResult(SubsetFamily.LEVERAGE_DECILE, "decile", 0.1, 2.5),
        *(SubsetResult(SubsetFamily.INTEGRITY_TERTILE, f"i{i}", 0.33, 2.5) for i in range(3)),
        SubsetResult(SubsetFamily.INTEGRITY_SLIVER, "sliver", 0.033, 2.5),
    ]
    report = genuineness_gate(tuple(subsets), es_full=3.0, es_floor=0.5, eggs=eggs, years=years)
    assert report.triggering_subset is not None
    assert report.triggering_subset.name == egg_name(CARRIER_EGG)
    assert genuineness_control.carrier_triggered(report) is held


def test_years_cover_every_window_however_they_divide() -> None:
    """Oracle: arithmetic. 14 windows in 4 years left 2 in no year, so no leave-out read them."""
    archive = build_injected_archive(concentrated=False, n_windows=14, n_years=4)
    assert archive.years.size == 14
    assert np.unique(archive.years).tolist() == [0, 1, 2, 3]
    assert np.bincount(archive.years).min() >= 3


def test_no_years_are_refused() -> None:
    with pytest.raises(ValueError):
        build_injected_archive(concentrated=False, n_years=0)


def test_the_egg_axis_needs_at_least_ten_eggs_to_be_admissible() -> None:
    """A property of the gate worth knowing: with N < 10 eggs, LOEO can never trigger.

    A single egg holds 1/N of the evidence, so at N = 8 it is 12.5 % — above the 10 %
    admissibility cap — and the egg axis is diagnostic-only however concentrated the effect
    is. Found while sizing this control's fixture, which failed for exactly this reason.
    """
    result = two_sided_control(n_windows=16, n_seconds=45, n_eggs=8)
    assert result.concentrated.verdict is not GateVerdict.TRIGGERED
    egg_axis = next(a for a in result.concentrated.axes if a.axis is Axis.EGG_IDENTITY)
    assert egg_axis.status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION, (
        "§6.8.6: reported as non-triggering by construction rather than as having survived"
    )
    assert not result.discriminates, "N=8 puts one egg above the cap"
    # The 15% robustness read reveals what the 10% cap suppresses.
    assert result.concentrated.robustness[0.15] is GateVerdict.TRIGGERED


@pytest.mark.slow
def test_the_gate_discriminates_two_sided() -> None:
    """THE CONTROL: uniform must survive AND concentrated must trigger, on its carrier."""
    result = two_sided_control(n_windows=16, n_seconds=45, n_eggs=12)
    assert result.uniform.verdict is GateVerdict.SURVIVED
    assert result.concentrated.verdict is GateVerdict.TRIGGERED
    trigger = result.concentrated.triggering_subset
    assert trigger is not None
    assert trigger.axis is Axis.EGG_IDENTITY
    assert trigger.name == f"egg-{CARRIER_EGG}", "must trigger on the CARRIER, not any subset"
    assert result.discriminates


@pytest.mark.slow
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_an_archive_with_no_anomaly_does_not_discriminate(seed: int) -> None:
    """Oracle: §6.8.6's trigger half needs an anomaly. With no shift on the carrier this passed:
    every egg's leave-out sat below a floor the full effect never reached (the ``controls/``
    round, chunk 3, lens 1, K4: 14 of 30 seeds)."""
    result = two_sided_control(
        n_windows=16, n_seconds=45, n_eggs=12, concentrated_delta_sigma=0.0, seed=seed
    )
    assert result.concentrated.verdict is GateVerdict.NOT_APPLICABLE
    assert not result.discriminates


def _report(
    *eggs: tuple[str, float], sliver: float = 1.0, year: float = 1.0, floor: float = 0.5
) -> GenuinenessReport:
    """A gate read of an effect of 1 over ``eggs``' effects, every other subset at ``year`` or
    ``sliver``. A removal carries the effect when it leaves under a third."""
    roster = [
        *(SubsetResult(SubsetFamily.COUNT_TERTILE, f"c{i}", 0.33, 1.0) for i in range(3)),
        *(SubsetResult(SubsetFamily.SINGLE_EGG, name, 0.05, es) for name, es in eggs),
        SubsetResult(SubsetFamily.CALENDAR_YEAR, "year-0", 0.05, year),
        SubsetResult(SubsetFamily.LEVERAGE_DECILE, "decile", 0.1, 1.0),
        *(SubsetResult(SubsetFamily.INTEGRITY_TERTILE, f"i{i}", 0.33, 1.0) for i in range(3)),
        SubsetResult(SubsetFamily.INTEGRITY_SLIVER, "sliver", 0.03, sliver),
    ]
    return genuineness_gate(
        tuple(roster),
        es_full=1.0,
        es_floor=floor,
        eggs=[name for name, _ in eggs],
        years=["year-0"],
    )


class TestDiscriminates:
    """Oracle: §6.8.6's sentence, conjunct by conjunct, on hand-built gate reads."""

    SURVIVES = _report((egg_name(0), 1.0), (egg_name(1), 1.0))

    def test_the_two_halves_hold(self) -> None:
        carrier = _report((egg_name(0), 0.1), (egg_name(1), 1.0))
        assert TwoSidedControlResult(self.SURVIVES, carrier).discriminates

    def test_the_uniform_arm_must_survive(self) -> None:
        carrier = _report((egg_name(0), 0.1), (egg_name(1), 1.0))
        assert not TwoSidedControlResult(carrier, carrier).discriminates

    def test_the_carrier_arm_must_trigger(self) -> None:
        assert not TwoSidedControlResult(self.SURVIVES, self.SURVIVES).discriminates

    def test_another_egg_is_not_the_carrier(self) -> None:
        wrong = _report((egg_name(0), 1.0), (egg_name(1), 0.1))
        assert wrong.verdict is GateVerdict.TRIGGERED
        assert not TwoSidedControlResult(self.SURVIVES, wrong).discriminates

    def test_a_trigger_off_the_egg_axis_is_not_the_carrier(self) -> None:
        """The sliver falling lowest: "*that egg* rather than merely some admissible subset"."""
        wrong = _report((egg_name(0), 0.3), (egg_name(1), 1.0), sliver=0.1)
        assert wrong.triggering_subset is not None
        assert wrong.triggering_subset.family is SubsetFamily.INTEGRITY_SLIVER
        assert not TwoSidedControlResult(self.SURVIVES, wrong).discriminates

    def test_a_second_egg_leaving_under_a_third_fails_it(self) -> None:
        """The carrier is the lowest, yet the effect is not one egg's."""
        two = _report((egg_name(0), 0.1), (egg_name(1), 0.3))
        assert two.triggering_subset is not None
        assert two.triggering_subset.name == egg_name(CARRIER_EGG)
        assert not TwoSidedControlResult(self.SURVIVES, two).discriminates

    def test_a_second_egg_under_the_floor_and_over_a_third_does_not_fail_it(self) -> None:
        """Oracle: §6.8.6 as amended 2026-11-19, second entry. 0.4 left is under the floor of 0.5,
        which failed it before, and over a third of an effect of 1."""
        two = _report((egg_name(0), 0.1), (egg_name(1), 0.4))
        assert TwoSidedControlResult(self.SURVIVES, two).discriminates

    def test_a_second_egg_over_the_floor_and_under_a_third_fails_it(self) -> None:
        """The other side: 0.25 left clears a floor of 0.2, which passed it before, and is under
        a third."""
        survives = _report((egg_name(0), 1.0), (egg_name(1), 1.0), floor=0.2)
        two = _report((egg_name(0), 0.1), (egg_name(1), 0.25), floor=0.2)
        assert two.triggering_subset is not None
        assert two.triggering_subset.name == egg_name(CARRIER_EGG)
        assert not TwoSidedControlResult(survives, two).discriminates


def test_the_gate_reads_the_c_it_is_given() -> None:
    """Oracle: ``effect_size`` at that c. §6.8.6 reads the locked c, and the control ran at 1.0
    with no way to pass another (the ``controls/`` round, chunk 3, lens 1, K4)."""
    archive = build_injected_archive(concentrated=False, n_windows=12, n_seconds=30, n_eggs=6)
    assert PROVISIONAL_C == 0.5
    default = run_gate_on_archive(archive, es_floor=1e-9)
    assert default.es_full == effect_size(archive, c_phi=PROVISIONAL_C)
    other = run_gate_on_archive(archive, es_floor=1e-9, c_phi=1.0)
    assert other.es_full == effect_size(archive, c_phi=1.0)
    assert other.es_full != default.es_full
    # The leave-outs too, or the gate compares them across two c (lens 8 pass B, L4).
    by_name = {s.name: s for s in other.subsets}
    keep_eggs = np.arange(1, 6, dtype=np.int64)
    assert by_name[egg_name(0)].es_without == effect_size(archive, keep_eggs=keep_eggs, c_phi=1.0)
    keep_windows = np.ones(12, dtype=bool)
    keep_windows[:4] = False
    assert by_name["count-tertile-1"].es_without == effect_size(
        archive, keep_windows=keep_windows, c_phi=1.0
    )


def test_the_sliver_is_the_worst_integrity_tenth_of_the_flagged_tertile() -> None:
    """Oracle: §6.8.6, a tenth of a third of the windows, read through the assembled gate."""
    archive = build_injected_archive(concentrated=False, n_windows=30, n_seconds=30, n_eggs=6)
    report = run_gate_on_archive(archive, es_floor=1e-9)
    sliver = next(s for s in report.subsets if s.family is SubsetFamily.INTEGRITY_SLIVER)
    assert sliver.event_window_share == pytest.approx(1 / 30)
    assert sliver.is_admissible()
    # Which windows, not only how many (lens 8 pass B, L4).
    _, flagged = integrity_subsets(archive.integrity)
    keep = np.ones(30, dtype=bool)
    keep[flagged] = False
    assert sliver.es_without == effect_size(archive, keep_windows=keep)


def test_the_tertile_axes_hold_a_third_of_the_windows_and_cannot_trigger() -> None:
    """Axes 1 and 4's tertiles are diagnostic-only, whatever their share.

    §6.8.6 requires all four axes to run, and the gate refuses a report missing one. The
    tertiles are context: a tertile is inadmissible by its family at any share, so it cannot
    trigger the O6/O7 verdict. The instrumental axis's sliver can.

    This pins the share, about 33 %, and the inadmissibility at all three of the caps §6.8.6
    reports. The family rule itself is ``test_genuineness.py``'s. *(This said the ``// 3`` in
    ``run_gate_on_archive`` made them so, and that at ``// 10`` a tertile would be admissible.
    Neither is true since 2026-10-30: the ``controls/`` round, chunk 3, lens 8 pass B, L8.)*
    """
    from gcpsig.controls.genuineness import ADMISSIBLE_SHARE, ROBUSTNESS_SHARES

    n_windows = 12
    archive = build_injected_archive(
        concentrated=False, n_windows=n_windows, n_seconds=30, n_eggs=6
    )
    report = run_gate_on_archive(archive, es_floor=1e-9)

    tertiles = [
        s
        for s in report.subsets
        if s.family in (SubsetFamily.COUNT_TERTILE, SubsetFamily.INTEGRITY_TERTILE)
    ]
    assert {s.axis for s in tertiles} == {Axis.NETWORK_COMPOSITION, Axis.INSTRUMENTAL}
    assert len(tertiles) == 6
    for subset in tertiles:
        assert subset.event_window_share == pytest.approx((n_windows // 3) / n_windows)
        assert subset.event_window_share == pytest.approx(1.0 / 3.0, abs=0.02)
        for cap in (ADMISSIBLE_SHARE, *ROBUSTNESS_SHARES):
            assert not subset.is_admissible(share_cap=cap), (
                f"{subset.name} is admissible at cap {cap}: a diagnostic-only axis "
                "could trigger the §6.8.6 gate"
            )


class TestNetworkZFormula:
    """The §5.1 step-1/2 aggregate, checked against its closed form.

    Every existing test in this file is a *comparison* — this arm's effect size against
    that one's, or a verdict against a threshold — and the whole point of a two-sided
    control is that such comparisons are relative. So the formula underneath them was
    free: the Binomial(200, ½) variance could read 55 instead of 50, and the √n
    Stouffer re-scaling could divide instead of multiply, and every arm would move
    together while every assertion held.

    Both constants come from the null the docstring names, not from a recorded run:
    a 200-trial fair-coin sum has mean 100 and variance 50, and averaging n unit-variance
    z-scores gives variance 1/n, so the aggregate is re-scaled by √n to restore it.
    """

    def test_matches_the_binomial_null_moments_and_stouffer_scaling(self) -> None:
        # Two eggs, two windows. Trial sums chosen so each per-egg z is a round number:
        # (100 + k*sqrt(50) - 100) / sqrt(50) == k.
        root50 = np.sqrt(50.0)
        window = np.array(
            [[100.0 + 2.0 * root50, 100.0 + 4.0 * root50], [100.0 - root50, 100.0 + root50]]
        )
        eggs = np.array([0, 1], dtype=np.int64)
        got = genuineness_control._network_z(window, eggs=eggs)
        # mean(2, 4) = 3, times sqrt(2); mean(-1, 1) = 0.
        np.testing.assert_allclose(got, [3.0 * np.sqrt(2.0), 0.0], rtol=1e-12, atol=1e-15)

    def test_the_aggregate_has_unit_variance_under_the_null(self) -> None:
        """The property the √n is there for, and the reason dividing is not a rescaling."""
        rng = np.random.default_rng(0)
        for n_eggs in (2, 9, 30):
            window = rng.binomial(200, 0.5, size=(20_000, n_eggs)).astype(np.float64)
            z = genuineness_control._network_z(window, eggs=np.arange(n_eggs, dtype=np.int64))
            assert abs(float(z.std()) - 1.0) < 0.05, f"n_eggs={n_eggs}: sd={z.std():.3f}"


class TestLeaveOneOutExcludes:
    def test_the_temporal_axis_drops_the_year_rather_than_keeping_it(self) -> None:
        """`archive.years == year` names the windows removed — inverting it leaves *only* that
        year in.

        The subset machinery is exercised only through the gate's verdict, which
        compares effect sizes; a leave-one-out that kept the excluded year instead of
        dropping it still produces a plausible-looking spread of subset effect sizes,
        and no test read the share back.
        """
        archive = build_injected_archive(concentrated=False, n_windows=12, n_seconds=30, n_eggs=6)
        n_years = len(np.unique(archive.years))
        assert n_years > 1, "the fixture must span more than one year"
        report = two_sided_control(n_windows=12, n_seconds=30, n_eggs=6)
        temporal = [s for s in report.uniform.subsets if s.family is SubsetFamily.CALENDAR_YEAR]
        assert temporal, "the temporal axis must produce subsets"
        # Each year holds a minority of windows, so the *excluded* share is < 1/2.
        for s in temporal:
            assert 0.0 < s.event_window_share < 0.5, (
                f"{s.name}: share {s.event_window_share} — a leave-one-out that kept the "
                "year instead of dropping it would report the complement"
            )
        assert sum(s.event_window_share for s in temporal) == pytest.approx(1.0), (
            "the excluded shares must partition the windows exactly once"
        )


class TestControlConstantsAndGuard:
    """The frozen scale of the control, and the boundary of the guard protecting it.

    `CARRIER_EGG` is referenced symbolically throughout this file — `archive.carrier_egg
    == CARRIER_EGG`, `trigger.name == f"egg-{CARRIER_EGG}"` — which is the right way to
    write those assertions and also means the value itself moves freely with them. The
    other two never appear in a test at all, yet `CONTROL_DEPTH` sets the signature
    truncation the control runs at and `CONTROL_PERMUTATIONS` its null size.
    """

    def test_the_control_scale_is_pinned(self) -> None:
        assert genuineness_control.CARRIER_EGG == 0
        assert genuineness_control.CONTROL_DEPTH == 5, (
            "the headline truncation depth; L = 5 is the pre-registered headline"
        )
        assert genuineness_control.CONTROL_PERMUTATIONS == 50, (
            "deliberately small — this is a discrimination control, not a p-value"
        )

    def test_three_eggs_is_the_smallest_admissible_network(self) -> None:
        """The guard's own reason is that a correlated pair must be a *proper* subset.

        Only the rejected side was covered, so it could tighten to `< 4` and refuse the
        smallest network where the premise holds. Two eggs is the case it exists to
        exclude: a correlated pair would then be the whole network.
        """
        ok = build_injected_archive(concentrated=False, n_windows=4, n_seconds=30, n_eggs=3)
        assert ok.events.shape[-1] == 3
        for bad in (2, 1):
            with pytest.raises(ValueError, match="at least 3 eggs"):
                build_injected_archive(concentrated=False, n_windows=4, n_seconds=30, n_eggs=bad)

    # Left alive knowingly: `1 << 30` in `build_injected_archive`, the width of the per-draw seed
    # space. Every value produces valid independent seeds and nothing observable depends on the
    # range, so no test can separate 2**30 from 2**29 without asserting a recorded draw. Likewise
    # `frozen=True` on the archive, a per-call value object, covered by the project-wide policy in
    # tests/audit/test_frozen_artifacts.py.


def test_the_tertiles_partition_the_windows() -> None:
    """Oracle: three thirds of 12 windows. Each family removes a different slice: the two axes
    were one index slice under two labels (the ``controls/`` round, chunk 3, lens 1, K5)."""
    archive = build_injected_archive(concentrated=False, n_windows=12, n_seconds=240, n_eggs=16)
    report = run_gate_on_archive(archive, es_floor=1e-9)
    for family in (SubsetFamily.COUNT_TERTILE, SubsetFamily.INTEGRITY_TERTILE):
        shares = [s.event_window_share for s in report.subsets if s.family is family]
        assert shares == pytest.approx([1.0 / 3.0] * 3)
    effects = {
        family: [s.es_without for s in report.subsets if s.family is family]
        for family in (SubsetFamily.COUNT_TERTILE, SubsetFamily.INTEGRITY_TERTILE)
    }
    assert effects[SubsetFamily.COUNT_TERTILE] != effects[SubsetFamily.INTEGRITY_TERTILE], (
        "the integrity tertiles read the metrics, not the windows' order"
    )
