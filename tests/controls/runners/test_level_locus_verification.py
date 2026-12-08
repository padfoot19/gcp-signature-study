"""Tests for the pre-committed §7.6 directional-rule verification.

Two kinds of test, labelled as such:

- **Plan pins** are change-detectors (``docs/testing_instructions.md`` §5). Their oracle is the
  pre-commitment itself — ``docs/preregistration_design_notes.md`` 2026-09-17 and the module
  docstring — and their job is to make any post-hoc edit to the cells, sizes, seed or criteria
  fail loudly. The two "GCP-scale" push sizes and ρ_w are checked against their defining
  formulas, written out here independently.
- **Behaviour tests** check the generators against the property each is for, the verdict
  against its truth table at every criterion's boundary, and the seed against the salted-hash
  defect that forced the 2026-08-25 re-measurement.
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

from gcpsig.controls.runners import level_locus_verification as v
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.supervised.level_locus import LEVEL_LOCUS_C, LEVEL_LOCUS_DEPTH, LevelLocus
from gcpsig.supervised.test_b import run_test_b_on_features

# ------------------------------------------------------------------------------ plan pins


class TestPlanPins:
    def test_geometry_seed_and_criteria(self) -> None:
        """The event count is §6.8.7's M and ten baselines an event since the owner's decision of
        2026-12-03: 467 since the owner's decision of 2026-12-08 (item 20 (a)), 465 from amendment
        2026-11-30 (third entry); the recorded run drew 450 and 4,500 at ``5c82b21``, and its job's
        guard still pins those."""
        assert (v.SEED, v.N_EGGS, v.T_SECONDS, v.N_EVENT, v.N_BASELINE, v.N_SIM) == (
            2026091703,
            30,
            900,
            467,
            4670,
            200,
        )
        assert (
            v.SENSITIVITY_MIN_FRACTION,
            v.SPECIFICITY_MAX_FRACTION,
            v.NON_INTERFERENCE_MAX_FRACTION,
            v.DEGENERATE_MAX_FRACTION,
        ) == (0.95, 0.01, 0.01, 0.10)

    def test_the_two_gcp_scale_push_sizes_follow_their_definitions(self) -> None:
        z0, n, t = 0.334, 30, 900
        assert v.delta_mean_z_matched() == pytest.approx(
            z0 / (math.sqrt(n) * math.sqrt(t)), rel=1e-12
        )
        assert v.delta_netvar_matched() == pytest.approx(
            math.sqrt(z0 / math.sqrt(t / 2)) / math.sqrt(n), rel=1e-12
        )
        # The netvar-matched push raises E[Z_net^2] by exactly what coherence at rho_w does.
        rho_w = z0 / ((n - 1) * math.sqrt(t / 2))
        assert n * v.delta_netvar_matched() ** 2 == pytest.approx((n - 1) * rho_w, rel=1e-12)

    def test_the_cells(self) -> None:
        rho_w = 0.334 / (29 * math.sqrt(450))
        d = v.Role.DIRECTIONAL
        f = v.Role.DIRECTION_FREE
        m = v.Role.MIXTURE
        expected: list[tuple[Any, ...]] = [
            ("push_mean_z_matched", d, False, "push", v.delta_mean_z_matched(), 0.0, 1.0, 0.0, False),
            ("push_netvar_matched", d, True, "push", v.delta_netvar_matched(), 0.0, 1.0, 0.0, False),
            ("push_0.1", d, True, "push", 0.1, 0.0, 1.0, 0.0, False),
            ("push_0.3", d, True, "push", 0.3, 0.0, 1.0, 0.0, False),
            ("push_0.5", d, True, "push", 0.5, 0.0, 1.0, 0.0, False),
            ("push_1.0", d, True, "push", 1.0, 0.0, 1.0, 0.0, False),
            ("coherence_rho_w", f, True, "coherence", 0.0, rho_w, 1.0, 0.0, True),
            ("coherence_5rho_w", f, True, "coherence", 0.0, 5 * rho_w, 1.0, 0.0, True),
            ("mixed_push_netvar_matched", f, True, "mixed_push", v.delta_netvar_matched(), 0.0, 1.0, 0.0, False),
            ("variance_inflation_1.03", f, True, "variance_inflation", 0.0, 0.0, 1.03, 0.0, False),
            ("temporal_ar_0.02", f, True, "temporal_ar", 0.0, 0.0, 1.0, 0.02, False),
            ("coherence_5rho_w_plus_push_0.005", m, False, "coherence_plus_push", 0.005, 5 * rho_w, 1.0, 0.0, False),
            ("coherence_5rho_w_plus_push_0.0065", m, False, "coherence_plus_push", 0.0065, 5 * rho_w, 1.0, 0.0, False),
            ("coherence_5rho_w_plus_push_0.012", m, False, "coherence_plus_push", 0.012, 5 * rho_w, 1.0, 0.0, False),
        ]  # fmt: skip
        plan = v.verification_plan()
        assert len(plan) == len(expected)
        for cell, row in zip(plan, expected, strict=True):
            label, role, gated, gen, delta, rho, scale, phi, non_int = row
            assert (cell.label, cell.role, cell.gated, cell.generator, cell.non_interference) == (
                label,
                role,
                gated,
                gen,
                non_int,
            )
            assert (cell.delta, cell.rho, cell.scale, cell.phi) == pytest.approx(
                (delta, rho, scale, phi), rel=1e-12, abs=0.0
            )


# ---------------------------------------------------------------------------- generators


def _cell(**kwargs: Any) -> v.Cell:
    base: dict[str, Any] = {"label": "t", "role": v.Role.MIXTURE, "gated": False}
    return v.Cell(**(base | kwargs))


class TestGenerators:
    def test_the_mixed_push_pushes_half_the_windows_up_and_half_down(self) -> None:
        sums = v.event_trial_sums(
            _cell(generator="mixed_push", delta=0.5),
            n_windows=6,
            seed_seq=np.random.SeedSequence(1),
        )
        window_mean_z = (sums.astype(np.float64) - 100.0).mean(axis=(0, 2)) / math.sqrt(50.0)
        # 900 s x 30 eggs per window: the mean's standard error is 0.006, the shift 0.5.
        np.testing.assert_allclose(window_mean_z, [0.5, 0.5, 0.5, -0.5, -0.5, -0.5], atol=0.05)

    def test_coherence_plus_push_is_coherence_shifted_by_delta_sigma(self) -> None:
        cell = _cell(generator="coherence_plus_push", rho=0.01, delta=0.2)
        got = v.event_trial_sums(cell, n_windows=3, seed_seq=np.random.SeedSequence(7))
        plain = _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=0.01,
            n_paths=3,
            T_seconds=900,
            n_eggs_per_window=30,
            seed_seq=np.random.SeedSequence(7),
        )
        np.testing.assert_allclose(
            got, plain + np.float32(0.2 * math.sqrt(50.0)), rtol=0, atol=1e-4
        )

    def test_temporal_ar_carries_its_lag_one_correlation(self) -> None:
        sums = v.event_trial_sums(
            _cell(generator="temporal_ar", phi=0.5), n_windows=4, seed_seq=np.random.SeedSequence(3)
        )
        y = sums.astype(np.float64) - 100.0  # (T, windows, eggs)
        lag1 = (y[1:] * y[:-1]).mean() / (y * y).mean()
        assert lag1 == pytest.approx(0.5, abs=0.02)

    def test_variance_inflation_scales_the_trial_variance(self) -> None:
        sums = v.event_trial_sums(
            _cell(generator="variance_inflation", scale=1.5),
            n_windows=4,
            seed_seq=np.random.SeedSequence(4),
        )
        assert float(np.var(sums.astype(np.float64))) == pytest.approx(75.0, rel=0.03)

    def test_the_baseline_is_the_binomial_null(self) -> None:
        sums = v.baseline_trial_sums(n_windows=4, seed_seq=np.random.SeedSequence(5)).astype(
            np.float64
        )
        assert np.all(sums == np.round(sums))
        assert float(sums.mean()) == pytest.approx(100.0, abs=0.1)
        assert float(sums.var()) == pytest.approx(50.0, rel=0.03)


# ------------------------------------------------------------------------------- measure


class TestMeasureReplicate:
    def test_a_record_is_deterministic_and_internally_consistent(self) -> None:
        cell = v.verification_plan()[2]  # push_0.1
        first = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        second = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert first == second
        assert first["locus"] in {loc.value for loc in LevelLocus}
        assert first["directional_region"] == (first["total"] > 0.0 and first["odd_share"] >= 0.5)
        assert first["retired_region"] == v.retired_region_2026_08_24(
            dict(enumerate(first["level_share"], start=1)), first["total"]
        )

    def test_the_record_carries_the_verdict_of_the_rule_under_test(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Wiring: the locus comes from :func:`classify_level_locus`, not from a copy of it."""
        cell = v.verification_plan()[6]  # coherence_rho_w
        monkeypatch.setattr(v, "classify_level_locus", lambda _result: LevelLocus.DIRECTIONAL)
        assert v.measure_replicate(cell, 0, n_event=8, n_baseline=12)["locus"] == "directional"
        monkeypatch.setattr(v, "classify_level_locus", lambda _result: LevelLocus.CORRELATION)
        assert v.measure_replicate(cell, 0, n_event=8, n_baseline=12)["locus"] == "correlation"

    def test_a_profile_in_both_regions_is_recorded_as_both(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Criterion 3 reads these two fields, which nothing pinned (review, chunk 5, vacuity V1).

        The one real record above sits in the directional region only (odd share 0.81), so its
        assertions held for any directional threshold up to 0.81 and for
        ``correlation_region = False`` (this said "neither region"; linear L6). Here Test B's result is forced
        into the level-share region with odd share 0.6 and π 0.9: the record must say both, the
        retired rule must read correlation, and the adopted locus must abstain.
        """
        real = run_test_b_on_features
        shares = {1: 0.2, 2: 0.3, 3: 0.2, 4: 0.2, 5: 0.1}

        def forged(*args: Any, **kwargs: Any) -> Any:
            return dataclasses.replace(
                real(*args, **kwargs),
                total_mmd_squared=1.0,
                level_share=shares,
                odd_share=0.6,
                persistence_share=0.9,
            )

        monkeypatch.setattr(v, "run_test_b_on_features", forged)
        cell = next(c for c in v.verification_plan() if c.label == "coherence_rho_w")
        r = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert r["correlation_region"] is True and r["directional_region"] is True
        assert r["retired_region"] == "correlation" and r["locus"] == "neither"

    def test_different_replicates_draw_differently(self) -> None:
        cell = v.verification_plan()[2]
        a = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        b = v.measure_replicate(cell, 1, n_event=8, n_baseline=12)
        assert a["total"] != b["total"]


class TestRetiredRegion:
    """§7.6 as written since 2026-08-24 (oracle: the pre-registration text, quoted):
    correlation "level-2 ≳ 0.25 ∧ level-5 ≲ 0.15"; directional "level-5 ≳ 0.45 ∧ level-2 ≲ 0.10"."""

    EPS = 2.0**-20

    @staticmethod
    def _shares(l2: float, l5: float) -> dict[int, float]:
        return {1: 0.0, 2: l2, 3: 0.0, 4: 0.0, 5: l5}

    def test_correlation_bounds(self) -> None:
        r = v.retired_region_2026_08_24
        assert r(self._shares(0.25, 0.15), 1.0) == "correlation"
        assert r(self._shares(0.25 - self.EPS, 0.15), 1.0) == "neither"
        assert r(self._shares(0.25, 0.15 + self.EPS), 1.0) == "neither"

    def test_directional_bounds(self) -> None:
        r = v.retired_region_2026_08_24
        assert r(self._shares(0.10, 0.45), 1.0) == "directional"
        assert r(self._shares(0.10 + self.EPS, 0.45), 1.0) == "neither"
        assert r(self._shares(0.10, 0.45 - self.EPS), 1.0) == "neither"

    def test_a_non_positive_total_is_neither(self) -> None:
        assert v.retired_region_2026_08_24(self._shares(0.46, 0.05), 0.0) == "neither"

    def test_a_recalibrated_live_cut_does_not_move_the_retired_rule(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§9 may re-set the live cuts; the 2026-08-24 rule must not follow (linear L1)."""
        # raising=False: the module no longer imports the live cuts; a revert that read them
        # through its own namespace would read these.
        monkeypatch.setattr(v, "CORRELATION_LEVEL2_MIN", 0.30, raising=False)
        monkeypatch.setattr(v, "CORRELATION_LEVEL5_MAX", 0.05, raising=False)
        assert v.retired_region_2026_08_24(self._shares(0.27, 0.10), 1.0) == "correlation"


class TestSeed:
    def test_the_replicate_seed_does_not_depend_on_the_hash_salt(self) -> None:
        """The 2026-08-25 defect: ``hash(label)`` changed per process, so seeds did not replay."""
        code = (
            "from gcpsig.controls.runners import level_locus_verification as v;"
            "print(v.replicate_seed_sequence(v.verification_plan()[6], 17).generate_state(2).tolist())"
        )
        outputs = set()
        for salt in ("0", "1", "12345"):
            env = os.environ | {"PYTHONHASHSEED": salt}
            out = subprocess.run(
                [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True
            )
            outputs.add(out.stdout.strip())
        assert len(outputs) == 1


# ------------------------------------------------------------------------------ evaluate


def _records(
    label: str,
    *,
    n: int = 200,
    directional: int = 0,
    both: int = 0,
    degenerate: int = 0,
) -> list[dict[str, Any]]:
    out = []
    for i in range(n):
        dead = i < degenerate
        live_i = i - degenerate
        is_dir = not dead and live_i < directional
        is_both = not dead and live_i < both
        out.append(
            {
                "cell": label,
                "replicate": i,
                "total": -1.0 if dead else 1.0,
                "odd_share": 0.9 if is_dir else 0.0,
                "locus": (LevelLocus.DIRECTIONAL if is_dir else LevelLocus.NEITHER).value,
                "retired_region": "neither",
                "correlation_region": is_both,
                "directional_region": is_both or is_dir,
                "level_share": [0.0, 0.3, 0.0, 0.0, 0.05],
            }
        )
    return out


def _all_passing() -> dict[str, list[dict[str, Any]]]:
    records = {}
    for cell in v.verification_plan():
        if cell.role is v.Role.DIRECTIONAL:
            records[cell.label] = _records(cell.label, directional=200)
        else:
            records[cell.label] = _records(cell.label)
    return records


class TestEvaluate:
    def test_a_clean_run_passes(self) -> None:
        verdict = v.evaluate(_all_passing())
        assert verdict.passed and verdict.failures == ()

    @pytest.mark.parametrize(("n_directional", "passes"), [(190, True), (189, False)])
    def test_sensitivity_boundary(self, n_directional: int, passes: bool) -> None:
        records = _all_passing()
        records["push_0.3"] = _records("push_0.3", directional=n_directional)
        assert v.evaluate(records).passed is passes

    def test_sensitivity_counts_against_live_replicates(self) -> None:
        records = _all_passing()
        # 10 degenerate: 190 live, 0.95 x 190 = 180.5, so 180 fails and 181 passes.
        records["push_1.0"] = _records("push_1.0", directional=180, degenerate=10)
        assert not v.evaluate(records).passed
        records["push_1.0"] = _records("push_1.0", directional=181, degenerate=10)
        assert v.evaluate(records).passed

    @pytest.mark.parametrize(("n_directional", "passes"), [(2, True), (3, False)])
    def test_specificity_boundary(self, n_directional: int, passes: bool) -> None:
        records = _all_passing()
        records["temporal_ar_0.02"] = _records("temporal_ar_0.02", directional=n_directional)
        assert v.evaluate(records).passed is passes

    @pytest.mark.parametrize(("n_both", "passes"), [(2, True), (3, False)])
    def test_non_interference_boundary(self, n_both: int, passes: bool) -> None:
        records = _all_passing()
        records["coherence_rho_w"] = _records("coherence_rho_w", both=n_both)
        assert v.evaluate(records).passed is passes

    def test_non_interference_counts_only_replicates_in_both_regions(self) -> None:
        """50 correlation-only and 50 directional-only replicates are not 'both' (vacuity V2).

        ``_records(both=k)`` sets the two fields together, so a count of either one alone, or of
        either-or, read the same as the conjunction the criterion means.
        """
        records = _all_passing()
        cell = records["coherence_rho_w"]
        for r in cell[:50]:
            r["correlation_region"] = True
        for r in cell[50:100]:
            r["directional_region"] = True
        assert v.evaluate(records).passed

    def test_specificity_counts_against_live_replicates(self) -> None:
        """2 directional in 180 live fails (2 > 1.8); against all 200 it would pass (vacuity V2)."""
        records = _all_passing()
        records["temporal_ar_0.02"] = _records("temporal_ar_0.02", directional=2, degenerate=20)
        assert not v.evaluate(records).passed

    def test_non_interference_counts_against_live_replicates(self) -> None:
        records = _all_passing()
        records["coherence_rho_w"] = _records("coherence_rho_w", both=2, degenerate=20)
        assert not v.evaluate(records).passed

    def test_non_interference_is_read_only_on_the_coherence_cells(self) -> None:
        records = _all_passing()
        records["variance_inflation_1.03"] = _records("variance_inflation_1.03", both=50)
        assert v.evaluate(records).passed

    @pytest.mark.parametrize(
        ("n", "degenerate", "passes"), [(199, 0, False), (200, 20, True), (200, 21, False)]
    )
    def test_completeness(self, n: int, degenerate: int, passes: bool) -> None:
        records = _all_passing()
        records["coherence_5rho_w"] = _records("coherence_5rho_w", n=n, degenerate=degenerate)
        assert v.evaluate(records).passed is passes

    def test_a_missing_gated_cell_fails(self) -> None:
        records = _all_passing()
        del records["mixed_push_netvar_matched"]
        assert not v.evaluate(records).passed

    def test_ungated_cells_cannot_fail_the_verdict(self) -> None:
        records = _all_passing()
        records["push_mean_z_matched"] = _records("push_mean_z_matched", n=3)
        records["coherence_5rho_w_plus_push_0.0065"] = _records(
            "coherence_5rho_w_plus_push_0.0065", directional=200, both=200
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


class TestTheFamilyRunsAtProductionGeometry:
    """Review R2 (chunk 5): the three verifications claim production geometry; this ties them to it.

    Oracle: ``event_set_calibration``'s §6.8.7 geometry, the one the headline calibrations read.
    §6.8.7's M moved 450 -> 465 (amendment 2026-11-30, third entry), and this was a strict xfail
    until the owner decided, on 2026-12-03, that the verifications take M from the calibration, so
    §10's directional cells re-run at 465 beside the 465 curve. The recorded runs drew 450 / 4,500
    at their own commits and stay as recorded (``s1-calibration-exact-m-rerun``).
    """

    def test_every_plan_is_at_the_calibrations_geometry(self) -> None:
        from gcpsig.controls.runners import event_set_calibration as esc
        from gcpsig.controls.runners import lag_structure_verification as lag
        from gcpsig.controls.runners import level_locus_persistence_verification as per

        assert v.N_EGGS == esc.DEFAULT_N_CAL
        for module in (v, per, lag):
            assert module.T_SECONDS == esc.DEFAULT_T_SECONDS, module.__name__
            assert module.N_EVENT == esc.DEFAULT_M_EVENTS, module.__name__
            assert module.N_BASELINE == esc.DEFAULT_M_EVENTS * esc.DEFAULT_N_BASELINE_PER_EVENT

    def test_m_is_read_from_the_calibration_not_typed_again(self) -> None:
        """The owner's decision of 2026-12-03 is that the verifications *take* M from
        ``event_set_calibration.DEFAULT_M_EVENTS``. Equal values cannot show that (a re-typed 465
        passes them), so it is pinned on the source (``docs/testing_instructions.md`` §2.2a): the
        directional plan reads the calibration's constants, and its two kin read the directional
        plan's."""
        import inspect

        from gcpsig.controls.runners import lag_structure_verification as lag
        from gcpsig.controls.runners import level_locus_persistence_verification as per

        reads = {
            v: (
                "N_EVENT: Final[int] = DEFAULT_M_EVENTS",
                "N_BASELINE: Final[int] = DEFAULT_M_EVENTS * DEFAULT_N_BASELINE_PER_EVENT",
            ),
            per: (
                "N_EVENT: Final[int] = _DIRECTIONAL_N_EVENT",
                "N_BASELINE: Final[int] = _DIRECTIONAL_N_BASELINE",
            ),
            lag: (
                "N_EVENT: Final[int] = directional.N_EVENT",
                "N_BASELINE: Final[int] = directional.N_BASELINE",
            ),
        }
        for module, lines in reads.items():
            source = inspect.getsource(module).splitlines()
            for line in lines:
                assert line in source, (module.__name__, line)

    def test_the_persistence_plan_draws_at_the_directional_geometry(self) -> None:
        """One owner: events, baselines and the mixed push's δ all read the directional plan's."""
        from gcpsig.controls.runners import level_locus_persistence_verification as per

        assert (per.N_EGGS, per.T_SECONDS) == (v.N_EGGS, v.T_SECONDS)
        cell = next(c for c in per.verification_plan() if c.generator == "factor_ar")
        events = per.event_trial_sums(cell, n_windows=2, seed_seq=np.random.SeedSequence(1))
        baselines = v.baseline_trial_sums(n_windows=2, seed_seq=np.random.SeedSequence(2))
        assert events.shape == baselines.shape == (v.T_SECONDS, 2, v.N_EGGS)


class TestTheFeatureIsReadThroughTheBridge:
    """Review R1 (chunk 5): §5.1 steps 1–2 reach the verifications through ``network_z_series``.

    ``window_features`` composed the steps itself: byte-identical, but a change to
    ``Window.network_z_series`` would have left every re-run of the three verifications on the old
    feature, with no test failing. Oracle (chunk 3's, ``test_uniformity``): level 1's value
    channels are the mean sub-path increment, linear in the series, so doubling the series
    doubles them.
    """

    def test_doubling_network_z_series_doubles_level_one(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.paths.window import Window

        cell = next(c for c in v.verification_plan() if c.label == "push_0.1")
        ts = v.event_trial_sums(cell, n_windows=2, seed_seq=np.random.SeedSequence(3))
        base = v.window_features(ts)
        real = Window.network_z_series
        monkeypatch.setattr(Window, "network_z_series", lambda self: 2.0 * real(self))
        doubled = v.window_features(ts)
        np.testing.assert_allclose(doubled[:, [1, 3]], 2.0 * base[:, [1, 3]], rtol=1e-12)
        assert not np.allclose(doubled[:, [1, 3]], base[:, [1, 3]])


class TestTheCampaignsSurvivorsAtHead:
    """Closures for cr5's survivors in this module (``scripts/hpc/mutation/campaigns/README.md``)."""

    @pytest.mark.parametrize("cls", [v.Cell, v.VerificationVerdict])
    def test_every_record_is_frozen(self, cls: Any) -> None:
        assert cls.__dataclass_params__.frozen

    def test_the_within_egg_ar_draw_is_windows_by_eggs(self) -> None:
        """``(T, n_windows, N)``, with a window count other than N: stacked on the wrong axis the
        two counts swap (cr5, ``level_locus_verification.py:297``)."""
        assert v.N_EGGS != 3
        sums = v.trial_sums_for(
            "temporal_ar", n_windows=3, seed_seq=np.random.SeedSequence(1), phi=0.5
        )
        assert sums.shape == (v.T_SECONDS, 3, v.N_EGGS)

    def test_the_record_lists_levels_one_to_five(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Oracle: level n's entries are the Test-B result's own, for n = 1..5 (L = 5, §5.1)."""
        seen: list[Any] = []

        def capture(*args: Any, **kwargs: Any) -> Any:
            res = run_test_b_on_features(*args, **kwargs)
            seen.append(res)
            return res

        monkeypatch.setattr(v, "run_test_b_on_features", capture)
        record = v.measure_replicate(v.verification_plan()[0], 0, n_event=8, n_baseline=12)
        res = seen[0]
        levels = (1, 2, 3, 4, 5)
        from gcpsig.supervised.level_locus import LEVEL_LOCUS_DEPTH

        assert LEVEL_LOCUS_DEPTH == len(levels)
        assert record["level_mmd_squared"] == [res.level_mmd_squared[n] for n in levels]
        assert record["level_mmd_squared_odd"] == [res.level_mmd_squared_odd[n] for n in levels]
        assert record["level_share"] == [res.level_share[n] for n in levels]
        assert record["level_share_unscaled"] == [res.level_share_unscaled[n] for n in levels]

    def test_a_cell_summary_by_hand(self) -> None:
        """A zero total is degenerate (only a positive one is live); the median level share is
        taken per level over the live records: (0.3, 0.2, 0.1, 0.2, 0.2), where the mean's second
        entry is 0.1667 and a per-record median has three entries."""

        def rec(total: float, share: list[float], locus: str, retired: str) -> dict[str, Any]:
            return {
                "total": total,
                "level_share": share,
                "odd_share": 0.5,
                "locus": locus,
                "retired_region": retired,
                "correlation_region": False,
                "directional_region": False,
            }

        records = [
            rec(1.0, [0.1, 0.2, 0.3, 0.2, 0.2], "correlation", "correlation"),
            rec(1.0, [0.3, 0.2, 0.1, 0.2, 0.2], "directional", "neither"),
            rec(1.0, [0.5, 0.1, 0.1, 0.1, 0.2], "neither", "neither"),
            rec(0.0, [0.9, 0.0, 0.0, 0.0, 0.1], "correlation", "correlation"),
        ]
        s = v.summarise_cell(v.verification_plan()[0], records)
        assert (s["n"], s["n_degenerate"]) == (4, 1)
        assert s["locus"] == {"correlation": 1, "directional": 1, "neither": 1}
        assert s["retired_region"] == {"correlation": 1, "directional": 0, "neither": 2}
        assert s["median_level_share"] == pytest.approx([0.3, 0.2, 0.1, 0.2, 0.2])

    def test_the_verdict_summarises_every_planned_cell(self) -> None:
        verdict = v.evaluate(_all_passing())
        assert [s["label"] for s in verdict.summaries] == [c.label for c in v.verification_plan()]


class TestTheFallbackTriggersRecords:
    """§10's trigger reads Test B's p-values on §7.6's directional cells (amendment 2026-11-14,
    third entry). Oracles: production ``run_test_b_on_features`` on the same features with the
    fourth child seed, and the same cell measured without the role that draws it."""

    def test_a_directional_cell_records_productions_test_b_p_values(self) -> None:
        """Equal up to exact ties, as amendment 2026-09-28's correction C7 states for the fast
        path: at 8 against 12 windows a permutation can redraw the observed split, and the two
        float paths put it on either side of ``>=`` (measured: one count at level 2). At 8 against
        40 there are 3.8e8 splits, so the test reads exact equality."""
        # The weakest directional cell: at push_0.1 every level's p sits at its floor whatever the
        # seed, so a record drawn on the wrong seed would still match.
        cell = v.verification_plan()[0]  # push_mean_z_matched
        assert cell.role is v.Role.DIRECTIONAL
        record = v.measure_replicate(cell, 0, n_event=8, n_baseline=40)
        seq = v.replicate_seed_sequence(cell, 0)
        event_seq, baseline_seq, _ = seq.spawn(3)
        (fallback_seq,) = seq.spawn(1)
        ev = v.window_features(v.event_trial_sums(cell, n_windows=8, seed_seq=event_seq))
        bl = v.window_features(v.baseline_trial_sums(n_windows=40, seed_seq=baseline_seq))
        production = run_test_b_on_features(
            ev,
            bl,
            depth=LEVEL_LOCUS_DEPTH,
            T_seconds=v.T_SECONDS,
            c_phi=LEVEL_LOCUS_C,
            B=10_000,
            seed=int(fallback_seq.generate_state(1, dtype=np.uint32)[0]),
            tau=3,
        )
        depth = LEVEL_LOCUS_DEPTH
        assert record["test_b_p_unadjusted"] == [
            production.level_p_values_unadjusted[n] for n in range(1, depth + 1)
        ]
        assert record["test_b_p_fwer"] == [
            production.level_p_values[n] for n in range(1, depth + 1)
        ]
        assert 0.0 < record["test_a_p"] <= 1.0
        assert min(record["test_b_p_unadjusted"]) > 1 / 10_001, "the fixture must leave the floor"

    def test_the_fourth_seed_leaves_every_other_field_as_it_was(self) -> None:
        cell = v.verification_plan()[2]
        record = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        as_before = v.measure_replicate(
            dataclasses.replace(cell, role=v.Role.DIRECTION_FREE), 0, n_event=8, n_baseline=12
        )
        added = {"test_a_p", "test_b_p_unadjusted", "test_b_p_fwer"}
        assert added.isdisjoint(as_before)
        assert {k: val for k, val in record.items() if k not in added} == as_before
