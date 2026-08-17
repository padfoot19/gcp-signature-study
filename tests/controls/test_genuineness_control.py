"""Tests for §6.8.6's two-sided positive control.

Two-sidedness is the whole assertion: a gate that never triggers passes the survive half
trivially, one that always triggers passes the trigger half trivially. Only the pair shows
discrimination. The sharpest check is not that the concentrated arm triggers, but that it
triggers on **the egg that actually carries the anomaly**.
"""

from __future__ import annotations

import numpy as np
import pytest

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
