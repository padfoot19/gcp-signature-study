"""Tests for the pre-committed §7.8-C2 lag-reading verification.

- **Plan pins** are change-detectors (``docs/testing_instructions.md`` §5); their oracle is the
  pre-commitment — ``docs/preregistration_design_notes.md`` 2026-09-18 (second entry) and the
  module docstring — and their job is to make a post-hoc edit to the cells, expectations, seed or
  criteria fail loudly.
- **Reuse tests** check the claim the plan rests on: every cell is an earlier verification's cell,
  drawn by that verification's own generator. Oracle: the earlier runners themselves.
- **Behaviour tests** check the record against the reading it reports and the verdict against its
  truth table at every boundary.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners import lag_structure_verification as v
from gcpsig.controls.runners import level_locus_persistence_verification as persistence
from gcpsig.controls.runners import level_locus_verification as directional
from gcpsig.supervised.lag_structure import LagStructure

# ------------------------------------------------------------------------------ plan pins


class TestPlanPins:
    def test_geometry_seed_and_criteria(self) -> None:
        """The event count is §6.8.7's M = 467 and ten baselines an event since the owner's
        decision of 2026-12-08 (item 20 (a); 465 from 2026-12-03, amendment 2026-11-30, third
        entry); the recorded run drew 450 and 4,500 at its own commit, and its job's guard still
        pins those."""
        assert (v.SEED, v.T_SECONDS, v.N_EVENT, v.N_BASELINE, v.N_SIM, v.B_SHARES) == (
            2026091805,
            900,
            467,
            4670,
            200,
            100,
        )
        assert (v.MISREAD_MAX, v.RESOLUTION_MIN, v.FRESH_MAX_LABELLED) == (0.01, 0.50, 0.05)
        assert v.READING_CONSTANTS == (0.5, 1.96)

    def test_the_cells(self) -> None:
        f, d, s, n = v.Expect.FLAT, v.Expect.DECAYING, v.Expect.FRESH, v.Expect.NONE
        expected = [
            ("mixed_push_netvar_matched", "persistence", f, True),
            ("push_netvar_matched", "directional", f, True),
            ("push_0.1", "directional", f, True),
            ("coherence_rho_w_plus_mixed_push_equal", "persistence", f, True),
            ("coherence_rho_w_plus_mixed_push_double", "persistence", f, True),
            ("coherence_rho_w_plus_mixed_push_half", "persistence", f, False),
            ("mixed_push_rho_star_equivalent", "persistence", f, False),
            ("temporal_ar_0.02", "persistence", d, True),
            ("coherence_5rho_w_factor_ar_0.2", "persistence", d, False),
            ("coherence_rho_w_factor_ar_0.2", "persistence", d, False),
            ("coherence_rho_star", "persistence", s, False),
            ("coherence_rho_w", "persistence", s, False),
            ("coherence_5rho_w", "persistence", s, False),
            ("variance_inflation_1.03", "persistence", s, False),
            ("coherence_rho_w_factor_ar_0.5", "persistence", n, False),
            ("coherence_rho_w_factor_ar_0.9", "persistence", n, False),
        ]
        got = [(c.label, c.source, c.expect, c.resolution) for c in v.verification_plan()]
        assert got == expected


# ---------------------------------------------------------------------------------- reuse


class TestTheCellsAreTheEarlierVerificationsCells:
    def test_every_cell_resolves_to_exactly_one_committed_cell(self) -> None:
        for cell in v.verification_plan():
            plan = (
                directional.verification_plan()
                if cell.source == "directional"
                else persistence.verification_plan()
            )
            assert v.source_cell(cell) is not None
            assert [c.label for c in plan].count(cell.label) == 1

    def test_the_expectation_matches_the_source_generator(self) -> None:
        """Flat cells are pushes (with or without coherence); decaying ones carry an AR with
        φ ≤ 0.2; fresh ones have no temporal structure at all."""
        for cell in v.verification_plan():
            src = v.source_cell(cell)
            if cell.expect is v.Expect.FLAT:
                assert src.generator in ("push", "mixed_push", "coherence_plus_mixed_push")
                assert src.delta > 0.0
            elif cell.expect is v.Expect.DECAYING:
                assert src.generator in ("temporal_ar", "factor_ar") and 0.0 < src.phi <= 0.2
            elif cell.expect is v.Expect.FRESH:
                assert src.generator in ("coherence", "variance_inflation") and src.phi == 0.0

    def test_a_stale_reference_is_refused(self) -> None:
        with pytest.raises(KeyError):
            v.source_cell(v.Cell("no_such_cell", "persistence", v.Expect.FLAT))

    # Since round 5 (reuse R2) push and temporal AR are drawn by the shared ``trial_sums_for``
    # whichever module dispatches, so those two labels could not tell a wrong dispatch apart.
    # The factor-AR and blend cells are the persistence module's own (vacuity cut, round 7).
    @pytest.mark.parametrize(
        "label",
        [
            "push_netvar_matched",
            "temporal_ar_0.02",
            "coherence_rho_w_factor_ar_0.2",
            "coherence_rho_w_plus_mixed_push_equal",
        ],
    )
    def test_the_draw_is_the_source_runners_own(self, label: str) -> None:
        cell = next(c for c in v.verification_plan() if c.label == label)
        src = v.source_cell(cell)
        runner = directional if cell.source == "directional" else persistence
        seq = np.random.SeedSequence([1, 2, 3])
        ours = v.event_trial_sums(cell, n_windows=4, seed_seq=seq)
        theirs = runner.event_trial_sums(
            src, n_windows=4, seed_seq=np.random.SeedSequence([1, 2, 3])
        )
        np.testing.assert_array_equal(ours, theirs)


# ------------------------------------------------------------------------------- measure


class TestMeasureReplicate:
    def test_a_record_is_deterministic_and_internally_consistent(self) -> None:
        cell = v.verification_plan()[0]  # mixed_push_netvar_matched
        first = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        assert first == v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        # The readout ran at the headline τ_s: three lags.
        assert len(first["lag_excess"]) == 3 and len(first["lag_se"]) == 3
        g = first["lag_excess"]
        assert first["contrast"] == pytest.approx(g[2] - 0.5 * g[1], rel=1e-12)
        assert first["lag_decay_ratio"] == pytest.approx(g[2] / g[1], rel=1e-12)
        assert first["reading"] in {"flat", "decaying", "unresolved"}

    def test_the_record_carries_the_reading_under_test(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Wiring: the reading comes from the classifier module, not from a copy."""
        cell = v.verification_plan()[0]
        for structure in (LagStructure.FLAT, LagStructure.DECAYING):
            monkeypatch.setattr(v, "classify_lag_structure", lambda _r, s=structure: s)
            record = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
            assert record["reading"] == structure.value

    def test_the_seed_does_not_depend_on_the_hash_salt(self) -> None:
        code = (
            "from gcpsig.controls.runners import lag_structure_verification as v;"
            "print(v.replicate_seed_sequence(v.verification_plan()[7], 9).generate_state(2).tolist())"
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


def _records(label: str, *, n: int = 200, flat: int = 0, decaying: int = 0) -> list[dict[str, Any]]:
    readings = ["flat"] * flat + ["decaying"] * decaying + ["unresolved"] * (n - flat - decaying)
    return [
        {
            "cell": label,
            "replicate": i,
            "reading": reading,
            "persistence_share": 0.7,
            "lag_decay_ratio": 1.0,
            "contrast": 0.1,
            "contrast_se": 0.05,
        }
        for i, reading in enumerate(readings[:n])
    ]


def _all_passing() -> dict[str, list[dict[str, Any]]]:
    out = {}
    for c in v.verification_plan():
        if c.expect is v.Expect.FLAT:
            out[c.label] = _records(c.label, flat=150 if c.resolution else 0)
        elif c.expect is v.Expect.DECAYING:
            out[c.label] = _records(c.label, decaying=150 if c.resolution else 0)
        else:
            out[c.label] = _records(c.label)
    return out


class TestEvaluate:
    def test_a_clean_run_passes(self) -> None:
        verdict = v.evaluate(_all_passing())
        assert verdict.passed and verdict.failures == ()

    @pytest.mark.parametrize(("misread", "passes"), [(2, True), (3, False)])
    def test_misread_boundary_on_a_flat_cell(self, misread: int, passes: bool) -> None:
        records = _all_passing()
        records["mixed_push_rho_star_equivalent"] = _records(
            "mixed_push_rho_star_equivalent", decaying=misread
        )
        assert v.evaluate(records).passed is passes

    @pytest.mark.parametrize(("misread", "passes"), [(2, True), (3, False)])
    def test_misread_boundary_on_a_decaying_cell(self, misread: int, passes: bool) -> None:
        records = _all_passing()
        records["temporal_ar_0.02"] = _records("temporal_ar_0.02", decaying=150, flat=misread)
        assert v.evaluate(records).passed is passes

    @pytest.mark.parametrize(("resolved", "passes"), [(100, True), (99, False)])
    def test_resolution_boundary(self, resolved: int, passes: bool) -> None:
        records = _all_passing()
        records["push_netvar_matched"] = _records("push_netvar_matched", flat=resolved)
        assert v.evaluate(records).passed is passes

    def test_misread_only_cells_are_not_resolution_gated(self) -> None:
        records = _all_passing()
        for label in ("coherence_rho_w_plus_mixed_push_half", "coherence_rho_w_factor_ar_0.2"):
            records[label] = _records(label)
        assert v.evaluate(records).passed

    @pytest.mark.parametrize(
        ("flat", "decaying", "passes"), [(5, 5, True), (6, 5, False), (0, 11, False)]
    )
    def test_fresh_boundary_counts_both_labels(
        self, flat: int, decaying: int, passes: bool
    ) -> None:
        records = _all_passing()
        records["coherence_5rho_w"] = _records("coherence_5rho_w", flat=flat, decaying=decaying)
        assert v.evaluate(records).passed is passes

    def test_completeness(self) -> None:
        records = _all_passing()
        records["variance_inflation_1.03"] = _records("variance_inflation_1.03", n=199)
        assert not v.evaluate(records).passed

    def test_a_missing_gated_cell_fails(self) -> None:
        records = _all_passing()
        del records["coherence_rho_w_factor_ar_0.2"]
        assert not v.evaluate(records).passed

    def test_reported_cells_cannot_fail_the_verdict(self) -> None:
        records = _all_passing()
        records["coherence_rho_w_factor_ar_0.5"] = _records("coherence_rho_w_factor_ar_0.5", n=3)
        records["coherence_rho_w_factor_ar_0.9"] = _records(
            "coherence_rho_w_factor_ar_0.9", flat=100, decaying=100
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


class TestTheRecordCarriesTheLevelShareRegion:
    """Review S3 (chunk 5): the conjunct's removals must be computable from the records.

    A replicate is removed iff the level-share region holds and π ≥ 0.5; ``correlation_region``
    is false for every π ≥ 0.5 replicate, so without this field the owed run could not count the
    population §7.8-C2's reading applies to.
    """

    def test_the_field_is_the_shared_predicate(self, monkeypatch: pytest.MonkeyPatch) -> None:
        cell = next(c for c in v.verification_plan() if c.label.startswith("coherence"))
        for value in (True, False):
            monkeypatch.setattr(v, "in_level_share_region", lambda _r, value=value: value)
            record = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
            assert record["level_share_region"] is value


class TestTheCampaignsSurvivorsAtHead:
    """Closures for cr5's survivors in this module (``scripts/hpc/mutation/campaigns/README.md``).

    The gated criteria read only the reading counts; these are the reported numbers of the pinned
    run's records and summaries, which no test had read.
    """

    @pytest.mark.parametrize("cls", [v.Cell, v.VerificationVerdict])
    def test_every_record_is_frozen(self, cls: Any) -> None:
        assert cls.__dataclass_params__.frozen

    def test_the_lag_spread_is_the_result_s_covariance(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: each lag's SE is the root of its variance, and the lag-1/lag-2 correlation is
        their covariance over the product of the SEs, read off the Test-B result the record
        came from."""
        from gcpsig.supervised.test_b import run_test_b_on_features as real

        seen: list[Any] = []

        def capture(*args: Any, **kwargs: Any) -> Any:
            res = real(*args, **kwargs)
            seen.append(res)
            return res

        monkeypatch.setattr(v, "run_test_b_on_features", capture)
        record = v.measure_replicate(v.verification_plan()[0], 0, n_event=8, n_baseline=12)
        cov = np.asarray(seen[0].lag_excess_covariance, dtype=np.float64)
        sd = np.sqrt(np.diag(cov))
        np.testing.assert_allclose(record["lag_se"], sd, rtol=1e-12)
        assert record["lag12_corr"] == pytest.approx((cov / np.outer(sd, sd))[1, 2], rel=1e-12)

    def test_a_cell_summary_by_hand(self) -> None:
        """Four records: the persistent ones are those at a share of 0.5 or more (0.5 counts);
        the decay ratio's median skips the NaN (3.0, against a mean of 4.67); z is contrast over
        SE, (1, 2, 3, 2), whose 5/50/95% quantiles are 1.15, 2 and 2.85."""
        records = [
            {"reading": "flat", "persistence_share": 0.5, "lag_decay_ratio": 1.0, "contrast": 1.0, "contrast_se": 1.0},
            {"reading": "decaying", "persistence_share": 0.49, "lag_decay_ratio": float("nan"), "contrast": 2.0, "contrast_se": 1.0},
            {"reading": "flat", "persistence_share": 0.9, "lag_decay_ratio": 3.0, "contrast": 3.0, "contrast_se": 1.0},
            {"reading": "unresolved", "persistence_share": 0.2, "lag_decay_ratio": 10.0, "contrast": 4.0, "contrast_se": 2.0},
        ]  # fmt: skip
        s = v.summarise_cell(v.verification_plan()[0], records)
        assert s["n"] == 4 and s["n_persistent"] == 2
        assert s["reading"] == {"flat": 2, "decaying": 1, "unresolved": 1}
        assert s["reading_when_persistent"] == {"flat": 2, "decaying": 0, "unresolved": 0}
        assert s["lag_decay_ratio_median"] == 3.0
        assert s["contrast_z_quantiles"] == pytest.approx({"0.05": 1.15, "0.5": 2.0, "0.95": 2.85})

    def test_the_verdict_summarises_every_planned_cell(self) -> None:
        verdict = v.evaluate(_all_passing())
        assert [s["label"] for s in verdict.summaries] == [c.label for c in v.verification_plan()]
