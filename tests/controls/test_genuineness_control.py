"""Tests for §6.8.6's two-sided positive control.

Two-sidedness is the whole assertion: a gate that never triggers passes the survive half
trivially, one that always triggers passes the trigger half trivially. Only the pair shows
discrimination. The sharpest check is not that the concentrated arm triggers, but that it
triggers on **the egg that actually carries the anomaly**.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.controls import genuineness_control
from gcpsig.controls.genuineness import Axis, GateVerdict
from gcpsig.controls.genuineness_control import (
    CARRIER_EGG,
    build_injected_archive,
    effect_size,
    two_sided_control,
)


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
    archive = InjectedArchive(np.stack(ev), np.stack(bl), np.zeros(12, dtype=np.int64), None)
    uniform = build_injected_archive(concentrated=False, n_windows=12, n_seconds=30, n_eggs=8)
    assert abs(effect_size(archive)) < 0.05 * effect_size(uniform)


@pytest.mark.slow
def test_the_egg_axis_needs_at_least_ten_eggs_to_be_admissible() -> None:
    """A property of the gate worth knowing: with N < 10 eggs, LOEO can never trigger.

    A single egg holds 1/N of the evidence, so at N = 8 it is 12.5 % — above the 10 %
    admissibility cap — and the egg axis is diagnostic-only however concentrated the effect
    is. Found while sizing this control's fixture, which failed for exactly this reason.
    """
    result = two_sided_control(n_windows=16, n_seconds=45, n_eggs=8)
    assert result.concentrated.verdict is GateVerdict.SURVIVED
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


def test_the_tertile_axes_hold_a_third_of_the_windows_and_cannot_trigger() -> None:
    """Axes 1 and 4 are diagnostic-only, and the ``// 3`` is what makes them so.

    §6.8.6 requires all four axes to run, and the gate refuses a report missing one —
    but the network-composition and instrumental axes are included as *context*:
    ``run_gate_on_archive`` builds them as tertiles precisely so their event-window
    share (~33 %) sits above the 10 % admissibility cap and above both robustness
    reads, making them structurally unable to trigger the O6/O7 verdict.

    Nothing asserted that. The share is a computed quantity written into every
    ``SubsetResult`` the report carries, and a divisor change moves it silently: at
    ``// 10`` the share becomes 0.1, admissible, and a diagnostic axis could decide
    the gate. So this pins the share itself and the inadmissibility it buys, at all
    three of the caps §6.8.6 reports.
    """
    from gcpsig.controls.genuineness import ADMISSIBLE_SHARE, ROBUSTNESS_SHARES
    from gcpsig.controls.genuineness_control import run_gate_on_archive

    n_windows = 12
    archive = build_injected_archive(
        concentrated=False, n_windows=n_windows, n_seconds=30, n_eggs=6
    )
    report = run_gate_on_archive(archive, es_floor=0.5 * effect_size(archive))

    tertiles = [s for s in report.subsets if s.name.endswith("-tertile-1")]
    assert {s.axis for s in tertiles} == {Axis.NETWORK_COMPOSITION, Axis.INSTRUMENTAL}
    assert len(tertiles) == 2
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
        """`archive.years != year` — inverting it leaves *only* that year in.

        The subset machinery is exercised only through the gate's verdict, which
        compares effect sizes; a leave-one-out that kept the excluded year instead of
        dropping it still produces a plausible-looking spread of subset effect sizes,
        and no test read the share back.
        """
        archive = build_injected_archive(concentrated=False, n_windows=12, n_seconds=30, n_eggs=6)
        n_years = len(np.unique(archive.years))
        assert n_years > 1, "the fixture must span more than one year"
        report = two_sided_control(n_windows=12, n_seconds=30, n_eggs=6)
        temporal = [s for s in report.uniform.subsets if s.axis is Axis.TEMPORAL]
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

    # Left alive knowingly: `n_windows // n_years` at :225. NumPy truncates a float
    # repeat count to the same integer, so `//` and `/` produce identical year labels
    # for every (n_windows, n_years) pair — verified over integral and non-integral
    # ratios alike. Output-equivalent.
    #
    # Also `1 << 30` at :229, the width of the per-draw seed space.
    # Every value produces valid independent seeds and nothing observable depends on the
    # range, so no test can separate 2**30 from 2**29 without asserting a recorded draw.
    # Likewise `frozen=True` at :92 — a per-call value object, covered by the
    # project-wide policy in tests/audit/test_frozen_artifacts.py.


def test_tertile_axes_remove_about_a_third_and_never_nothing() -> None:
    """Axes 1 and 4 must stay tertiles — the reason they are "diagnostic context only".

    ``run_gate_on_archive`` justifies including the network-composition and
    instrumental axes with a comment that fixes their size: "~33 % share, so they
    cannot trigger". That share is ``max(1, n_windows // 3) / n_windows`` and
    nothing asserted it. A floor of two instead of one makes the two axes remove
    **half** a four-window archive — no longer a tertile, and no longer safely
    below the removal share the gate treats as material, which is precisely the
    property the comment is claiming. ``n_windows = 4`` is the discriminating
    size: from six windows up, ``n_windows // 3`` already exceeds the floor and
    the two versions coincide.

    The ``max`` floor's other direction is left alive deliberately: dropping it to
    ``max(0, ...)`` only changes the answer for ``n_windows <= 2``, and such an
    archive cannot reach this function at all — the leave-one-year-out axis above
    it hands a single window to the unbiased MMD² first and raises. Measured, not
    assumed: ``build_injected_archive(n_windows=2, n_years=2)`` fails with
    "unbiased MMD² requires n >= 2 and m >= 2".

    Fixture sizing is deliberate and was itself a defect once. A first version of
    this test used 20 s × 5-egg windows, where the injected effect size is so
    noisy that its sign depends on the draw; ``genuineness_gate`` refuses a
    non-positive ``es_full``, so the test passed on the current stream and failed
    on any mutation that merely *reshuffled* it — reporting a kill that was about
    the RNG, not about the code. 240 s × 16 eggs puts ``es_full`` at a measured
    minimum of 4.3e3 over 200 consecutive seeds (200/200 positive), and the
    precondition is now asserted explicitly so a future drift fails as itself
    rather than as a spurious kill somewhere else.
    """
    for n_windows, n_years in ((4, 2), (12, 4)):
        archive = build_injected_archive(
            concentrated=False,
            n_windows=n_windows,
            n_seconds=240,
            n_eggs=16,
            n_years=n_years,
            seed=20_260_819,
        )
        assert effect_size(archive) > 0.0, (
            f"fixture precondition broken at n_windows={n_windows}: the gate requires a "
            f"positive full-set effect size, so a non-positive one means this test is "
            f"measuring the draw rather than the tertile arithmetic"
        )
        report = genuineness_control.run_gate_on_archive(archive, es_floor=0.0)
        shares = {
            subset.event_window_share
            for subset in report.subsets
            if subset.axis in (Axis.NETWORK_COMPOSITION, Axis.INSTRUMENTAL)
        }
        assert len(shares) == 1, f"the two tertile axes must remove the same slice: {shares}"
        (share,) = shares
        assert share > 0.0, (
            f"n_windows={n_windows}: a tertile axis that removes nothing is not a subset"
        )
        assert share <= 1.0 / 3.0 + 1e-12, (
            f"n_windows={n_windows}: tertile share {share} exceeds a third, so the axis "
            f"is no longer the 'diagnostic context only' slice its comment claims"
        )
