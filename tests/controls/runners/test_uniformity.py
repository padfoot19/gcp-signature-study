"""Tests for :mod:`gcpsig.controls.runners.uniformity`."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls.runners.uniformity import (
    PSEUDORANDOM_CONTROL_ID,
    SHUFFLED_EVENT_CONTROL_ID,
    UniformityResult,
    _control_id_int,
    _ks_verdict,
    run_pseudorandom_control,
    run_shuffled_event_control,
    write_uniformity_verdict,
)

# ---------------------------------------------------------------------------
# K-S verdict on constructed p-value vectors
# ---------------------------------------------------------------------------


class TestKSVerdictOnConstructedPValues:
    def test_uniform_p_values_pass(self) -> None:
        # A perfectly evenly spaced p-value grid is the strongest
        # possible uniform sample; K-S should pass comfortably.
        n = 200
        p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.passed is True
        assert result.ks_p_value > 0.05

    def test_clustered_p_values_fail(self) -> None:
        # All p-values near 0.5 — clearly not uniform.
        rng = np.random.default_rng(0)
        p_values = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.passed is False
        assert result.ks_p_value < 0.05

    def test_summary_statistics_recorded(self) -> None:
        n = 200
        p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        summary = result.criterion["summary"]
        assert summary["n_simulations"] == n
        assert 0.45 < summary["mean"] < 0.55
        assert 0.45 < summary["median"] < 0.55
        # ~5% of 200 evenly spaced p-values lie below 0.05.
        assert abs(summary["fraction_below_0.05"] - 0.05) < 0.02
        # Discreteness recorded for review.
        assert summary["permutation_discreteness_grid"] == pytest.approx(1.0 / (10_000 + 1.0))

    def test_each_summary_statistic_is_the_one_it_claims_to_be(self) -> None:
        """Exact values on a skewed sample, where mean and median come apart.

        The case above uses an evenly spaced grid and loose bounds, so it cannot
        distinguish the summary fields from one another: mean and median are both
        ~0.5 there, and ``abs(fraction - 0.05) < 0.02`` accommodates a fair amount of
        wrong. Every one of these fields is written into the verdict artifact and read
        by a human deciding whether the control passed, so each should be the
        statistic its key names.

        The vector below is deliberately skewed — nine values crowded low, one high —
        so mean (0.208) and median (0.03) are far apart, and both thresholds sit on a
        data point so the strictness of ``<`` shows.
        """
        p_values = np.array([0.005, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.4, 0.5, 0.965])
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={"B": 999},
            rule="constructed",
        )
        summary = result.criterion["summary"]
        assert summary["n_simulations"] == 10
        assert summary["mean"] == pytest.approx(0.208)
        assert summary["median"] == pytest.approx(0.045)
        # Strictly below: 0.05 and 0.01 are both present and must not be counted.
        assert summary["fraction_below_0.05"] == pytest.approx(0.5)
        assert summary["fraction_below_0.01"] == pytest.approx(0.1)
        assert summary["permutation_discreteness_grid"] == pytest.approx(1.0 / 1000.0)


# ---------------------------------------------------------------------------
# Phase-5 arm of the K-S verdict (constructed p-value vectors)
# ---------------------------------------------------------------------------


class TestPhase5Arm:
    @staticmethod
    def _uniform(n: int = 200) -> np.ndarray:
        return np.linspace(1.0 / (n + 1), n / (n + 1), n)

    def test_absent_phase5_arm_records_not_run(self) -> None:
        # Direct construction without the Phase-5 streams: the arm is "not run",
        # phase5_passed is the conservative False, arrays empty, K-S nan.
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.phase5_passed is False
        assert result.phase5_joint_p_values.shape == (0,)
        assert result.phase5_d2_p_values.shape == (0,)
        assert np.isnan(result.phase5_joint_ks_p_value)
        assert result.criterion["phase5"]["ran"] is False

    @pytest.mark.parametrize("present", ["joint", "d2"])
    def test_one_stream_alone_is_still_not_run(self, present: str) -> None:
        """Both streams or neither — the arm needs both to mean anything.

        The cases either side of this one supply both streams or neither, so the two
        ``and`` conjunctions that gate the arm were free: under ``or`` a single stream
        marks the arm as having run, and the missing one is then read as an empty
        array — a Phase-5 verdict computed from half the evidence, recorded as though
        it were whole.
        """
        streams: dict[str, npt.NDArray[np.float64] | None] = {
            "phase5_joint_p_values": None,
            "phase5_d2_p_values": None,
        }
        streams[f"phase5_{present}_p_values"] = self._uniform()
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            **streams,
        )
        assert result.criterion["phase5"]["ran"] is False
        assert result.phase5_passed is False
        assert result.phase5_joint_p_values.shape == (0,)
        assert result.phase5_d2_p_values.shape == (0,)

    def test_both_streams_uniform_phase5_passes(self) -> None:
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=self._uniform(),
            phase5_d2_p_values=self._uniform(),
        )
        assert result.phase5_passed is True
        assert result.phase5_joint_ks_p_value > 0.05
        assert result.phase5_d2_ks_p_value > 0.05
        assert result.criterion["phase5"]["ran"] is True

    def test_one_stream_clustered_phase5_fails(self) -> None:
        # A non-null joint stream (clustered near 0.5) trips phase5_passed even
        # when D⁽²⁾ is uniform — the Phase-5 control requires *both* null.
        rng = np.random.default_rng(0)
        clustered = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        result = _ks_verdict(
            control_id=SHUFFLED_EVENT_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=clustered,
            phase5_d2_p_values=self._uniform(),
        )
        assert result.phase5_passed is False
        assert result.phase5_joint_ks_p_value < 0.05
        assert result.phase5_d2_ks_p_value > 0.05


# ---------------------------------------------------------------------------
# Required-kwarg behaviour
# ---------------------------------------------------------------------------


class TestRequiredKwargs:
    def test_c_phi_required_pseudorandom(self) -> None:
        with pytest.raises(TypeError, match="c_phi"):
            run_pseudorandom_control()  # type: ignore[call-arg]

    def test_c_phi_required_shuffled_event(self) -> None:
        with pytest.raises(TypeError, match="c_phi"):
            run_shuffled_event_control(  # type: ignore[call-arg]
                event_dates=(date(1998, 8, 1), date(1999, 12, 31)),
            )

    def test_shuffled_event_rejects_inverted_date_range(self) -> None:
        with pytest.raises(ValueError, match="precedes"):
            run_shuffled_event_control(
                c_phi=1.0,
                event_dates=(date(1999, 12, 31), date(1998, 8, 1)),
                n_simulations=2,
                B=10,
                depth=4,
                T_seconds=60,
                n_event_paths=2,
                n_baseline_paths=2,
            )

    def test_a_single_day_window_is_not_an_inverted_range(self) -> None:
        """``end < start`` — equal dates are legal, and only the rejected side was tested.

        A one-day event window is a perfectly ordinary input, and tightening the guard
        to ``end <= start`` would refuse it with a message about the end preceding the
        start. The call is expected to get past validation and fail on the *next*
        guard, not this one.
        """
        with pytest.raises(ValueError, match="n_event_paths"):
            run_shuffled_event_control(
                c_phi=1.0,
                event_dates=(date(1998, 8, 21), date(1998, 8, 21)),
                n_simulations=2,
                B=10,
                depth=4,
                T_seconds=60,
                n_event_paths=1,
                n_baseline_paths=2,
            )

    def test_each_path_count_is_checked_independently(self) -> None:
        """Under ``and`` instead of ``or``, a singleton passes if the other side is fine."""
        common = {
            "c_phi": 1.0,
            "n_simulations": 2,
            "B": 10,
            "depth": 4,
            "T_seconds": 60,
        }
        with pytest.raises(ValueError, match="n_event_paths"):
            run_pseudorandom_control(n_event_paths=1, n_baseline_paths=8, **common)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="n_event_paths"):
            run_pseudorandom_control(n_event_paths=8, n_baseline_paths=1, **common)  # type: ignore[arg-type]

    def test_a_single_simulation_is_legal(self) -> None:
        """``n_simulations >= 1``: only the rejected side of the boundary was covered."""
        with pytest.raises(ValueError, match="n_simulations"):
            run_pseudorandom_control(c_phi=1.0, n_simulations=0, B=10, depth=4, T_seconds=60)
        result = run_pseudorandom_control(
            c_phi=1.0,
            n_simulations=1,
            B=10,
            depth=4,
            T_seconds=60,
            n_event_paths=2,
            n_baseline_paths=2,
        )
        assert result.p_values.size == 1


class TestControlIdHash:
    """The seeding salt: stable, and inside the 31-bit range its docstring promises.

    `_control_id_int` feeds `SeedSequence` entropy, so it is part of the single-seed
    reproducibility discipline — the same control id must produce the same salt on
    every run and every machine. Nothing tested it, so the byte count and the mask
    could both change: taking three bytes instead of four, or masking with
    0x80000000, still yields a plausible-looking integer.

    The expected value is recomputed here from the docstring's specification rather
    than recorded from a run, so this is a conformance check and not a golden.
    """

    @pytest.mark.parametrize("control_id", ["phase6-pseudorandom", "phase6-shuffled-event", "x"])
    def test_matches_the_specified_construction(self, control_id: str) -> None:
        digest = hashlib.sha256(control_id.encode("utf-8")).digest()
        expected = int.from_bytes(digest[:4], byteorder="big") & 0x7FFFFFFF
        assert _control_id_int(control_id) == expected
        assert 0 <= _control_id_int(control_id) < 2**31

    def test_distinct_controls_get_distinct_salts(self) -> None:
        ids = ["phase6-pseudorandom", "phase6-shuffled-event", "phase6-xor-ablation"]
        assert len({_control_id_int(i) for i in ids}) == len(ids)

    def test_a_control_id_with_the_high_bit_set_is_masked_down(self) -> None:
        """Find an id whose raw first four bytes exceed 2**31, so the mask has to act.

        Without such a case the mask is untested: for roughly half of all inputs the
        high bit is already clear and any mask leaves the value alone.
        """
        for i in range(1000):
            candidate = f"probe-{i}"
            raw = int.from_bytes(hashlib.sha256(candidate.encode()).digest()[:4], "big")
            if raw >= 2**31:
                assert _control_id_int(candidate) == raw - 2**31
                return
        pytest.fail("no probe id with the high bit set — the search is broken, not the mask")


# ---------------------------------------------------------------------------
# End-to-end small sweeps (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestPseudorandomEndToEnd:
    def test_runs_and_passes_on_synthetic_null(self) -> None:
        """The pseudorandom control must actually *pass* on a synthetic null.

        This test previously asserted only ``0.0 <= result.ks_p_value <= 1.0``,
        which no run can fail, on the stated ground that "pass/fail is
        statistical not deterministic". That reasoning does not apply here: the
        seed is fixed, so the verdict is a deterministic function of the inputs.
        It is only non-deterministic *across* seeds, and this test does not vary
        the seed.

        The cost of the vacuous assertion was measured, not guessed. The
        adversarial injection campaign (``docs/test_provenance_audit.md`` §13)
        broke per-simulation independence — every simulation in a cell drawing
        the same event paths — and the whole 2,499-test suite passed. Yet at
        *these very parameters* the control separates the two cases by 562×:
        clean ``ks_p = 0.0562`` (passes), broken ``ks_p = 0.0001`` (fails). The
        instrument worked perfectly; nothing read it. That is the failure this
        audit exists to find, in the control that gates Phases 3-5.

        ``n_simulations`` is raised 50 → 100 because the clean margin at 50 was
        thin (``ks_p = 0.0562``, a hair above the 0.05 threshold), which is what
        made asserting the verdict look brittle. At 100 the same seed gives
        ``ks_p = 0.0875``. Both the boolean verdict and a numeric floor an order
        of magnitude clear of the broken case are asserted, so a failure message
        distinguishes "drifted slightly" from "collapsed".
        """
        result = run_pseudorandom_control(
            c_phi=1.0,
            depth=4,
            T_seconds=60,
            n_simulations=100,
            B=500,
            n_event_paths=20,
            n_baseline_paths=20,
            seed=20_260_514,
        )
        assert isinstance(result, UniformityResult)
        assert result.control_id == PSEUDORANDOM_CONTROL_ID
        assert result.n_simulations == 100
        assert result.p_values.shape == (100,)

        # The named claim: the control passes on a synthetic null.
        assert result.passed is True, (
            f"the pseudorandom control failed its own K-S check on a synthetic "
            f"null (ks_p={result.ks_p_value:.4g}) — a calibration failure, not a "
            "flaky test: the seed is fixed"
        )
        # And with margin. Measured: clean 0.0875 here, 0.0562 at n=50; a broken
        # per-simulation seeding gives 0.0001. 0.01 sits between the regimes.
        assert result.ks_p_value > 0.01, (
            f"ks_p={result.ks_p_value:.4g} is in the range a dependence bug "
            "produces, not the range an ordinary null does"
        )
        # The fraction of p-values below 0.05 should sit near 0.05 (SE ≈ 0.02 at n=100).
        frac = result.criterion["summary"]["fraction_below_0.05"]
        assert frac <= 0.20
        # The Phase-5 arm ran, recorded both streams, and also passed.
        assert result.phase5_joint_p_values.shape == (100,)
        assert result.phase5_d2_p_values.shape == (100,)
        assert result.phase5_passed is True
        assert result.criterion["phase5"]["ran"] is True
        assert result.phase5_joint_ks_p_value > 0.01


@pytest.mark.slow
class TestShuffledEventEndToEnd:
    def test_runs_and_records_event_dates_in_echo(self) -> None:
        result = run_shuffled_event_control(
            c_phi=1.0,
            event_dates=(date(1998, 8, 1), date(1999, 12, 31)),
            depth=4,
            T_seconds=60,
            n_simulations=50,
            B=500,
            n_event_paths=20,
            n_baseline_paths=20,
            seed=20_260_514,
        )
        assert result.control_id == SHUFFLED_EVENT_CONTROL_ID
        assert result.p_values.shape == (50,)
        # event_dates echoed for audit.
        assert result.config_echo["event_dates"] == {
            "start": "1998-08-01",
            "end": "1999-12-31",
        }


@pytest.mark.slow
class TestStreamsAreIndependent:
    """The two §6.8 controls must produce statistically independent
    p-value streams from the same master seed — that's the point of
    salting with the control_id in the seeding entropy.
    """

    def test_pseudorandom_and_shuffled_event_differ_under_same_seed(self) -> None:
        common = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 20,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "seed": 1234,
        }
        a = run_pseudorandom_control(**common)  # type: ignore[arg-type]
        b = run_shuffled_event_control(
            event_dates=(date(1998, 8, 1), date(1999, 12, 31)),
            **common,  # type: ignore[arg-type]
        )
        assert not np.array_equal(a.p_values, b.p_values), (
            "Pseudorandom and shuffled-event controls produced identical "
            "p-values from the same master seed — the control_id salt is "
            "not reaching the seeding scheme."
        )


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestReproducibility:
    def test_same_seed_same_p_values_pseudorandom(self) -> None:
        kwargs: dict[str, object] = {
            "c_phi": 1.0,
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "seed": 42,
        }
        a = run_pseudorandom_control(**kwargs)  # type: ignore[arg-type]
        b = run_pseudorandom_control(**kwargs)  # type: ignore[arg-type]
        np.testing.assert_array_equal(a.p_values, b.p_values)
        assert a.ks_statistic == b.ks_statistic
        assert a.ks_p_value == b.ks_p_value

    def test_same_seed_same_p_values_shuffled_event(self) -> None:
        common: dict[str, object] = {
            "c_phi": 1.0,
            "event_dates": (date(1998, 8, 1), date(1999, 12, 31)),
            "depth": 4,
            "T_seconds": 60,
            "n_simulations": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "seed": 42,
        }
        a = run_shuffled_event_control(**common)  # type: ignore[arg-type]
        b = run_shuffled_event_control(**common)  # type: ignore[arg-type]
        np.testing.assert_array_equal(a.p_values, b.p_values)


# ---------------------------------------------------------------------------
# Verdict JSON round-trip
# ---------------------------------------------------------------------------


def _toy_pseudorandom_result() -> UniformityResult:
    # Constructed result — no simulations actually run.
    n = 100
    p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
    return _ks_verdict(
        control_id=PSEUDORANDOM_CONTROL_ID,
        p_values=p_values,
        alpha=0.05,
        config_echo={
            "c_phi": 1.5,
            "depth": 5,
            "T_seconds": 900,
            "n_simulations": n,
            "B": 10_000,
            "n_event_paths": 20,
            "n_baseline_paths": 20,
            "n_eggs_per_window": 5,
            "alpha": 0.05,
            "seed": 20_260_514,
        },
        rule="constructed for test",
    )


class TestVerdictJSON:
    def test_p_values_serialise_as_list(self, tmp_path: Path) -> None:
        path = tmp_path / "u.json"
        write_uniformity_verdict(
            _toy_pseudorandom_result(),
            path,
            git_commit="abcd",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            notes="round-trip test",
        )
        loaded = json.loads(path.read_text())
        assert loaded["control_id"] == PSEUDORANDOM_CONTROL_ID
        p_loaded = loaded["result"]["p_values"]
        assert isinstance(p_loaded, list)
        assert len(p_loaded) == 100
        # All entries are plain Python floats post-sanitise.
        assert all(isinstance(x, float) for x in p_loaded)
        # K-S outputs are recorded.
        assert "ks_statistic" in loaded["result"]
        assert "ks_p_value" in loaded["result"]
        assert "passed" in loaded["result"]
        # Phase-5 arm fields serialise (the toy was built without the arm,
        # so phase5_passed is False and the streams are empty lists).
        assert loaded["result"]["phase5_passed"] is False
        assert loaded["result"]["phase5_joint_p_values"] == []

    def test_overwrite_refusal(self, tmp_path: Path) -> None:
        path = tmp_path / "u.json"
        write_uniformity_verdict(
            _toy_pseudorandom_result(),
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        with pytest.raises(FileExistsError):
            write_uniformity_verdict(
                _toy_pseudorandom_result(),
                path,
                git_commit="abc",
                timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
            )

    def test_failing_result_serialises(self, tmp_path: Path) -> None:
        # Non-uniform p-values → passed=False; the §10 contingency
        # depends on this boolean being machine-readable in the JSON.
        rng = np.random.default_rng(0)
        p_values = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        failing = _ks_verdict(
            control_id=SHUFFLED_EVENT_CONTROL_ID,
            p_values=p_values,
            alpha=0.05,
            config_echo={
                "c_phi": 1.5,
                "depth": 5,
                "T_seconds": 900,
                "n_simulations": 200,
                "B": 10_000,
                "n_event_paths": 20,
                "n_baseline_paths": 20,
                "n_eggs_per_window": 5,
                "alpha": 0.05,
                "seed": 1,
            },
            rule="constructed non-uniform",
        )
        assert failing.passed is False
        path = tmp_path / "fail.json"
        write_uniformity_verdict(
            failing,
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 14, tzinfo=timezone.utc),
        )
        loaded = json.loads(path.read_text())
        assert loaded["result"]["passed"] is False
        assert loaded["result"]["ks_p_value"] < 0.05
