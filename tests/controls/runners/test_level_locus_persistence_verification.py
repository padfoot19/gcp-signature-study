"""Tests for the pre-committed §7.6 persistence-conjunct verification.

- **Plan pins** are change-detectors (``docs/testing_instructions.md`` §5); their oracle is the
  pre-commitment — ``docs/preregistration_design_notes.md`` 2026-09-18 and the
  module docstring — and their job is to make a post-hoc edit to the cells, sizes, seed or
  criteria fail loudly. The blend sizes are checked against their defining relation.
- **Behaviour tests** check each new generator against the property it exists for, the record
  against the rule it reads, and the verdict against its truth table at every boundary.
"""

from __future__ import annotations

import dataclasses
import math
import os
import subprocess
import sys
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners import level_locus_persistence_verification as v
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.test_b import run_test_b_on_features

RHO_W = 0.334 / (29 * math.sqrt(450))

# ------------------------------------------------------------------------------ plan pins


class TestPlanPins:
    def test_geometry_seed_and_criteria(self) -> None:
        """The event count is §6.8.7's M and ten baselines an event since the owner's decision of
        2026-12-03: 467 since the owner's decision of 2026-12-08 (item 20 (a)), 465 from amendment
        2026-11-30 (third entry); the recorded run drew 450 and 4,500 at its own commit, and its
        job's guard still pins those."""
        assert (v.SEED, v.N_EGGS, v.T_SECONDS, v.N_EVENT, v.N_BASELINE, v.N_SIM, v.B_SHARES) == (
            2026091704,
            30,
            900,
            467,
            4670,
            200,
            100,
        )
        assert (
            v.RETENTION_MAX_REMOVAL,
            v.EXCLUSION_MIN_REMOVAL,
            v.COVERAGE_MIN,
            v.DEGENERATE_MAX_FRACTION,
        ) == (0.01, 0.95, 0.50, 0.10)

    def test_the_cells(self) -> None:
        r, e, p = v.Role.RETAIN, v.Role.EXCLUDE, v.Role.REPORT
        d_nv = math.sqrt(0.334 / math.sqrt(450)) / math.sqrt(30)
        expected = [
            ("coherence_rho_w", r, "coherence", RHO_W, 0.0, 1.0, 0.0),
            ("coherence_5rho_w", r, "coherence", 5 * RHO_W, 0.0, 1.0, 0.0),
            ("variance_inflation_1.03", r, "variance_inflation", 0.0, 0.0, 1.03, 0.0),
            ("coherence_5rho_w_factor_ar_0.2", r, "factor_ar", 5 * RHO_W, 0.2, 1.0, 0.0),
            ("mixed_push_netvar_matched", e, "mixed_push", 0.0, 0.0, 1.0, d_nv),
            ("temporal_ar_0.02", e, "temporal_ar", 0.0, 0.02, 1.0, 0.0),
            ("coherence_rho_w_factor_ar_0.9", e, "factor_ar", RHO_W, 0.9, 1.0, 0.0),
            ("coherence_rho_star", p, "coherence", 4.11e-4, 0.0, 1.0, 0.0),
            ("coherence_rho_w_factor_ar_0.2", p, "factor_ar", RHO_W, 0.2, 1.0, 0.0),
            ("coherence_rho_w_factor_ar_0.5", p, "factor_ar", RHO_W, 0.5, 1.0, 0.0),
            ("coherence_rho_w_plus_mixed_push_half", p, "coherence_plus_mixed_push", RHO_W, 0.0, 1.0, None),
            ("coherence_rho_w_plus_mixed_push_equal", p, "coherence_plus_mixed_push", RHO_W, 0.0, 1.0, None),
            ("coherence_rho_w_plus_mixed_push_double", p, "coherence_plus_mixed_push", RHO_W, 0.0, 1.0, None),
            ("mixed_push_rho_star_equivalent", p, "mixed_push", 0.0, 0.0, 1.0, 0.012750415324899803),
        ]  # fmt: skip
        plan = v.verification_plan()
        assert len(plan) == len(expected)
        for cell, (label, role, gen, rho, phi, scale, delta) in zip(plan, expected, strict=True):
            assert (cell.label, cell.role, cell.generator) == (label, role, gen)
            assert (cell.rho, cell.phi, cell.scale) == pytest.approx((rho, phi, scale), rel=1e-12)
            if delta is not None:
                assert cell.delta == pytest.approx(delta, rel=1e-12)
        assert [c.gated for c in plan] == [True] * 7 + [False] * 7

    @pytest.mark.parametrize(("label", "ratio"), [("half", 0.5), ("equal", 1.0), ("double", 2.0)])
    def test_each_blend_sets_the_push_netvar_share_it_names(self, label: str, ratio: float) -> None:
        """m² = N·δ² equals ratio × (N−1)·ρ_w — the relation π = 0.5 at ratio 1 rests on."""
        cell = next(c for c in v.verification_plan() if c.label.endswith(f"mixed_push_{label}"))
        assert 30 * cell.delta**2 == pytest.approx(ratio * 29 * RHO_W, rel=1e-12)


# ---------------------------------------------------------------------------- generators


def _cell(**kwargs: Any) -> v.Cell:
    return v.Cell(**({"label": "t", "role": v.Role.REPORT} | kwargs))


class TestGenerators:
    def test_factor_ar_keeps_the_pair_correlation_and_makes_the_factor_persist(self) -> None:
        sums = v.factor_ar_trial_sums(
            rho=0.5, phi=0.8, n_windows=6, seed_seq=np.random.SeedSequence(11)
        ).astype(np.float64)
        z = (sums - 100.0) / math.sqrt(50.0)  # (T, windows, eggs)
        assert float(z.var()) == pytest.approx(1.0, abs=0.05)
        pair = np.mean(
            [
                np.asarray(np.corrcoef(z[:, w, :], rowvar=False))[np.triu_indices(30, 1)].mean()
                for w in range(6)
            ]
        )
        assert pair == pytest.approx(0.5, abs=0.05)
        # The egg-average carries √ρ·g plus idiosyncratic noise of variance (1−ρ)/N, so its lag-1
        # autocorrelation is φ·ρ/(ρ + (1−ρ)/N) = 0.774 at these settings.
        avg = z.mean(axis=2)
        lag1 = float((avg[1:] * avg[:-1]).mean() / (avg * avg).mean())
        assert lag1 == pytest.approx(0.8 * 0.5 / (0.5 + 0.5 / 30), abs=0.04)

    def test_factor_ar_at_zero_persistence_has_no_lag_one_structure(self) -> None:
        sums = v.factor_ar_trial_sums(
            rho=0.5, phi=0.0, n_windows=6, seed_seq=np.random.SeedSequence(12)
        ).astype(np.float64)
        avg = ((sums - 100.0) / math.sqrt(50.0)).mean(axis=2)
        assert float((avg[1:] * avg[:-1]).mean() / (avg * avg).mean()) == pytest.approx(
            0.0, abs=0.04
        )

    def test_the_blend_is_coherence_shifted_up_then_down(self) -> None:
        cell = _cell(generator="coherence_plus_mixed_push", rho=0.01, delta=0.3)
        got = v.event_trial_sums(cell, n_windows=4, seed_seq=np.random.SeedSequence(7))
        plain = _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=0.01,
            n_paths=4,
            T_seconds=900,
            n_eggs_per_window=30,
            seed_seq=np.random.SeedSequence(7),
        )
        step = np.float32(0.3 * math.sqrt(50.0))
        np.testing.assert_allclose(got[:, :2, :], plain[:, :2, :] + step, rtol=0, atol=1e-3)
        np.testing.assert_allclose(got[:, 2:, :], plain[:, 2:, :] - step, rtol=0, atol=1e-3)

    def test_the_mixed_push_pushes_half_the_windows_each_way(self) -> None:
        sums = v.event_trial_sums(
            _cell(generator="mixed_push", delta=0.5),
            n_windows=4,
            seed_seq=np.random.SeedSequence(1),
        )
        means = (sums.astype(np.float64) - 100.0).mean(axis=(0, 2)) / math.sqrt(50.0)
        np.testing.assert_allclose(means, [0.5, 0.5, -0.5, -0.5], atol=0.05)


# ------------------------------------------------------------------------------- measure


class TestMeasureReplicate:
    def test_a_record_is_deterministic_and_reads_the_rule_consistently(self) -> None:
        cell = v.verification_plan()[1]  # coherence_5rho_w
        first = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert first == v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert first["base_correlation_region"] == (first["retired_region"] == "correlation")
        assert first["removed"] == (
            first["base_correlation_region"] and first["persistence_share"] >= 0.5
        )
        assert first["correlation_region"] == (
            first["base_correlation_region"] and first["persistence_share"] < 0.5
        )

    def test_the_record_carries_the_rule_under_test(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Wiring: regions and locus come from the classifier module, not from a copy."""
        cell = v.verification_plan()[1]
        monkeypatch.setattr(v, "in_correlation_region", lambda _r: True)
        monkeypatch.setattr(v, "in_directional_region", lambda _r: True)
        monkeypatch.setattr(v, "classify_level_locus", lambda _r: LevelLocus.DIRECTIONAL)
        record = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert record["correlation_region"] is True and record["directional_region"] is True
        assert record["locus"] == "directional"
        monkeypatch.setattr(v, "in_correlation_region", lambda _r: False)
        monkeypatch.setattr(v, "classify_level_locus", lambda _r: LevelLocus.CORRELATION)
        record = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert record["correlation_region"] is False and record["locus"] == "correlation"

    def test_the_base_region_is_the_2026_08_24_reading(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Wiring: *base* is read from the retired rule, so a replicate outside it is never base."""
        cell = v.verification_plan()[1]
        monkeypatch.setattr(v, "retired_region_2026_08_24", lambda _shares, _total: "neither")
        outside = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert outside["base_correlation_region"] is False and outside["removed"] is False
        monkeypatch.setattr(v, "retired_region_2026_08_24", lambda _shares, _total: "correlation")
        inside = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert inside["base_correlation_region"] is True
        assert inside["removed"] == (inside["persistence_share"] >= 0.5)

    @pytest.mark.parametrize(("pi", "removed"), [(0.5, True), (0.5 - 2.0**-20, False)])
    def test_removed_reads_the_persistence_share_at_its_bound(
        self, monkeypatch: pytest.MonkeyPatch, pi: float, removed: bool
    ) -> None:
        """``removed`` is what criteria 1 and 2 read, and was never observed True (vacuity V3).

        The one real record above has π̂ = 0.065, so its assertions held for any threshold above
        that. Here the base region is forced on and π is set at the bound, through the real entry.
        """
        real = run_test_b_on_features

        def forged(*args: Any, **kwargs: Any) -> Any:
            return dataclasses.replace(real(*args, **kwargs), persistence_share=pi, odd_share=0.0)

        monkeypatch.setattr(v, "run_test_b_on_features", forged)
        monkeypatch.setattr(v, "retired_region_2026_08_24", lambda _s, _t: "correlation")
        cell = next(c for c in v.verification_plan() if c.label == "coherence_5rho_w")
        record = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert record["removed"] is removed

    def test_the_seed_does_not_depend_on_the_hash_salt(self) -> None:
        code = (
            "from gcpsig.controls.runners import level_locus_persistence_verification as v;"
            "print(v.replicate_seed_sequence(v.verification_plan()[4], 9).generate_state(2).tolist())"
        )
        outs = {
            subprocess.run(
                [sys.executable, "-c", code],
                env=os.environ | {"PYTHONHASHSEED": salt},
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            for salt in ("0", "1", "4242")
        }
        assert len(outs) == 1


# ------------------------------------------------------------------------------ evaluate


def _records(
    label: str, *, n: int = 200, base: int = 200, removed: int = 0, degenerate: int = 0
) -> list[dict[str, Any]]:
    out = []
    for i in range(n):
        live = i >= degenerate
        k = i - degenerate
        in_base = live and k < base
        out.append(
            {
                "cell": label,
                "replicate": i,
                "live": live,
                "base_correlation_region": in_base,
                "removed": in_base and k < removed,
                "persistence_share": 0.9 if (in_base and k < removed) else 0.1,
                "locus": "neither",
                "retired_region": "correlation" if in_base else "neither",
            }
        )
    return out


def _all_passing() -> dict[str, list[dict[str, Any]]]:
    return {
        c.label: _records(c.label, removed=200 if c.role is v.Role.EXCLUDE else 0)
        for c in v.verification_plan()
    }


class TestEvaluate:
    def test_a_clean_run_passes(self) -> None:
        verdict = v.evaluate(_all_passing())
        assert verdict.passed and verdict.failures == ()

    @pytest.mark.parametrize(("removed", "passes"), [(2, True), (3, False)])
    def test_retention_boundary(self, removed: int, passes: bool) -> None:
        records = _all_passing()
        records["coherence_5rho_w_factor_ar_0.2"] = _records(
            "coherence_5rho_w_factor_ar_0.2", removed=removed
        )
        assert v.evaluate(records).passed is passes

    @pytest.mark.parametrize(("removed", "passes"), [(190, True), (189, False)])
    def test_exclusion_boundary(self, removed: int, passes: bool) -> None:
        records = _all_passing()
        records["temporal_ar_0.02"] = _records("temporal_ar_0.02", removed=removed)
        assert v.evaluate(records).passed is passes

    def test_retention_counts_against_the_base_region(self) -> None:
        """2 removed of 100 base fails (2 > 1); against 200 live it would pass (vacuity V4)."""
        records = _all_passing()
        label = "coherence_5rho_w_factor_ar_0.2"
        records[label] = _records(label, base=100, removed=2)
        assert not v.evaluate(records).passed

    def test_coverage_counts_against_live_replicates(self) -> None:
        """Base 90 of 180 live is exactly half and passes; against 200 it would fail (V4)."""
        records = _all_passing()
        label = "variance_inflation_1.03"
        records[label] = _records(label, base=90, degenerate=20)
        assert v.evaluate(records).passed

    def test_rates_are_conditional_on_the_base_region(self) -> None:
        records = _all_passing()
        # 120 of 200 in the base region: 0.95 x 120 = 114, so 113 removed fails and 114 passes.
        records["mixed_push_netvar_matched"] = _records(
            "mixed_push_netvar_matched", base=120, removed=113
        )
        assert not v.evaluate(records).passed
        records["mixed_push_netvar_matched"] = _records(
            "mixed_push_netvar_matched", base=120, removed=114
        )
        assert v.evaluate(records).passed

    @pytest.mark.parametrize(("base", "passes"), [(100, True), (99, False)])
    def test_coverage_boundary(self, base: int, passes: bool) -> None:
        records = _all_passing()
        records["variance_inflation_1.03"] = _records("variance_inflation_1.03", base=base)
        assert v.evaluate(records).passed is passes

    @pytest.mark.parametrize(
        ("n", "degenerate", "passes"), [(199, 0, False), (200, 20, True), (200, 21, False)]
    )
    def test_completeness(self, n: int, degenerate: int, passes: bool) -> None:
        records = _all_passing()
        records["coherence_rho_w"] = _records(
            "coherence_rho_w", n=n, base=n - degenerate, degenerate=degenerate
        )
        assert v.evaluate(records).passed is passes

    def test_a_missing_gated_cell_fails(self) -> None:
        records = _all_passing()
        del records["coherence_rho_w_factor_ar_0.9"]
        assert not v.evaluate(records).passed

    def test_reported_cells_cannot_fail_the_verdict(self) -> None:
        records = _all_passing()
        records["coherence_rho_w_factor_ar_0.5"] = _records(
            "coherence_rho_w_factor_ar_0.5", n=3, base=0
        )
        records["coherence_rho_w_plus_mixed_push_equal"] = _records(
            "coherence_rho_w_plus_mixed_push_equal", removed=100
        )
        assert v.evaluate(records).passed


class TestEvaluateRefusesAPlanThatGatesNothing:
    """Review I8 (chunk 5): an empty or report-only plan read PASS, since no criterion could fail."""

    def test_an_empty_plan(self) -> None:
        with pytest.raises(ValueError):
            v.evaluate({}, plan=[])

    def test_a_report_only_plan(self) -> None:
        report_only = [c for c in v.verification_plan() if not c.gated]
        assert report_only, "the plan must carry report-only cells for this test to mean anything"
        with pytest.raises(ValueError):
            v.evaluate({}, plan=report_only)

    def test_one_gated_cell_is_enough_to_be_read(self) -> None:
        gated = [c for c in v.verification_plan() if c.gated][:1]
        assert v.evaluate({}, plan=gated).passed is False


class TestTheCampaignsSurvivorsAtHead:
    """Closures for cr5's survivors in this module (``scripts/hpc/mutation/campaigns/README.md``)."""

    @pytest.mark.parametrize("cls", [v.Cell, v.VerificationVerdict])
    def test_every_record_is_frozen(self, cls: Any) -> None:
        assert cls.__dataclass_params__.frozen

    def test_the_factor_ar_draw_is_its_documented_construction(self) -> None:
        """Oracle: the docstring's construction, written out here with each window's own stream
        drawn in the order the pinned run drew it (the shocks, then the eggs' noise). The sign
        flips and the g[0] variants the campaign left alive are equal in law, so only the draw
        itself can tell them apart (cr5, ``level_locus_persistence_verification.py:227-233``)."""
        rho, phi, n = 0.3, 0.6, 2
        got = v.factor_ar_trial_sums(
            rho=rho, phi=phi, n_windows=n, seed_seq=np.random.SeedSequence(5)
        )
        assert got.shape == (v.T_SECONDS, n, v.N_EGGS)
        for w, child in enumerate(np.random.SeedSequence(5).spawn(n)):
            rng = np.random.default_rng(child)
            shocks = rng.standard_normal(v.T_SECONDS)
            g = [shocks[0]]
            for t in range(1, v.T_SECONDS):
                g.append(phi * g[-1] + math.sqrt(1.0 - phi * phi) * shocks[t])
            eps = rng.standard_normal((v.T_SECONDS, v.N_EGGS))
            z = math.sqrt(rho) * np.asarray(g)[:, None] + math.sqrt(1.0 - rho) * eps
            np.testing.assert_array_equal(
                got[:, w, :], (100.0 + math.sqrt(50.0) * z).astype(np.float32)
            )

    def test_the_record_reads_the_result(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Oracle: the Test-B result the record came from — levels 1..5 of its shares, and live
        exactly when its total is positive."""
        seen: list[Any] = []

        def capture(*args: Any, **kwargs: Any) -> Any:
            res = run_test_b_on_features(*args, **kwargs)
            seen.append(res)
            return res

        monkeypatch.setattr(v, "run_test_b_on_features", capture)
        record = v.measure_replicate(v.verification_plan()[0], 0, n_event=8, n_baseline=12)
        res = seen[0]
        assert record["level_share"] == [res.level_share[n] for n in (1, 2, 3, 4, 5)]
        assert record["live"] is (res.total_mmd_squared > 0.0)

    def test_a_cell_summary_by_hand(self) -> None:
        """Counts over the live records only: the dead one's locus and region are not counted."""

        def rec(live: bool, locus: str, retired: str) -> dict[str, Any]:
            return {
                "live": live,
                "base_correlation_region": False,
                "removed": False,
                "persistence_share": 0.5,
                "locus": locus,
                "retired_region": retired,
            }

        records = [
            rec(True, "correlation", "correlation"),
            rec(True, "directional", "neither"),
            rec(True, "neither", "neither"),
            rec(False, "correlation", "correlation"),
        ]
        s = v.summarise_cell(v.verification_plan()[0], records)
        assert (s["n"], s["n_degenerate"]) == (4, 1)
        assert s["locus"] == {"correlation": 1, "directional": 1, "neither": 1}
        assert s["retired_region"] == {"correlation": 1, "directional": 0, "neither": 2}

    def test_the_verdict_summarises_every_planned_cell(self) -> None:
        verdict = v.evaluate(_all_passing())
        assert [s["label"] for s in verdict.summaries] == [c.label for c in v.verification_plan()]
