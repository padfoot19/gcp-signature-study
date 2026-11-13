"""Tests for :mod:`gcpsig.controls.runners.xor_ablation`."""

from __future__ import annotations

import inspect
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.xor_ablation import (
    _SUBSTRATE_INDEX_MARGINAL_BIAS,
    _SUBSTRATE_INDEX_TEMPORAL_CORR,
    CONTROL_ID,
    DEFAULT_ALPHA,
    DEFAULT_AR_RHO,
    DEFAULT_MARGINAL_BIAS_P_OFFSET,
    DEFAULT_REJECTION_RATE_THRESHOLD,
    XorAblationResult,
    _seed_for_substrate_sim,
    _substrate_rejected,
    _xor_verdict,
    run_xor_ablation,
    write_xor_ablation_verdict,
)

# ---------------------------------------------------------------------------
# Pure verdict-logic tests (no simulations)
# ---------------------------------------------------------------------------


class TestXorVerdictLogic:
    def test_both_above_threshold_passes(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.95,
            temporal_correlation_rate=0.85,
            rejection_rate_threshold=0.80,
        )
        assert mb is True
        assert tc is True
        assert overall is True
        assert reasons == ()

    def test_marginal_bias_failure_only(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.50,
            temporal_correlation_rate=0.90,
            rejection_rate_threshold=0.80,
        )
        assert mb is False
        assert tc is True
        assert overall is False
        assert len(reasons) == 1
        assert "marginal-bias" in reasons[0]
        assert "0.500" in reasons[0]

    def test_temporal_correlation_failure_only(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.90,
            temporal_correlation_rate=0.60,
            rejection_rate_threshold=0.80,
        )
        assert mb is True
        assert tc is False
        assert overall is False
        assert len(reasons) == 1
        assert "temporal-correlation" in reasons[0]

    def test_both_fail(self) -> None:
        mb, tc, overall, reasons = _xor_verdict(
            marginal_bias_rate=0.30,
            temporal_correlation_rate=0.40,
            rejection_rate_threshold=0.80,
        )
        assert mb is False
        assert tc is False
        assert overall is False
        assert len(reasons) == 2

    def test_exact_threshold_counts_as_pass(self) -> None:
        # Boundary case: rate exactly equals threshold → passes.
        mb, tc, overall, _ = _xor_verdict(
            marginal_bias_rate=0.80,
            temporal_correlation_rate=0.80,
            rejection_rate_threshold=0.80,
        )
        assert mb is True
        assert tc is True
        assert overall is True


# ---------------------------------------------------------------------------
# The per-substrate rejection rule (pure, no simulations)
# ---------------------------------------------------------------------------


class TestSubstrateRejectionRule:
    """The level asymmetry that *is* the ablation.

    Substrate (i), a marginal bias, is visible at level 1 and is read there. Substrate
    (ii), a temporal correlation, has the null's level-1 mean by construction, and at
    the registered equal group sizes Test B's linear level-1 test reads only means, so
    it is read on levels 2..depth only. They are the loci the level decomposition must
    separate, not an XOR contrast: a mask erases both if the mechanism acts before it
    (amendment 2026-09-27). (This called (ii) what XOR "leaves standing", and before
    that "an XOR-cancelling structure"; review, chunk 3, C6 and conformance F1.)

    Until now the rule lived inline in `_run_substrate`, reachable only by running
    the whole control, and no test constrained it. The mutation campaign widened
    ``range(2, depth + 1)`` to ``range(1, depth + 1)`` — which lets the very
    blindness under test count as a detection, destroying the control's meaning —
    and the suite stayed green. Narrowing it to start at 3, or to stop a level
    short, likewise passed.

    Every case below is a p-value map chosen so that a single level carries the
    signal, which is what makes the range boundaries visible at all.
    """

    ALPHA = 0.05
    DEPTH = 4

    def _ps(self, significant_level: int | None) -> dict[int, float]:
        ps = dict.fromkeys(range(1, self.DEPTH + 1), 0.9)
        if significant_level is not None:
            ps[significant_level] = 0.001
        return ps

    def test_marginal_bias_reads_level_one_only(self) -> None:
        assert _substrate_rejected(
            self._ps(1), is_marginal_bias=True, depth=self.DEPTH, alpha=self.ALPHA
        )
        # A level-2 signal is not what substrate (i) claims, so it must not reject.
        assert not _substrate_rejected(
            self._ps(2), is_marginal_bias=True, depth=self.DEPTH, alpha=self.ALPHA
        )

    def test_substrate_ii_ignores_level_one(self) -> None:
        """The load-bearing case: level 1 alone must never reject substrate (ii)."""
        assert not _substrate_rejected(
            self._ps(1), is_marginal_bias=False, depth=self.DEPTH, alpha=self.ALPHA
        ), "substrate (ii) is level-1 blind by construction; reading level 1 defeats the ablation"

    @pytest.mark.parametrize("level", [2, 3, 4])
    def test_substrate_ii_reads_every_level_from_two_to_depth(self, level: int) -> None:
        """Both ends of the range: level 2 must be included and level ``depth`` reached."""
        assert _substrate_rejected(
            self._ps(level), is_marginal_bias=False, depth=self.DEPTH, alpha=self.ALPHA
        )

    def test_rejection_is_strict_at_alpha(self) -> None:
        at_alpha = dict.fromkeys(range(1, self.DEPTH + 1), self.ALPHA)
        assert not _substrate_rejected(
            at_alpha, is_marginal_bias=True, depth=self.DEPTH, alpha=self.ALPHA
        )
        assert not _substrate_rejected(
            at_alpha, is_marginal_bias=False, depth=self.DEPTH, alpha=self.ALPHA
        )


# ---------------------------------------------------------------------------
# Required-kwarg + input-validation behaviour
# ---------------------------------------------------------------------------


class TestRequiredKwargs:
    def test_c_phi_required(self) -> None:
        with pytest.raises(TypeError, match="c_phi"):
            run_xor_ablation()  # type: ignore[call-arg]

    def test_n_simulations_validated(self) -> None:
        with pytest.raises(ValueError, match="n_simulations"):
            run_xor_ablation(c_phi=1.0, n_simulations=0)

    def test_alpha_validated(self) -> None:
        with pytest.raises(ValueError, match="alpha"):
            run_xor_ablation(c_phi=1.0, alpha=1.5)

    def test_threshold_validated(self) -> None:
        with pytest.raises(ValueError, match="rejection_rate_threshold"):
            run_xor_ablation(c_phi=1.0, rejection_rate_threshold=0.0)

    def test_the_alpha_and_threshold_bounds_are_exclusive_and_half_open(self) -> None:
        """``0 < alpha < 1`` and ``0 < threshold <= 1`` — the ends, not just the middle.

        Only one side of each was covered, so the bounds could move: alpha = 1.0 must
        be refused and a threshold of exactly 1.0 must be accepted, and neither was
        pinned.
        """
        with pytest.raises(ValueError, match="alpha"):
            run_xor_ablation(c_phi=1.0, alpha=1.0)
        with pytest.raises(ValueError, match="alpha"):
            run_xor_ablation(c_phi=1.0, alpha=0.0)
        with pytest.raises(ValueError, match="rejection_rate_threshold"):
            run_xor_ablation(c_phi=1.0, rejection_rate_threshold=1.5)
        # The accepted side, a threshold of exactly 1.0, is
        # TestValidationAcceptsTheSmallestLegalInputs.test_a_threshold_of_exactly_one_is_accepted.
        # A case here passed n_event_paths=1, whose check runs first, so it never reached the
        # threshold check (review, chunk 3, linear M3).

    def test_each_path_count_is_checked_independently(self) -> None:
        """Under ``and`` instead of ``or``, one path is accepted if the other is fine."""
        with pytest.raises(ValueError, match="n_event_paths"):
            run_xor_ablation(c_phi=1.0, n_event_paths=1, n_baseline_paths=8)
        with pytest.raises(ValueError, match="n_event_paths"):
            run_xor_ablation(c_phi=1.0, n_event_paths=8, n_baseline_paths=1)


_MINIMAL: dict[str, object] = {
    "c_phi": 1.0,
    "n_simulations": 1,
    "B": 10,
    "depth": 4,
    "T_seconds": 30,
    "n_event_paths": 2,
    "n_baseline_paths": 2,
    "n_eggs_per_window": 3,
}


class TestValidationAcceptsTheSmallestLegalInputs:
    """The accepted side of every guard, which the rejection tests cannot reach.

    ``run_xor_ablation`` is validated only with inputs that must be refused, so each
    boundary can be tightened by one without a failure: ``n_simulations >= 2``,
    ``n_event_paths >= 3``, a threshold that stops just short of 1. A control that
    refuses a legal configuration fails closed rather than open, but it still fails,
    and Phase 6 gates the real-data analysis.

    A run at this geometry costs a few hundredths of a second, so the accepted side
    is cheap to assert directly rather than by proxy.
    """

    def test_the_minimal_geometry_runs(self) -> None:
        result = run_xor_ablation(**_MINIMAL)  # type: ignore[arg-type]
        assert 0.0 <= result.marginal_bias_level_1_rejection_rate <= 1.0

    def test_a_threshold_of_exactly_one_is_accepted(self) -> None:
        """``0 < threshold <= 1`` is half-open at the top, so 1.0 is inside it."""
        result = run_xor_ablation(rejection_rate_threshold=1.0, **_MINIMAL)  # type: ignore[arg-type]
        assert result.config_echo["rejection_rate_threshold"] == 1.0
        # ...and anything past 1 is out, including values close enough that a
        # loosened bound would still swallow them.
        with pytest.raises(ValueError, match="rejection_rate_threshold"):
            run_xor_ablation(rejection_rate_threshold=1.05, **_MINIMAL)  # type: ignore[arg-type]

    def test_an_alpha_just_under_one_is_accepted(self) -> None:
        result = run_xor_ablation(alpha=0.99, **_MINIMAL)  # type: ignore[arg-type]
        assert result.config_echo["alpha"] == 0.99

    def test_the_default_seed_path_is_exercised(self) -> None:
        """``seed=None`` must take the RNG_SEED branch, not fall through to ``int(None)``.

        Every other call here passes no seed either, but they all raise before the
        seed is resolved — so the default branch was never executed by a test that
        reached it.
        """
        without = run_xor_ablation(**_MINIMAL)  # type: ignore[arg-type]
        explicit = run_xor_ablation(seed=RNG_SEED, **_MINIMAL)  # type: ignore[arg-type]
        assert without.marginal_bias_level_1_rejection_rate == pytest.approx(
            explicit.marginal_bias_level_1_rejection_rate
        ), "omitting the seed must be the same as passing RNG_SEED"
        other = run_xor_ablation(seed=RNG_SEED + 1, **_MINIMAL)  # type: ignore[arg-type]
        assert other.config_echo["seed"] != without.config_echo["seed"]
        # The rates above are 0.0 at every seed (B = 10: the smallest p is 1/11 > α), so they
        # cannot tell RNG_SEED from any other default; the echo can (vacuity lens V6, mutant P3).
        assert without.config_echo["seed"] == RNG_SEED


class TestPreRegDefaults:
    def test_defaults_match_doc(self) -> None:
        # The runner's defaults are documented in the docstring and
        # in phase6_diagnostics.md; pin them here so the lock-in
        # audit step can rely on them being stable. The 0.80 threshold is
        # registered (§6.8 item 4).
        assert CONTROL_ID == "§6.8.4"
        assert DEFAULT_REJECTION_RATE_THRESHOLD == 0.80

    def test_the_magnitudes_are_the_registered_grid_points(self) -> None:
        """Amendment 2026-10-01: the values §6.8 item 4 and Appendix A register.

        Oracle: the amendment's two numbers, written out, and the grid they were read from —
        k = 31 of {0.05·2^(−k/4)} and k = 11 of {0.5·2^(−k/4)}, computed as the edge driver
        computes them, so a registered value off the grid (or a transposed k) fails.
        """
        assert DEFAULT_MARGINAL_BIAS_P_OFFSET == 0.00023226701464896897
        assert DEFAULT_AR_RHO == 0.07432544468767006
        assert DEFAULT_MARGINAL_BIAS_P_OFFSET == 0.05 / 2.0 ** (31 / 4)
        assert DEFAULT_AR_RHO == 0.5 / 2.0 ** (11 / 4)

    def test_the_signature_defaults_are_pinned_too(self) -> None:
        """The module constants were pinned; the defaults in the signature were not.

        These are the values a production invocation actually gets, and one of them
        is a standing prohibition: CLAUDE.md's do-not list says *do not use
        B < 10,000 for any pre-registered permutation test*. Nothing checked it here
        — ``B: int = 10_000`` could become 9_999 with the suite green — so the rule
        was enforced by convention rather than by the suite.
        """
        defaults = {
            p.name: p.default
            for p in inspect.signature(run_xor_ablation).parameters.values()
            if p.default is not inspect.Parameter.empty
        }
        assert defaults["B"] == 10_000, "pre-registered permutation count"
        assert defaults["depth"] == 5
        assert defaults["T_seconds"] == 900
        # The resolution rule's floor at the 0.80 threshold: 100 × 0.8 / 0.2 (amendment 2026-09-25,
        # eighth entry). It was 200.
        assert defaults["n_simulations"] == 400
        assert defaults["n_event_paths"] == 20
        assert defaults["n_baseline_paths"] == 20
        # The registered geometry's N_cal (§6.8.7; amendment 2026-09-26, fifth entry). It was
        # power_sweep's five, which nothing registered and at which the grid tops sat ~100× and
        # ~10× above the detection edge (review, chunk 3, K3).
        assert defaults["n_eggs_per_window"] == 30
        assert defaults["sub_window_tau"] == 3
        assert defaults["alpha"] == DEFAULT_ALPHA == 0.05

    def test_the_two_substrates_draw_from_independent_seed_streams(self) -> None:
        """Distinct substrate indices, and distinct entropy — the point of having them.

        ``_SUBSTRATE_INDEX_MARGINAL_BIAS`` and ``_SUBSTRATE_INDEX_TEMPORAL_CORR`` enter
        the SeedSequence entropy vector so the two substrates get independent
        randomness. Nothing asserted they differ, so collapsing them to the same value
        — which makes both substrates replay one stream, and the ablation compare a
        run against itself — left the suite green.
        """
        assert _SUBSTRATE_INDEX_MARGINAL_BIAS != _SUBSTRATE_INDEX_TEMPORAL_CORR
        common = {"master_seed": 12345, "control_salt": 999, "sim_index": 0}
        mb = _seed_for_substrate_sim(substrate_index=_SUBSTRATE_INDEX_MARGINAL_BIAS, **common)
        tc = _seed_for_substrate_sim(substrate_index=_SUBSTRATE_INDEX_TEMPORAL_CORR, **common)
        assert not np.array_equal(
            mb.generate_state(8, dtype=np.uint32), tc.generate_state(8, dtype=np.uint32)
        ), "the two substrates must not share a randomness stream"

    def test_the_construction_echo_tracks_the_sub_window_setting(self) -> None:
        """``sub_window_tau`` picks m=1 vs m>1, and both the echo and the branch read it.

        The whole-window path (``run_test_b``) validates ``T_seconds`` against the
        pre-registered set in `pre_registration.md` §5.3, which the sub-path feature entry
        does not — it treats T as metadata — so this case needs a legal window length
        rather than the minimal one used above. The raise pins that asymmetry. (This had
        the two sides the wrong way round; review, chunk 3, C8.)
        """
        with pytest.raises(ValueError):
            run_xor_ablation(sub_window_tau=None, **_MINIMAL)  # type: ignore[arg-type]
        geometry = {**_MINIMAL, "T_seconds": 60}
        whole = run_xor_ablation(sub_window_tau=None, **geometry)  # type: ignore[arg-type]
        assert whole.config_echo["sub_window_tau"] is None
        assert "m=1" in whole.config_echo["construction"]
        sub = run_xor_ablation(sub_window_tau=10, **geometry)  # type: ignore[arg-type]
        assert sub.config_echo["sub_window_tau"] == 10
        assert "tau_s=10s" in sub.config_echo["construction"]

    # Left alive knowingly: the `generate_state(1, dtype=np.uint32)[0]` family. For a
    # given SeedSequence the first word of `generate_state(2)` equals the only word of
    # `generate_state(1)`, and for a one-element array `[0]` and `[-1]` are the same
    # element — so those mutants cannot change the value drawn. They are equivalent.


def _load_edge_driver() -> Any:
    import importlib.util

    repo = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "study1_xor_edge_grid", repo / "scripts" / "study1_xor_edge.py"
    )
    assert spec is not None and spec.loader is not None
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver


class TestTheEdgeGrid:
    """The edge driver measures the grid §6.8 item 4 registers, and nothing else.

    Oracle: Appendix A's "§6.8.4 substrate magnitudes" row, (i) on {0.05·2^(−k/4)} and (ii) on
    {0.5·2^(−k/4)} (amendment 2026-09-28, third entry), written here as literals. The driver
    reads the runner's grid constants, not its defaults, which since amendment 2026-10-01 are the
    registered magnitudes: a grid read from them would have moved when they were registered.
    """

    def test_the_grid_is_appendix_as_quarter_octave_grid(self) -> None:
        grid = _load_edge_driver().grid()
        assert [k for k, _, _ in grid] == list(range(49))
        for k, p_offset, rho in grid:
            assert p_offset == pytest.approx(0.05 * 2.0 ** (-k / 4), rel=1e-14)
            assert rho == pytest.approx(0.5 * 2.0 ** (-k / 4), rel=1e-14)

    def test_its_octave_points_are_the_factor_2_runs_grid_exactly(self) -> None:
        """Every fourth point is Atlas 1012849's grid point, bit for bit.

        The diagnostics record reads the re-run's octave points against that run's rates on the
        same seed (``docs/phase6_diagnostics.md`` 2026-09-28, fourth entry). That comparison
        means something only if the magnitudes are the same floats.
        """
        grid = _load_edge_driver().grid()
        for j in range(13):
            _, p_offset, rho = grid[4 * j]
            assert p_offset == 0.05 / 2.0**j
            assert rho == 0.5 / 2.0**j

    def test_the_selection_is_the_smallest_magnitude_reaching_the_target(self) -> None:
        """The edge run's single-draw selector: the smallest grid point whose rate *reaches* 0.90.

        §6.8 item 4's rule reads the rate pooled over 2,400 simulations since amendment 2026-10-01,
        which this selector did not compute (the ``scripts/`` round, chunk 3, lens 1, K5); its
        "reaches" is the rule's, so 0.90 itself counts.
        """
        smallest = _load_edge_driver().smallest_reaching
        points = [(0.4, 1.0), (0.2, 0.90), (0.1, 0.8925), (0.05, 0.3)]
        assert smallest(points, 0.90) == 0.2
        assert smallest(points, 0.95) == 0.4
        assert smallest(points, 1.01) is None

    def test_the_selection_reads_the_whole_curve_in_either_order(self) -> None:
        """Oracle: the driver's "read off the whole curve, not off a descent that stops early". A
        curve that dips and recovers tells the minimum apart from a first crossing and from the
        last point in list order; a monotone descending one cannot (lens 7, V8)."""
        smallest = _load_edge_driver().smallest_reaching
        points = [(0.4, 1.0), (0.2, 0.85), (0.1, 0.95), (0.05, 0.3)]
        assert smallest(points, 0.90) == 0.1
        assert smallest(points[::-1], 0.90) == 0.1

    def test_the_seed_is_the_recorded_one_and_not_the_verdicts(self) -> None:
        """Oracle: the master seed ``docs/phase6_diagnostics.md`` 2026-10-01 records, and the
        driver's reason for it: a curve on the verdict's draws would make the verdict a replay."""
        seed = _load_edge_driver().edge_seed()
        assert seed == 2415238380
        assert seed != RNG_SEED


# ---------------------------------------------------------------------------
# End-to-end small sweep (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestEndToEndSmallSweep:
    """Real run of run_xor_ablation on a small grid.

    With T_seconds=60, depth=4 and n_simulations=30 the runner takes
    about 4 s on one CPU at the default N_cal = 30 eggs (measured
    2026-09-26; it said ~30 s). The directional claims should be detected:
    marginal_bias level-1 rejection rate should be high (the
    cumulative drift is unmistakable at p_offset=0.05 over T=60),
    and the temporal-correlation level-2+ rejection rate should
    also be high (AR(1) at rho=0.7 inflates higher-order signature
    levels noticeably). We assert that both substrates' rejection
    rates are well above the noise floor; we do **not** require
    rate >= 0.80 here, since the sample sizes are small and the
    test is a smoke test of the wiring, not of the production
    calibration.
    """

    def test_directional_claims_detected_on_small_sweep(self) -> None:
        result = run_xor_ablation(
            c_phi=1.0,
            depth=4,
            T_seconds=60,
            n_simulations=30,
            B=300,
            n_event_paths=20,
            n_baseline_paths=20,
            marginal_bias_p_offset=0.05,
            ar_rho=0.7,
            seed=20_260_514,
        )
        assert isinstance(result, XorAblationResult)
        assert result.control_id == CONTROL_ID
        assert result.n_simulations == 30
        # Marginal-bias substrate: level-1 detection should be near 100%
        # at p_offset=0.05, T=60, n_paths=20. We require >= 0.50 as a
        # generous floor that the wiring works.
        assert result.marginal_bias_level_1_rejection_rate >= 0.50, (
            f"marginal_bias_level_1_rejection_rate = "
            f"{result.marginal_bias_level_1_rejection_rate} too low"
        )
        # Temporal-correlation substrate: AR(1)(rho=0.7) over T=60
        # produces a measurable level-2+ signal. Require >= 0.50.
        assert result.temporal_correlation_higher_levels_rejection_rate >= 0.50, (
            f"temporal_correlation_higher_levels_rejection_rate = "
            f"{result.temporal_correlation_higher_levels_rejection_rate} too low"
        )
        # Echoed substrate parameters round-trip.
        assert result.marginal_bias_p_offset == 0.05
        assert result.ar_rho == 0.7


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestReproducibility:
    def test_same_seed_same_rates(self) -> None:
        kwargs: dict[str, object] = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "marginal_bias_p_offset": 0.05,
            "ar_rho": 0.5,
            "seed": 42,
        }
        a = run_xor_ablation(**kwargs)  # type: ignore[arg-type]
        b = run_xor_ablation(**kwargs)  # type: ignore[arg-type]
        assert a.marginal_bias_level_1_rejection_rate == b.marginal_bias_level_1_rejection_rate
        assert (
            a.temporal_correlation_higher_levels_rejection_rate
            == b.temporal_correlation_higher_levels_rejection_rate
        )
        assert a.passed == b.passed


# ---------------------------------------------------------------------------
# Verdict JSON round-trip
# ---------------------------------------------------------------------------


def _toy_passing_result() -> XorAblationResult:
    """Constructed result for serialisation tests — no sims run."""
    criterion = {
        "name": f"{CONTROL_ID} XOR-ablation directional check",
        "passed": True,
        "marginal_bias": {"rejection_rate": 0.95, "passed": True},
        "temporal_correlation": {"rejection_rate": 0.85, "passed": True},
        "failure_reasons": [],
    }
    return XorAblationResult(
        control_id=CONTROL_ID,
        marginal_bias_level_1_rejection_rate=0.95,
        temporal_correlation_higher_levels_rejection_rate=0.85,
        temporal_correlation_level_1_rejection_rate=0.05,
        marginal_bias_passed=True,
        temporal_correlation_passed=True,
        passed=True,
        n_simulations=30,
        alpha=0.05,
        marginal_bias_p_offset=0.05,
        ar_rho=0.5,
        criterion=criterion,
        config_echo={
            "c_phi": 1.0,
            "depth": 5,
            "T_seconds": 900,
            "rejection_rate_threshold": 0.80,
        },
    )


class TestVerdictJSON:
    def test_passing_result_round_trips(self, tmp_path: Path) -> None:
        path = tmp_path / "xor.json"
        write_xor_ablation_verdict(
            _toy_passing_result(),
            path,
            git_commit="abcd",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            notes="round-trip test",
        )
        loaded = json.loads(path.read_text())
        assert loaded["control_id"] == CONTROL_ID
        r = loaded["result"]
        assert r["passed"] is True
        assert r["marginal_bias_passed"] is True
        assert r["temporal_correlation_passed"] is True
        assert r["marginal_bias_level_1_rejection_rate"] == 0.95
        assert r["temporal_correlation_higher_levels_rejection_rate"] == 0.85
        assert r["marginal_bias_p_offset"] == 0.05
        assert r["ar_rho"] == 0.5

    def test_failing_result_round_trips(self, tmp_path: Path) -> None:
        # A failing result must keep the per-substrate booleans
        # machine-readable in the JSON; the §10 demotion logic will
        # read those.
        criterion = {"failure_reasons": ["marginal-bias rate too low"]}
        failing = XorAblationResult(
            control_id=CONTROL_ID,
            marginal_bias_level_1_rejection_rate=0.50,
            temporal_correlation_higher_levels_rejection_rate=0.85,
            temporal_correlation_level_1_rejection_rate=0.05,
            marginal_bias_passed=False,
            temporal_correlation_passed=True,
            passed=False,
            n_simulations=30,
            alpha=0.05,
            marginal_bias_p_offset=0.01,
            ar_rho=0.5,
            criterion=criterion,
            config_echo={
                "c_phi": 1.0,
                "rejection_rate_threshold": 0.80,
            },
        )
        path = tmp_path / "fail.json"
        write_xor_ablation_verdict(
            failing,
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        loaded = json.loads(path.read_text())
        r = loaded["result"]
        assert r["passed"] is False
        assert r["marginal_bias_passed"] is False
        assert r["temporal_correlation_passed"] is True

    def test_overwrite_refusal(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_xor_ablation_verdict(
            _toy_passing_result(),
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        with pytest.raises(FileExistsError):
            write_xor_ablation_verdict(
                _toy_passing_result(),
                path,
                git_commit="abc",
                timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            )


# ---------------------------------------------------------------------------
# Sanity guard: the runner doesn't accidentally swap substrates
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestSubstrateIndependence:
    """``ar_rho`` reaches substrate (ii) only, and the two substrates draw from separate streams.

    This compared marginal-bias *rates* at two ρ, which sat at 1.0 at every seed and even at a
    tenth of the offset, so ρ leaking into (i)'s magnitude or seed passed, and so did (i) drawing
    on (ii)'s seed stream (vacuity lens V3, mutants P4a, P4b, P6). Oracle: with Test B stubbed,
    the features each call receives, compared exactly.
    """

    @staticmethod
    def _fed(monkeypatch: pytest.MonkeyPatch, ar_rho: float) -> list[tuple[Any, Any]]:
        import gcpsig.controls.runners.xor_ablation as xor

        seen: list[tuple[Any, Any]] = []

        def stub(event: Any, baseline: Any, **kwargs: Any) -> Any:
            seen.append((np.array(event), np.array(baseline)))
            return type("R", (), {"level_p_values_unadjusted": dict.fromkeys(range(1, 5), 0.5)})()

        monkeypatch.setattr(xor, "run_test_b_on_features", stub)
        run_xor_ablation(**{**_MINIMAL, "n_simulations": 2}, ar_rho=ar_rho, sub_window_tau=3)  # type: ignore[arg-type]
        return seen

    def test_ar_rho_reaches_only_substrate_ii(self, monkeypatch: pytest.MonkeyPatch) -> None:
        lo, hi = self._fed(monkeypatch, 0.1), self._fed(monkeypatch, 0.8)
        assert len(lo) == len(hi) == 4  # (i)'s two simulations, then (ii)'s two
        for k in (0, 1):  # substrate (i): the same draws whatever ar_rho is
            np.testing.assert_array_equal(lo[k][0], hi[k][0])
            np.testing.assert_array_equal(lo[k][1], hi[k][1])
        assert not np.array_equal(lo[2][0], hi[2][0])  # the mirror: ar_rho does reach (ii)
        for k in (0, 1):  # separate streams: (i)'s baselines are not (ii)'s
            assert not np.array_equal(lo[k][1], lo[2 + k][1])


@pytest.mark.parametrize("tau", [None, 3])
def test_test_b_runs_at_the_echoed_b(monkeypatch: pytest.MonkeyPatch, tau: int | None) -> None:
    """Every Test-B call receives the B the verdict echoes, on both constructions.

    The gate audits the echoed B; B → 50 at the Test-B call left the suite green (vacuity lens
    V1, mutant P17).
    """
    import gcpsig.controls.runners.xor_ablation as xor

    got: list[int] = []

    def stub(*args: Any, **kwargs: Any) -> Any:
        got.append(kwargs["B"])
        return type("R", (), {"level_p_values_unadjusted": dict.fromkeys(range(1, 5), 0.5)})()

    monkeypatch.setattr(xor, "run_test_b", stub)
    monkeypatch.setattr(xor, "run_test_b_on_features", stub)
    result = run_xor_ablation(**{**_MINIMAL, "T_seconds": 60, "B": 97}, sub_window_tau=tau)  # type: ignore[arg-type]
    assert got == [97, 97]
    assert result.config_echo["B"] == 97


# ---------------------------------------------------------------------------
# What the verdict reads: c, the unadjusted p-values, the level of each substrate
# ---------------------------------------------------------------------------


def test_the_verdict_does_not_depend_on_c(monkeypatch: pytest.MonkeyPatch) -> None:
    """§6.8.4 names no c because its verdict cannot depend on it (amendment 2026-09-25, eighth entry).

    φ-scaling multiplies level n by cⁿ, and a per-level permutation p-value is invariant to that
    rescaling in ℝ; the criterion reads only those. On identical draws at two values of c, every
    unadjusted per-level p-value and the verdict must agree. Since amendment 2026-11-13 the
    FWER-adjusted p-values are taken on standardised level statistics and agree too; until then
    they were asserted to differ, as what a criterion that came to depend on c would read. The
    per-level statistics themselves still scale with c and are asserted to differ, so the fixture
    shows c reaching Test B.

    Both c are powers of two, where the invariance is bit-exact in float64. At other c an exact
    ℝ tie at level 1 can fall either side of the observed statistic, moving a p-value by one
    count, so exact equality is not the contract there (amendment 2026-09-27, second entry;
    review, chunk 3, linear L1). This compared 0.5 with 1.5. At this geometry that moved 0 of 960
    p-values over 30 seeds (linear pass B), so the change follows the contract; it was not rescuing
    a fragile test.
    """
    import gcpsig.controls.runners.xor_ablation as xor

    captured: dict[float, list[Any]] = {}
    from gcpsig.supervised.test_b import run_test_b_on_features as real

    def spy(*args: Any, **kwargs: Any) -> Any:
        result = real(*args, **kwargs)
        captured.setdefault(kwargs["c_phi"], []).append(result)
        return result

    monkeypatch.setattr(xor, "run_test_b_on_features", spy)
    verdicts = {  # weak effects, so the p-values are off their floor
        c: run_xor_ablation(
            c_phi=c,
            T_seconds=60,
            depth=4,
            n_simulations=4,
            B=200,
            seed=11,
            marginal_bias_p_offset=0.004,
            ar_rho=0.05,
        )
        for c in (0.5, 2.0)
    }
    low, high = captured[0.5], captured[2.0]
    assert len(low) == len(high) == 8  # two substrates × four simulations
    assert [r.level_p_values_unadjusted for r in low] == [r.level_p_values_unadjusted for r in high]
    assert [r.level_p_values for r in low] == [r.level_p_values for r in high]
    assert [r.level_mmd_squared for r in low] != [r.level_mmd_squared for r in high]
    for field in ("passed", "marginal_bias_level_1_rejection_rate",
                  "temporal_correlation_higher_levels_rejection_rate"):  # fmt: skip
        assert getattr(verdicts[0.5], field) == getattr(verdicts[2.0], field)


class _OnlyUnadjusted:
    """A Test-B result that yields its unadjusted per-level p-values and nothing else."""

    def __init__(self, result: Any) -> None:
        self._unadjusted = result.level_p_values_unadjusted

    @property
    def level_p_values_unadjusted(self) -> Any:
        return self._unadjusted

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"§6.8.4's verdict read {name!r}, a Test-B field that moves with c")


@pytest.mark.parametrize("tau", [None, 3])
def test_the_verdict_reads_only_the_unadjusted_p_values(
    monkeypatch: pytest.MonkeyPatch, tau: int | None
) -> None:
    """The structural half of "§6.8.4 names no c" (review, chunk 3, C4).

    ``test_the_verdict_does_not_depend_on_c`` shows the adjusted p-values move with c, so a
    criterion reading them fails it. The level shares move with c too (about 100× between
    c = 0.5 and 1.5), but a share criterion whose cut the shares never cross on its draws gave
    equal verdicts, and survived it. Here every Test-B result the runner sees exposes only the
    unadjusted p-values, so a criterion — or a reported quantity — reading any other field errors,
    on both constructions.
    """
    import gcpsig.controls.runners.xor_ablation as xor
    from gcpsig.supervised.test_b import run_test_b, run_test_b_on_features

    calls: list[int] = []

    def wrap(real: Any) -> Any:
        def spy(*args: Any, **kwargs: Any) -> _OnlyUnadjusted:
            calls.append(1)
            return _OnlyUnadjusted(real(*args, **kwargs))

        return spy

    monkeypatch.setattr(xor, "run_test_b", wrap(run_test_b))
    monkeypatch.setattr(xor, "run_test_b_on_features", wrap(run_test_b_on_features))
    result = run_xor_ablation(
        c_phi=1.0,
        T_seconds=60,
        depth=4,
        n_simulations=2,
        B=50,
        n_event_paths=3,
        n_baseline_paths=3,
        n_eggs_per_window=3,
        seed=5,
        sub_window_tau=tau,
    )
    assert len(calls) == 4  # two substrates × two simulations, every one through the proxy
    assert isinstance(result, XorAblationResult)


@pytest.mark.parametrize(("B", "exempt"), [(10_000, False), (9_999, True), (100, True)])
@pytest.mark.parametrize("tau", [None, 3])
def test_only_a_run_below_the_locked_b_is_exempted(
    monkeypatch: pytest.MonkeyPatch,
    B: int,  # noqa: N803
    exempt: bool,
    tau: int | None,
) -> None:
    """A run at the locked B is not labelled exploratory, on both constructions (review, chunk 3, C7).

    Both calls passed a constant exploratory reason, "shape comparison, not a verdict", which
    mislabelled a registered run at every B. While B passes through unchanged the label cannot
    make the floor guard raise, and the lock-in gate's B audit is the floor's enforcement (seams
    S4); the ``None`` label at the locked B keeps Test B's own guard armed against a B that
    drifts between the echo and the call (vacuity lens V1). ``test_test_b_runs_at_the_echoed_b``
    pins the pass-through.
    """
    import gcpsig.controls.runners.xor_ablation as xor

    reasons: list[str | None] = []

    def stub(*args: Any, **kwargs: Any) -> Any:
        reasons.append(kwargs["exploratory_reason"])
        return _OnlyUnadjusted(
            type("R", (), {"level_p_values_unadjusted": dict.fromkeys(range(1, 5), 0.5)})()
        )

    monkeypatch.setattr(xor, "run_test_b", stub)
    monkeypatch.setattr(xor, "run_test_b_on_features", stub)
    run_xor_ablation(**{**_MINIMAL, "T_seconds": 60, "B": B}, sub_window_tau=tau)  # type: ignore[arg-type]
    assert len(reasons) == 2
    assert all((r is not None) is exempt for r in reasons)


def test_the_level_one_rate_on_ii_is_reported_and_gates_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Substrate (ii)'s level-1 rate is recorded, and the verdict ignores it.

    Amendment 2026-09-26 (sixth entry): the mechanism that removed "level-1 null on (ii)" was
    false (a linear kernel sees only means at level 1), so the rate is reported. Oracle: stubbed
    Test-B results whose level-1 p-value is chosen per call — (ii)'s level 1 rejects in every
    simulation while its levels ≥ 2 do too, and (i) passes. The rate must read 1.0 and the
    verdict must still pass; with (ii)'s level 1 never rejecting, the rate must read 0.0 and the
    verdict be unchanged.
    """
    import gcpsig.controls.runners.xor_ablation as xor

    def run_with(level_1_p_on_ii: float) -> XorAblationResult:
        calls = [0]

        def stub(*args: Any, **kwargs: Any) -> Any:
            calls[0] += 1
            on_ii = calls[0] > 2  # (i)'s two simulations run first, then (ii)'s
            ps = {1: level_1_p_on_ii if on_ii else 0.001, 2: 0.001, 3: 0.9, 4: 0.9}
            return type("R", (), {"level_p_values_unadjusted": ps})()

        monkeypatch.setattr(xor, "run_test_b_on_features", stub)
        return run_xor_ablation(**{**_MINIMAL, "n_simulations": 2}, sub_window_tau=3)  # type: ignore[arg-type]

    rejecting, silent = run_with(0.001), run_with(0.9)
    assert rejecting.temporal_correlation_level_1_rejection_rate == 1.0
    assert silent.temporal_correlation_level_1_rejection_rate == 0.0
    assert rejecting.criterion["temporal_correlation"]["level_1_rejection_rate"] == 1.0
    assert rejecting.passed is silent.passed is True
    assert rejecting.criterion["failure_reasons"] == silent.criterion["failure_reasons"] == []


@pytest.mark.parametrize("c_phi", [float("nan"), float("inf"), float("-inf")])
def test_a_non_finite_c_is_refused_at_entry(monkeypatch: pytest.MonkeyPatch, c_phi: float) -> None:
    """§6.8.4 names no c because its verdict is invariant to *finite* c (review, chunk 3, I1).

    A non-finite c made every level's p-value the floor, and the control passed at 1.00 / 1.00 on
    substrates carrying nothing, while the gate, which audits no c, could not see it. Refused at
    entry, before any Test B runs.
    """
    import gcpsig.controls.runners.xor_ablation as xor

    calls: list[int] = []
    monkeypatch.setattr(xor, "run_test_b_on_features", lambda *a, **k: calls.append(1))
    with pytest.raises(ValueError):
        run_xor_ablation(**{**_MINIMAL, "c_phi": c_phi}, sub_window_tau=3)  # type: ignore[arg-type]
    assert calls == []


@pytest.mark.parametrize("c_phi", [0.0, -0.0, -0.5])
def test_a_non_positive_c_is_refused_at_entry(
    monkeypatch: pytest.MonkeyPatch, c_phi: float
) -> None:
    """φ_n = cⁿ rescales a level only while c > 0 (the ``scripts/`` round, chunk 3, lens 3, I3).

    At c = 0 every level's statistic is 0 and every p-value 1, so the control failed on
    substrates that carry the effect (rates 0.00 / 0.00 at n = 10), and the gate, which audits no
    c for §6.8.4, would have read that FAIL. Refused at entry, before any Test B runs.
    """
    import gcpsig.controls.runners.xor_ablation as xor

    calls: list[int] = []
    monkeypatch.setattr(xor, "run_test_b_on_features", lambda *a, **k: calls.append(1))
    with pytest.raises(ValueError):
        run_xor_ablation(**{**_MINIMAL, "c_phi": c_phi}, sub_window_tau=3)  # type: ignore[arg-type]
    assert calls == []


@pytest.mark.parametrize(
    "bad",
    [
        {"ar_rho": 1.0},
        {"ar_rho": float("nan")},
        {"ar_rho": -1.5},
        {"marginal_bias_p_offset": 0.7},
    ],
)
def test_an_out_of_range_magnitude_is_refused_before_any_test_b(
    monkeypatch: pytest.MonkeyPatch, bad: dict[str, float]
) -> None:
    """Substrate (ii)'s generator was built only after substrate (i)'s whole loop (linear L5).

    At the registered count an out-of-range ``ar_rho`` cost 400 Test-B runs at B = 10,000 before
    the refusal; the ``p_offset`` row is the sibling that was already refused at entry.
    """
    import gcpsig.controls.runners.xor_ablation as xor

    calls: list[int] = []

    def test_b(*_: Any, **__: Any) -> Any:
        # A well-formed result, so a late refusal fails on the spy below, not on a stub that
        # has no p-values (linear pass B, carried item 1).
        calls.append(1)
        return SimpleNamespace(level_p_values_unadjusted=dict.fromkeys(range(1, 5), 0.5))

    monkeypatch.setattr(xor, "run_test_b_on_features", test_b)
    with pytest.raises(ValueError):
        run_xor_ablation(**{**_MINIMAL, "n_simulations": 3, **bad}, sub_window_tau=3)  # type: ignore[arg-type]
    assert calls == []


def test_substrate_i_is_read_at_level_one_through_the_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Substrate (i)'s level, pinned at the call site, not only in ``_substrate_rejected``.

    Every Test-B result is blind at level 1 and rejects at levels 2–4. Read at level 1, as
    §6.8 item 4 requires, (i) never rejects. A call site passing ``is_marginal_bias=False`` for
    (i) left the suite green (review, chunk 3, I4, mutant M3).
    """
    import gcpsig.controls.runners.xor_ablation as xor

    def blind_level_one(*args: Any, **kwargs: Any) -> Any:
        return type(
            "R", (), {"level_p_values_unadjusted": {1: 0.9, 2: 0.001, 3: 0.001, 4: 0.001}}
        )()

    monkeypatch.setattr(xor, "run_test_b_on_features", blind_level_one)
    result = run_xor_ablation(**{**_MINIMAL, "n_simulations": 2}, sub_window_tau=3)  # type: ignore[arg-type]
    assert result.marginal_bias_level_1_rejection_rate == 0.0
    assert result.temporal_correlation_higher_levels_rejection_rate == 1.0
    assert result.marginal_bias_passed is False and result.passed is False


@pytest.mark.parametrize("generator_name", ["null", "marginal_bias", "temporal_correlation"])
def test_the_feature_is_read_through_window_network_z_series(
    monkeypatch: pytest.MonkeyPatch, generator_name: str
) -> None:
    """§5.1 steps 1–2 reach §6.8.4 through the path the primary reads (review, chunk 3, reuse R1).

    Oracle: level 1's value channels are the mean sub-path increment, linear in the series, so
    doubling ``Window.network_z_series`` doubles them. The builder was a copy of that path's
    steps, which a change at ``network_z_series`` never reached.
    """
    import gcpsig.controls.runners.xor_ablation as xor
    from gcpsig.controls.synthetic import (
        BinomialNullGenerator,
        MarginalBiasGenerator,
        TemporalCorrelationGenerator,
        TrialSumGenerator,
    )
    from gcpsig.paths.window import Window

    generators: dict[str, TrialSumGenerator] = {
        "null": BinomialNullGenerator(),
        "marginal_bias": MarginalBiasGenerator(p_offset=0.05),
        "temporal_correlation": TemporalCorrelationGenerator(rho=0.5),
    }
    generator = generators[generator_name]
    kw: dict[str, Any] = {
        "n_paths": 2,
        "T_seconds": 30,
        "n_eggs_per_window": 3,
        "tau": 3,
        "depth": 4,
    }
    base = xor._generate_substrate_features(
        generator=generator, seed_seq=np.random.SeedSequence(4), **kw
    )
    real = Window.network_z_series
    monkeypatch.setattr(Window, "network_z_series", lambda self: 2.0 * real(self))
    doubled = xor._generate_substrate_features(
        generator=generator, seed_seq=np.random.SeedSequence(4), **kw
    )
    np.testing.assert_allclose(doubled[:, [1, 3]], 2.0 * base[:, [1, 3]], rtol=1e-12)
    assert not np.allclose(doubled[:, [1, 3]], base[:, [1, 3]])


# ---------------------------------------------------------------------------
# The result dataclass, and numpy rates at the verdict
# ---------------------------------------------------------------------------


def test_result_is_frozen_dataclass() -> None:
    # Quick regression — the dataclass is frozen so reassignment
    # raises. Future readers shouldn't introduce a mutable result.
    from dataclasses import FrozenInstanceError

    result = _toy_passing_result()
    with pytest.raises(FrozenInstanceError):
        result.passed = False  # type: ignore[misc]


def test_result_handles_numpy_input_types() -> None:
    # If a future caller hands us np.float64 rates (as comes back from
    # np.mean), the verdict logic should still work without surprise.
    # The rates are handed over as numpy scalars; converting them first meant no numpy type ever
    # reached the verdict (vacuity lens, past the cap: mutant P21).
    mb, tc, overall, reasons = _xor_verdict(
        marginal_bias_rate=np.float64(0.95),
        temporal_correlation_rate=np.float64(0.60),
        rejection_rate_threshold=0.80,
    )
    assert (bool(mb), bool(tc), bool(overall)) == (True, False, False)
    assert len(reasons) == 1


def _load_verdict_driver() -> Any:
    import importlib.util

    repo = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "study1_xor_verdict_driver", repo / "scripts" / "study1_xor_verdict.py"
    )
    assert spec is not None and spec.loader is not None
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver


class TestTheVerdictDriver:
    """``scripts/study1_xor_verdict.py``: the §6.8.4 verdict's only caller (amendment 2026-10-01).

    Oracle: the provenance rule both chunk-4 drivers follow — the commit is the imported code's at
    process start, the tree and the driver must be clean and known, an existing verdict is refused
    before anything runs, and a move before the write refuses it — and the registered run: the
    runner at its defaults, with nothing but c passed.
    """

    @pytest.fixture
    def driver(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
        driver = _load_verdict_driver()
        driver.runs = []
        driver.writes = []

        def fake_run(**kwargs: Any) -> Any:
            driver.runs.append(kwargs)
            return SimpleNamespace(
                passed=True,
                marginal_bias_level_1_rejection_rate=0.92,
                temporal_correlation_higher_levels_rejection_rate=0.96,
                temporal_correlation_level_1_rejection_rate=0.05,
            )

        def fake_write(result: Any, path: Path, **kwargs: Any) -> None:
            driver.writes.append((path.name, kwargs.get("git_commit")))

        monkeypatch.setattr(driver, "run_xor_ablation", fake_run)
        monkeypatch.setattr(driver, "write_xor_ablation_verdict", fake_write)
        monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: None)
        monkeypatch.setattr("sys.argv", ["driver", "--out", str(tmp_path), "--c-phi", "0.5"])
        return driver

    def test_a_clean_run_is_the_registered_one_stamped_with_its_start_commit(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        assert driver.main() == 0
        assert driver.runs == [{"c_phi": 0.5}]  # every registered value is the runner's default
        assert driver.writes == [("xor_ablation.json", "a" * 40)]

    @pytest.mark.parametrize("state", [("a" * 40, True), ("a" * 40, None), ("unknown", False)])
    def test_a_dirty_or_unknown_tree_is_refused_before_any_run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, state: tuple[str, bool | None]
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: state)
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == [] and driver.writes == []

    @pytest.mark.parametrize("c_phi", ["0.75", str(2.0**-300), "4.0"])
    def test_a_c_off_the_grid_is_refused_before_any_run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, c_phi: str
    ) -> None:
        """Amendment 2026-10-22 (third entry): at c = 2⁻³⁰⁰ levels ≥ 2 underflow and the verdict
        fails, which the gate, auditing no c for §6.8.4, would read as demoting four outcomes."""
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        monkeypatch.setattr("sys.argv", ["driver", "--out", str(tmp_path), "--c-phi", c_phi])
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == [] and driver.writes == []

    def test_a_driver_in_another_repository_is_refused_before_any_run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: "elsewhere")
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == [] and driver.writes == []

    def test_an_existing_verdict_is_refused_before_any_run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        (tmp_path / "xor_ablation.json").write_text("{}\n")
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == [] and driver.writes == []

    @pytest.mark.parametrize("now", [("b" * 40, False), ("a" * 40, True), ("a" * 40, None)])
    def test_a_commit_landing_mid_run_refuses_the_write(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, now: tuple[str, bool | None]
    ) -> None:
        """A move is a new commit or, at the same commit, a tree turned dirty or unreadable: an
        uncommitted edit mid-run, which a spawned worker imports (lens 7, V5)."""
        states = iter([("a" * 40, False), now])
        monkeypatch.setattr(driver, "source_state", lambda **_: next(states))
        with pytest.raises(SystemExit):
            driver.main()
        assert len(driver.runs) == 1 and driver.writes == []

    def test_the_driver_reads_itself_for_dirt(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """S6's rule: the driver stamps what it records, so an edit to it is dirt too."""
        seen: list[Any] = []

        def state(**kwargs: Any) -> tuple[str, bool]:
            seen.append(kwargs)
            return ("a" * 40, False)

        monkeypatch.setattr(driver, "source_state", state)
        driver.main()
        assert [[Path(p).name for p in call["also"]] for call in seen] == [
            ["study1_xor_verdict.py"]
        ] * 2
