"""Tests for :mod:`gcpsig.controls.runners.uniformity`."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import numpy as np
import numpy.typing as npt
import pytest

import gcpsig.controls.runners.uniformity as uniformity_module
import gcpsig.paths.features as features_module
from gcpsig.controls.runners.uniformity import (
    PSEUDORANDOM_CONTROL_ID,
    SHUFFLED_EVENT_CONTROL_ID,
    UniformityResult,
    _control_id_int,
    _ks_verdict,
    run_pseudorandom_control,
    run_shuffled_event_control,
    type_i_rate_check,
    write_uniformity_verdict,
)
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.test_a import run_test_a_on_features

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")


def _d2(p: float) -> SimpleNamespace:
    """A stand-in for :class:`gcpsig.network.phase5.SecondMomentTest` that ran, its p ``p``: the
    runner reads D²'s p through ``ran()`` (amendment 2026-12-06, eighth entry)."""
    result = SimpleNamespace(p_value=p)
    return SimpleNamespace(result=result, ran=lambda: result)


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

        The vector below is deliberately skewed — seven values crowded low, three high —
        so mean (0.208) and median (0.045) are far apart, and both thresholds sit on a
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


class TestTheTypeIRateConjunct:
    """The Test-A arm is K–S AND a one-sided binomial rate test (amendment 2026-09-26, seventh entry).

    Oracle: the exact binomial tail under Binomial(200, 0.05): P(X ≥ 16) = 0.0444 ≤ 0.05 fails,
    P(X ≥ 15) = 0.0781 passes. The K–S alone certified a Test A at twice nominal, excess where
    Test A rejects, 78 % of the time at 200 replicates (review, chunk 3, I3).
    """

    @staticmethod
    def _stream(n_low: int) -> npt.NDArray[np.float64]:
        low = np.linspace(0.001, 0.049, n_low)
        high = np.linspace(0.05, 0.999, 200 - n_low)
        return np.concatenate([low, high])

    @pytest.mark.parametrize(("n_low", "passes"), [(10, True), (15, True), (16, False)])
    def test_the_binomial_edge_at_200(self, n_low: int, passes: bool) -> None:
        check = type_i_rate_check(self._stream(n_low), alpha=0.05)
        assert check.count == n_low
        assert check.passed is passes

    @pytest.mark.parametrize(
        ("n", "n_low", "passes"), [(201, 16, False), (204, 16, True), (204, 17, False)]
    )
    def test_the_conjunct_is_the_exact_binomial_off_200(
        self, n: int, n_low: int, passes: bool
    ) -> None:
        """The exact test, where the usual approximations part from it (conformance lens F5).

        Every approximation shares the 16-of-200 edge the class pins, so a normal-approximation
        conjunct passed both suites. Oracle: the exact one-sided binomial tail at α = 0.05 fails
        16 of 201 (a Poisson approximation passes it), passes 16 of 204 (a normal approximation
        fails it), and fails 17 of 204.
        """
        stream = np.concatenate(
            [np.linspace(0.001, 0.049, n_low), np.linspace(0.06, 0.999, n - n_low)]
        )
        check = type_i_rate_check(stream)
        assert check.count == n_low
        assert check.passed is passes

    def test_the_arm_fails_on_the_rate_where_the_ks_passes(self) -> None:
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._stream(16),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
        )
        assert result.ks_passed is True  # the K–S alone would certify this stream
        assert result.type_i_rate_passed is False
        assert result.passed is False
        assert result.criterion["passed"] is False
        assert result.criterion["type_i_rate"]["count"] == 16

    def test_the_conjunct_keeps_its_own_alpha_when_the_ks_alpha_moves(self) -> None:
        """The conjunct is tested at ``TYPE_I_RATE_ALPHA``, not the runner's K–S α (reuse R3).

        Appendix A registers it in its own row. At a K–S α of 0.01 the 16-of-200 stream still
        fails the conjunct (binomial p = 0.044 ≤ 0.05). Borrowing the runner's α passed it, while
        the gate's re-derivation, at the other source, blocked the same verdict.
        """
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._stream(16),
            alpha=0.01,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=self._stream(16),
            phase5_d2_p_values=self._stream(10),
        )
        assert result.type_i_rate_passed is False
        assert result.criterion["type_i_rate"]["alpha"] == 0.05
        assert result.criterion["phase5"]["joint_type_i_rate"]["passed"] is False
        assert result.criterion["phase5"]["joint_type_i_rate"]["alpha"] == 0.05

    @pytest.mark.parametrize("bad", [[], [[0.5]], [0.5, float("nan")], [2.0] * 200, [0.5, -0.1]])
    def test_an_unreadable_stream_raises(self, bad: Any) -> None:
        """Values no p-value can be are refused, as the K–S refuses them: a stream of 2.0s passed
        this conjunct, the one the lock-in gate re-derives (review, chunk 6, R2)."""
        with pytest.raises(ValueError):
            type_i_rate_check(bad, alpha=0.05)

    def test_a_p_value_exactly_at_alpha_fails(self) -> None:
        """The conjunct passes only *above* α (cr3, ``uniformity.py:769``, ``>`` → ``>=``).

        Oracle: the exact binomial tail. For n ≤ 5,000 the only cell whose tail equals 0.05
        exactly is one replicate that rejects: P(X ≥ 1 | n = 1, p = 0.05) = 0.05.
        """
        check = type_i_rate_check([0.01], alpha=0.05)
        assert check.binomial_p_value == 0.05
        assert check.passed is False


class TestThePhase5ArmCarriesTheRateConjunct:
    """The Phase-5 arm is K–S AND the same rate conjunct (amendment 2026-09-26, eighth entry)."""

    def test_the_arm_fails_on_the_joint_rate_where_the_ks_passes(self) -> None:
        stream = TestTheTypeIRateConjunct._stream(16)
        uniform = TestTheTypeIRateConjunct._stream(10)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=uniform,
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=stream,
            phase5_d2_p_values=uniform,
        )
        assert result.phase5_joint_ks_p_value > 0.05  # the K–S alone would certify it
        assert result.phase5_passed is False
        assert result.criterion["phase5"]["joint_type_i_rate"]["count"] == 16
        assert result.passed is True  # the Test-A arm is untouched


class TestEntryValidation:
    """Inputs refused before any simulation runs (review, chunk 3, I5 and I6)."""

    @staticmethod
    def _count_test_a(monkeypatch: pytest.MonkeyPatch) -> list[int]:
        calls: list[int] = []
        monkeypatch.setattr(
            uniformity_module, "run_test_a_on_features", lambda *a, **k: calls.append(1)
        )
        return calls

    _KW: ClassVar[dict[str, Any]] = {
        "c_phi": 1.0,
        "depth": 4,
        "T_seconds": 30,
        "n_simulations": 2,
        "B": 10,
        "n_event_paths": 2,
        "n_baseline_paths": 2,
        "seed": 1,
    }

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    @pytest.mark.parametrize("alpha", [0.0, -1.0, 1.0, float("nan")])
    def test_alpha_outside_the_unit_interval_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, control_id: str, alpha: float
    ) -> None:
        """At α ≤ 0 a B = 1 stream passed both arms; ``xor_ablation`` refused the same values."""
        calls = self._count_test_a(monkeypatch)
        with pytest.raises(ValueError):
            _RUNNERS[control_id](alpha=alpha, n_eggs_per_window=3, **self._KW)
        assert calls == []

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    def test_one_egg_is_refused_before_the_test_a_arm(
        self, monkeypatch: pytest.MonkeyPatch, control_id: str
    ) -> None:
        """The Phase-5 arm's correlation matrix refused N = 1 only after every Test A had run."""
        calls = self._count_test_a(monkeypatch)
        with pytest.raises(ValueError):
            _RUNNERS[control_id](n_eggs_per_window=1, **self._KW)
        assert calls == []

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    @pytest.mark.parametrize(
        "bad", [{"n_simulations": 0}, {"n_event_paths": 1}, {"n_baseline_paths": 1}]
    )
    def test_the_counts_are_refused_before_either_arm(
        self, monkeypatch: pytest.MonkeyPatch, control_id: str, bad: dict[str, int]
    ) -> None:
        """Each arm's helper held these checks; the Phase-5 helper's copies were unreachable.

        The Test-A arm always refused first, so the Phase-5 guards were decoration (review,
        chunk 3, linear L7). They are checked once at entry, whatever order the arms run in.
        """
        entered: list[str] = []
        stream = np.linspace(0.05, 0.95, 4)

        def test_a_arm(*_: Any, **__: Any) -> npt.NDArray[np.float64]:
            entered.append("_run_null_simulations")
            return stream

        def phase5_arm(*_: Any, **__: Any) -> tuple[npt.NDArray[np.float64], ...]:
            entered.append("_run_phase5_null_simulations")
            return stream, stream

        # Well-formed returns, so a missing guard reads "DID NOT RAISE" and a late one fails on
        # the spy, not on a stub that cannot be unpacked (linear pass B, carried item 1).
        monkeypatch.setattr(uniformity_module, "_run_null_simulations", test_a_arm)
        monkeypatch.setattr(uniformity_module, "_run_phase5_null_simulations", phase5_arm)
        with pytest.raises(ValueError):
            _RUNNERS[control_id](n_eggs_per_window=3, **{**self._KW, **bad})
        assert entered == []

    @pytest.mark.parametrize(
        "dates",
        [
            ("1998-08-01", "1999-12-31"),
            (19980801, 19991231),
            # A datetime is a date subclass whose isoformat() the gate cannot parse (seams S3).
            (datetime(1998, 8, 1), datetime(1999, 12, 31)),
            (
                datetime(1998, 8, 1, tzinfo=timezone.utc),
                datetime(1999, 12, 31, tzinfo=timezone.utc),
            ),
            # One bad side each, refused before the Test-A arm too. With the guard's ``or`` made
            # ``and`` they are still refused, as TypeError, by the order comparison on the next
            # line (cr3, ``uniformity.py:417``, adjudicated equivalent).
            (date(1998, 8, 1), datetime(1999, 12, 31)),
            (datetime(1998, 8, 1), date(1999, 12, 31)),
        ],
    )
    def test_non_date_event_dates_are_refused_before_the_test_a_arm(
        self, monkeypatch: pytest.MonkeyPatch, dates: Any
    ) -> None:
        calls = self._count_test_a(monkeypatch)
        with pytest.raises(TypeError):
            run_shuffled_event_control(event_dates=dates, n_eggs_per_window=3, **self._KW)
        assert calls == []


class TestThePhase5ArmReadsTheJointHeadline:
    """The arm's stream rule, pinned at the call sites, not only in ``_ks_verdict`` (review, chunk 3, I4).

    ``run_phase5`` is stubbed to return a uniform M_b joint headline, a constant linear robustness
    joint, and a D⁽²⁾ stream of its own (the headline's grid reversed). Each recorded stream must be
    exactly its source's. Swapping the two streams at either runner's ``_ks_verdict`` call, or in
    the producer's return, left the suite green; so did reading the linear robustness joint
    (mutants M1, M5, M7, M2), and so did reading D⁽²⁾ from the robustness joint while both were
    the same constant (vacuity lens V7, mutant P9).
    """

    _UNIFORM = np.linspace(1 / 41, 40 / 41, 40)

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    def test_the_arm_reads_the_joint_headline(
        self, monkeypatch: pytest.MonkeyPatch, control_id: str
    ) -> None:
        calls = [0]

        def phase5(*args: Any, **kwargs: Any) -> Any:
            i = calls[0] % 40
            calls[0] += 1
            return SimpleNamespace(
                joint_headline=SimpleNamespace(p_value=float(self._UNIFORM[i])),
                joint_robustness=SimpleNamespace(p_value=0.5),
                # D⁽²⁾ has a stream of its own, reversed, so reading it from the robustness
                # joint (a constant) fails (vacuity lens V7, mutant P9).
                second_moment=_d2(float(self._UNIFORM[39 - i])),
            )

        monkeypatch.setattr(uniformity_module, "run_phase5", phase5)
        monkeypatch.setattr(
            uniformity_module,
            "run_test_a_on_features",
            lambda *a, **k: SimpleNamespace(p_value=0.5),
        )
        result = _RUNNERS[control_id](
            c_phi=1.0,
            depth=4,
            T_seconds=6,
            n_simulations=40,
            B=10,
            n_event_paths=2,
            n_baseline_paths=2,
            n_eggs_per_window=2,
            seed=1,
        )
        np.testing.assert_array_equal(result.phase5_joint_p_values, self._UNIFORM)
        np.testing.assert_array_equal(result.phase5_d2_p_values, self._UNIFORM[::-1])
        assert result.phase5_passed is True
        assert result.phase5_d2_passed is True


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
        assert result.phase5_d2_passed is False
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
        assert result.phase5_d2_passed is True
        assert result.phase5_joint_ks_p_value > 0.05
        assert result.phase5_d2_ks_p_value > 0.05
        assert result.criterion["phase5"]["ran"] is True

    def test_a_clustered_joint_stream_fails_the_arm(self) -> None:
        # A non-null joint stream (clustered near 0.5) fails the arm even when D⁽²⁾ is
        # uniform: the joint M_b headline is §6.7's primary, the arm's decision.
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
        assert result.phase5_d2_passed is True
        assert result.phase5_joint_ks_p_value < 0.05
        assert result.phase5_d2_ks_p_value > 0.05

    def test_a_clustered_d2_stream_is_reported_and_gates_nothing(self) -> None:
        """The mirror case: D⁽²⁾ non-uniform, the joint stream uniform — the arm passes.

        The arm required both streams, so an exploratory stream's failure demoted Outcomes 1, 4,
        6 and 8, against §12.1 (review, chunk 3, K4; amendment 2026-09-26, fifth entry: the arm
        is §6.7's primary). D⁽²⁾ is still K–S-tested and its verdict recorded.
        """
        rng = np.random.default_rng(0)
        clustered = np.clip(rng.normal(loc=0.5, scale=0.03, size=200), 0.0, 1.0)
        result = _ks_verdict(
            control_id=PSEUDORANDOM_CONTROL_ID,
            p_values=self._uniform(),
            alpha=0.05,
            config_echo={"B": 10_000},
            rule="constructed",
            phase5_joint_p_values=self._uniform(),
            phase5_d2_p_values=clustered,
        )
        assert result.phase5_d2_ks_p_value < 0.05
        assert result.phase5_d2_passed is False
        assert result.criterion["phase5"]["d2_passed"] is False
        assert result.phase5_passed is True
        assert result.criterion["phase5"]["passed"] is True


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
        start. The run is at legal counts and must be accepted. This drove the call with
        ``n_event_paths=1`` and expected the next guard to refuse it; once the count
        check moved to entry, ahead of the dates, it never reached the date check, and
        ``<=`` passed every suite (review, chunk 3, linear M1).
        """
        result = run_shuffled_event_control(
            c_phi=1.0,
            event_dates=(date(1998, 8, 21), date(1998, 8, 21)),
            n_simulations=1,
            B=10,
            depth=4,
            T_seconds=6,
            n_event_paths=2,
            n_baseline_paths=2,
            n_eggs_per_window=2,
            seed=1,
        )
        assert result.config_echo["event_dates"] == {"start": "1998-08-21", "end": "1998-08-21"}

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

    def test_the_four_null_streams_use_four_salts(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The salts the runners actually seed with: two controls × two arms, all distinct.

        This hashed ``"phase6-…"`` ids no runner uses, so the Phase-5 arm replaying the Test-A
        arm's draws (its salt set to the control's) passed the file (vacuity lens V4, mutant P7).
        """
        salts: list[float] = []
        from gcpsig.controls.runners.power_sweep import _seed_for_cell_sim as real

        def spy(**kw: Any) -> Any:
            salts.append(kw["c"])
            return real(**kw)

        monkeypatch.setattr(uniformity_module, "_seed_for_cell_sim", spy)
        monkeypatch.setattr(
            uniformity_module,
            "run_test_a_on_features",
            lambda *a, **k: SimpleNamespace(p_value=0.5),
        )
        p5 = SimpleNamespace(
            joint_headline=SimpleNamespace(p_value=0.5),
            second_moment=_d2(0.5),
        )
        monkeypatch.setattr(uniformity_module, "run_phase5", lambda *a, **k: p5)
        kw: dict[str, Any] = {
            "c_phi": 1.0, "depth": 4, "T_seconds": 6, "n_simulations": 1, "B": 10,
            "n_event_paths": 2, "n_baseline_paths": 2, "n_eggs_per_window": 2, "seed": 1,
        }  # fmt: skip
        for control_id in (PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID):
            _RUNNERS[control_id](**kw)
        assert len(salts) == 4
        assert len(set(salts)) == 4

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
# The Test-A arm's construction (review, chunk 3, K1)
# ---------------------------------------------------------------------------

_RUNNERS: dict[str, Callable[..., UniformityResult]] = {
    PSEUDORANDOM_CONTROL_ID: run_pseudorandom_control,
    SHUFFLED_EVENT_CONTROL_ID: lambda **kw: run_shuffled_event_control(
        event_dates=(date(1998, 8, 1), date(1999, 12, 31)), **kw
    ),
}

#: The smallest legal run of either runner: a few hundredths of a second.
_TINY_RUN: dict[str, Any] = {
    "c_phi": 1.0,
    "depth": 4,
    "T_seconds": 6,
    "n_simulations": 2,
    "B": 10,
    "n_event_paths": 2,
    "n_baseline_paths": 2,
    "n_eggs_per_window": 2,
    "seed": 1,
}


class TestTheTestAArmRunsSection61sFeature:
    """§6.8 item 1's "Run Phase 3 Test A" is §6.1's Test A, on §5.1's τ_s* = 3 s feature.

    Both arms ran the whole-window m = 1 echo, which §5.1 gives no confirmatory role; on an
    era-imbalanced null at T* the headline construction's Type-I was 0.265 while the echo's K–S
    passed (``docs/phase6_diagnostics.md`` 2026-09-26, second entry). Oracle: §6.1 step 1 — the
    arrays Test A receives are the sub-path expected signatures, at τ_s, of the drawn windows,
    events then baselines. Spies on ``run_test_a_on_features`` in the runner's module and on
    :func:`gcpsig.paths.features.subpath_expected_signature`, which ``stack_window_features``
    resolves (both spies sat in the runner's module until reuse R1 moved the builder).
    """

    @staticmethod
    def _spy(
        monkeypatch: pytest.MonkeyPatch,
    ) -> tuple[list[int], list[npt.NDArray[np.float64]], list[tuple[Any, ...]]]:
        taus: list[int] = []
        built: list[npt.NDArray[np.float64]] = []
        received: list[tuple[Any, ...]] = []
        real_builder = subpath_expected_signature
        real_test_a = run_test_a_on_features

        def builder(
            net_z: Any, *, tau: int, depth: int, reported: Any = None
        ) -> npt.NDArray[np.float64]:
            out = real_builder(net_z, tau=tau, depth=depth, reported=reported)
            taus.append(tau)
            built.append(out)
            return out

        def test_a(event: Any, baseline: Any, **kwargs: Any) -> Any:
            received.append((np.array(event), np.array(baseline), kwargs))
            return real_test_a(event, baseline, **kwargs)

        monkeypatch.setattr(features_module, "subpath_expected_signature", builder)
        monkeypatch.setattr(uniformity_module, "run_test_a_on_features", test_a)
        return taus, built, received

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    def test_test_a_receives_the_subpath_feature_at_tau_star(
        self, monkeypatch: pytest.MonkeyPatch, control_id: str
    ) -> None:
        taus, built, received = self._spy(monkeypatch)
        n_event, n_baseline, n_sim = 3, 2, 2
        result = _RUNNERS[control_id](
            c_phi=1.0,
            depth=4,
            T_seconds=30,
            n_simulations=n_sim,
            B=100,
            n_event_paths=n_event,
            n_baseline_paths=n_baseline,
            seed=7,
        )
        per_sim = n_event + n_baseline
        assert taus == [3] * (n_sim * per_sim)
        assert len(received) == n_sim
        for k, (event, baseline, kwargs) in enumerate(received):
            rows = built[k * per_sim : (k + 1) * per_sim]
            np.testing.assert_array_equal(event, np.vstack(rows[:n_event]))
            np.testing.assert_array_equal(baseline, np.vstack(rows[n_event:]))
            assert event.shape == (n_event, 4 + 16 + 64 + 256)
            assert (kwargs["depth"], kwargs["c_phi"], kwargs["kernel"]) == (4, 1.0, "linear")
        assert result.config_echo["sub_window_tau"] == 3

    def test_each_simulation_draws_fresh_windows_and_a_fresh_seed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Replicates are independent draws: no two simulations share events, baselines or seed.

        The adversarial bug B11 (``docs/test_provenance_audit.md`` §13.4) gives every simulation
        one event draw. The end-to-end K–S catches it through a statistic, and how strongly
        depends on which draw is frozen: on §5.1's feature, 6 of 8 frozen draws give ks_p < 0.01
        and two do not (0.59, 0.41; ``docs/phase6_diagnostics.md`` 2026-09-26, third entry).
        This catches every one of them, since distinct float arrays from distinct draws is exact,
        not statistical.
        """
        calls: list[tuple[Any, Any, int]] = []
        real_test_a = run_test_a_on_features

        def test_a(event: Any, baseline: Any, **kwargs: Any) -> Any:
            calls.append((np.array(event), np.array(baseline), kwargs["seed"]))
            return real_test_a(event, baseline, **kwargs)

        monkeypatch.setattr(uniformity_module, "run_test_a_on_features", test_a)
        run_pseudorandom_control(
            c_phi=1.0,
            depth=4,
            T_seconds=30,
            n_simulations=3,
            B=100,
            n_event_paths=2,
            n_baseline_paths=2,
            seed=7,
        )
        assert len(calls) == 3
        assert len({seed for _, _, seed in calls}) == 3
        for i in range(3):
            for j in range(i + 1, 3):
                assert not np.array_equal(calls[i][0], calls[j][0])
                assert not np.array_equal(calls[i][1], calls[j][1])

    def test_the_feature_is_read_through_window_network_z_series(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§5.1 steps 1–2 reach the control through the path the primary reads (reuse R1).

        The builder was a copy of ``Window.network_z_series`` → sub-path feature; a change made
        there reached neither this control nor §6.8.4, and no test failed. Oracle: level 1's value
        channels are the mean sub-path increment, linear in the series (C1), so doubling
        ``network_z_series`` doubles them.
        """
        from gcpsig.paths.window import Window

        kw: dict[str, Any] = {"n_paths": 2, "T_seconds": 30, "n_eggs_per_window": 3, "tau": 3}
        base = uniformity_module._null_subpath_features(
            seed_seq=np.random.SeedSequence(3), depth=4, **kw
        )
        real = Window.network_z_series
        monkeypatch.setattr(Window, "network_z_series", lambda self: 2.0 * real(self))
        doubled = uniformity_module._null_subpath_features(
            seed_seq=np.random.SeedSequence(3), depth=4, **kw
        )
        np.testing.assert_allclose(doubled[:, [1, 3]], 2.0 * base[:, [1, 3]], rtol=1e-12)
        assert not np.allclose(doubled[:, [1, 3]], base[:, [1, 3]])

    def test_test_a_runs_at_the_callers_c(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The c Test A receives is the c the verdict echoes, at a c that is not 1.

        Every fixture ran at c = 1.0, the value a hard-coded unscaled c would also give, so
        ``c_phi=1.0`` at the Test-A call left the suite green while the echo, which the gate's
        selected-c check reads, still said the caller's c (vacuity lens V1, mutant P10d).
        """
        got: list[float] = []

        def test_a(event: Any, baseline: Any, **kwargs: Any) -> Any:
            got.append(kwargs["c_phi"])
            return SimpleNamespace(p_value=0.5)

        monkeypatch.setattr(uniformity_module, "run_test_a_on_features", test_a)
        monkeypatch.setattr(
            uniformity_module,
            "_run_phase5_null_simulations",
            lambda **kw: (np.array([0.5]), np.array([0.5])),
        )
        result = run_pseudorandom_control(
            c_phi=0.5, depth=4, T_seconds=30, n_simulations=1, B=100, n_event_paths=2,
            n_baseline_paths=2, n_eggs_per_window=3, seed=7,
        )  # fmt: skip
        assert got == [0.5]
        assert result.config_echo["c_phi"] == 0.5

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    def test_both_arms_run_at_the_echoed_b_and_depth(
        self, monkeypatch: pytest.MonkeyPatch, control_id: str
    ) -> None:
        """Test A and ``run_phase5`` each receive the B and depth the verdict echoes.

        The gate audits the echo, and nothing read what either arm received: B → 50 at either
        call, or depth → 5 at the Phase-5 call, passed the file (vacuity lens V1, mutants P16,
        P18, P19). A Test-A B drift fails closed only because the ``None`` label at the locked B
        keeps Test A's own floor armed (seams S4); the Phase-5 arm had no such containment.
        """
        got: list[tuple[str, int, int]] = []

        def test_a(event: Any, baseline: Any, **kwargs: Any) -> Any:
            got.append(("A", kwargs["B"], kwargs["depth"]))
            return SimpleNamespace(p_value=0.5)

        p5 = SimpleNamespace(
            joint_headline=SimpleNamespace(p_value=0.5),
            second_moment=_d2(0.5),
        )

        def phase5(*args: Any, **kwargs: Any) -> Any:
            got.append(("P5", kwargs["B"], kwargs["depth"]))
            return p5

        monkeypatch.setattr(uniformity_module, "run_test_a_on_features", test_a)
        monkeypatch.setattr(uniformity_module, "run_phase5", phase5)
        result = _RUNNERS[control_id](
            c_phi=0.5, depth=4, T_seconds=6, n_simulations=2, B=97, n_event_paths=2,
            n_baseline_paths=2, n_eggs_per_window=2, seed=1,
        )  # fmt: skip
        assert sorted(got) == [("A", 97, 4)] * 2 + [("P5", 97, 4)] * 2
        assert (result.config_echo["B"], result.config_echo["depth"]) == (97, 4)

    def test_an_explicit_tau_reaches_the_builder(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """τ_s = T is §5.1's one-sub-path (whole-window) reading; the echo records it, and the
        lock-in gate refuses it (``test_aggregator``)."""
        taus, _, _ = self._spy(monkeypatch)
        result = run_pseudorandom_control(
            c_phi=1.0,
            depth=4,
            T_seconds=30,
            n_simulations=1,
            B=100,
            n_event_paths=2,
            n_baseline_paths=2,
            seed=7,
            sub_window_tau=30,
        )
        assert taus == [30] * 4
        assert result.config_echo["sub_window_tau"] == 30

    @pytest.mark.parametrize(("B", "exempt"), [(10_000, False), (9_999, True), (100, True)])
    def test_only_a_run_below_the_locked_b_is_exempted(
        self,
        monkeypatch: pytest.MonkeyPatch,
        B: int,  # noqa: N803
        exempt: bool,
    ) -> None:
        """A run at the locked B is not labelled exploratory; one below it is.

        While the runner passes B through unchanged the label cannot make the floor guard
        raise (at B ≥ 10,000 it has nothing to refuse), and the lock-in gate's B audit is the
        floor's enforcement (review, chunk 3, seams S4). It does carry behaviour in combination:
        the ``None`` label at the locked B keeps Test A's own guard armed, so a B that drifts
        between the echo and the call fails closed (vacuity lens V1's containment probe);
        ``test_both_arms_run_at_the_echoed_b_and_depth`` pins the pass-through itself.
        """
        reasons: list[str | None] = []

        def test_a(event: Any, baseline: Any, **kwargs: Any) -> Any:
            reasons.append(kwargs["exploratory_reason"])
            return SimpleNamespace(p_value=0.5)

        uniform = np.linspace(0.05, 0.95, 1)
        monkeypatch.setattr(uniformity_module, "run_test_a_on_features", test_a)
        monkeypatch.setattr(
            uniformity_module, "_run_phase5_null_simulations", lambda **_: (uniform, uniform)
        )
        run_pseudorandom_control(
            c_phi=1.0,
            depth=4,
            T_seconds=30,
            n_simulations=1,
            B=B,
            n_event_paths=2,
            n_baseline_paths=2,
            seed=7,
        )
        assert len(reasons) == 1
        assert (reasons[0] is not None) is exempt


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
        *these very parameters* the control then separated the two cases by 562×:
        clean ``ks_p = 0.0562`` (passes), broken ``ks_p = 0.0001`` (fails). The
        instrument worked perfectly; nothing read it. That is the failure this
        audit exists to find, in the control that gates Phases 3-5.

        ``n_simulations`` was raised 50 → 100 because the clean margin at 50 was
        thin (``ks_p = 0.0562``). Those numbers were the whole-window echo's. Since the
        arm moved onto §5.1's τ_s = 3 feature (review, chunk 3, K1) the same seed gives
        clean ``ks_p = 0.869`` at n = 50 and ``0.561`` at n = 100, and the catalogued
        B11 edit gives ``0.0005``, so this test still kills it, by its verdict assertion
        (``docs/phase6_diagnostics.md`` 2026-09-26, third entry). The separation depends
        on which draw B11 freezes: 6 of 8 frozen draws fall below 0.01, and two do not.
        So independence is also pinned structurally, by
        ``test_each_simulation_draws_fresh_windows_and_a_fresh_seed``. (The round-1
        record said this K–S no longer separated B11 at all. That rested on a single
        frozen seed, 12345, one of the minority draws; review, chunk 3, C2.)

        A 0.01 K–S floor, a ``fraction_below_0.05 <= 0.20`` bound and a 0.01 Phase-5 floor
        followed ``passed``; ``passed`` implies all three (K–S p > 0.05; the rate conjunct caps
        the fraction at 9 of 100; ``phase5_passed`` implies joint K–S p > 0.05), so they could
        not fail and are gone (review, chunk 3, vacuity V5). This test is one fixed draw: on a
        valid null, 2 of 31 master seeds fail it (seed 11 on the K–S, 0.043; seed 25 on the rate,
        11 of 100). A red run after a *valid* seeding change needs a multi-seed check before it
        is read as a kill.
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
        # The Phase-5 arm ran, recorded both streams, and passed; D⁽²⁾'s own verdict is the one
        # read ``passed`` does not imply (K–S p = 0.446 at this seed).
        assert result.phase5_joint_p_values.shape == (100,)
        assert result.phase5_d2_p_values.shape == (100,)
        assert result.phase5_passed is True
        assert result.criterion["phase5"]["ran"] is True
        assert result.phase5_d2_passed is True


class TestShuffledEventEndToEnd:
    """The §6.8.2 runner's own id and date echo, which no other test reads.

    This ran 50 simulations at B = 500 on 20 + 20 windows (26 s), and none of its assertions
    needed that geometry: at the smallest legal one it kills the same mutants — the §6.8.1 id on
    the §6.8.2 verdict, and either date echoed from the other end (review, chunk 3, linear M2).
    """

    @pytest.mark.parametrize("control_id", [PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID])
    def test_each_runner_files_its_own_id(self, control_id: str) -> None:
        """§6.8.1's id was pinned only inside its 54 s end-to-end run."""
        result = _RUNNERS[control_id](**_TINY_RUN)
        assert result.control_id == control_id

    def test_runs_and_records_event_dates_in_echo(self) -> None:
        result = run_shuffled_event_control(
            event_dates=(date(1998, 8, 1), date(1999, 12, 31)), **_TINY_RUN
        )
        assert result.control_id == SHUFFLED_EVENT_CONTROL_ID
        assert result.p_values.shape == (2,)
        # event_dates echoed for audit.
        assert result.config_echo["event_dates"] == {
            "start": "1998-08-01",
            "end": "1999-12-31",
        }


class TestStreamsAreIndependent:
    """The two §6.8 controls draw different windows from the same master seed.

    This asserted only that their p-value streams were not equal, which a shared draw with
    different Test-A seeds also satisfies: windows seeded without the control's salt gave the two
    controls the same data (p-value correlation 0.994), and the test passed (vacuity lens V4,
    mutant P8′). Oracle: no window matrix one control feeds Test A equals any the other feeds it.
    """

    def test_the_two_controls_draw_different_windows(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fed: dict[str, list[npt.NDArray[np.float64]]] = {}

        def capture(key: str) -> Any:
            def test_a(event: Any, baseline: Any, **kwargs: Any) -> Any:
                fed.setdefault(key, []).append(np.vstack([event, baseline]))
                return SimpleNamespace(p_value=0.5)

            return test_a

        monkeypatch.setattr(
            uniformity_module,
            "_run_phase5_null_simulations",
            lambda **kw: (np.full(3, 0.5), np.full(3, 0.5)),
        )
        kw: dict[str, Any] = {
            "c_phi": 1.0, "depth": 4, "T_seconds": 30, "n_simulations": 3, "B": 100,
            "n_event_paths": 2, "n_baseline_paths": 2, "n_eggs_per_window": 3, "seed": 1234,
        }  # fmt: skip
        for control_id in (PSEUDORANDOM_CONTROL_ID, SHUFFLED_EVENT_CONTROL_ID):
            monkeypatch.setattr(uniformity_module, "run_test_a_on_features", capture(control_id))
            _RUNNERS[control_id](**kw)
        assert len(fed[PSEUDORANDOM_CONTROL_ID]) == len(fed[SHUFFLED_EVENT_CONTROL_ID]) == 3
        assert not any(
            np.array_equal(x, y)
            for x in fed[PSEUDORANDOM_CONTROL_ID]
            for y in fed[SHUFFLED_EVENT_CONTROL_ID]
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


class TestTheResultsAreFrozen:
    """The §6.8.1/§6.8.2 results are immutable: frozen=True → False survived on both (cr3).

    Oracle: the declared contract. A verdict's result is written once and read by the gate; a
    mutable one could be altered between the verdict and its file.
    """

    def test_a_type_i_rate_check_is_frozen(self) -> None:
        import dataclasses

        check = type_i_rate_check(np.linspace(0.005, 0.995, 200))
        with pytest.raises(dataclasses.FrozenInstanceError):
            check.passed = False  # type: ignore[misc]

    def test_the_uniformity_result_is_frozen(self) -> None:
        """Building one needs a full control run, so the declaration is read, as chunk 1 did for
        ``PowerSweepResult``; the frozen=False mutant changes it."""
        assert UniformityResult.__dataclass_params__.frozen is True  # type: ignore[attr-defined]


class TestBothArmsReadTheSharedRule:
    """Review R3 (chunk 5): §6.8.1/§6.8.2's rule has one source, which §7.8-D2 also reads.

    It was composed at each site, so a conjunct added at one would have left the others behind.
    A rule that fails every stream must fail both the Test-A arm and the Phase-5 M_b arm.
    """

    def test_a_failing_rule_fails_both_arms(self, monkeypatch: pytest.MonkeyPatch) -> None:
        real_rule = uniformity_module.null_stream_rule

        def failing_rule(p: Any, *, alpha: float) -> Any:
            real = real_rule(p, alpha=alpha)
            return uniformity_module.NullStreamVerdict(ks=real.ks, rate=real.rate, passed=False)

        n = 200
        p_values = np.linspace(1.0 / (n + 1), n / (n + 1), n)
        kw: dict[str, Any] = {
            "control_id": PSEUDORANDOM_CONTROL_ID,
            "alpha": 0.05,
            "config_echo": {"B": 10_000},
            "rule": "constructed",
            "phase5_joint_p_values": p_values,
            "phase5_d2_p_values": p_values,
        }
        ok = _ks_verdict(p_values=p_values, **kw)
        assert ok.passed is True and ok.phase5_passed is True
        monkeypatch.setattr(uniformity_module, "null_stream_rule", failing_rule)
        failed = _ks_verdict(p_values=p_values, **kw)
        assert failed.passed is False and failed.phase5_passed is False


def test_the_null_stream_verdict_is_frozen() -> None:
    """A verdict a caller could rewrite after the rule ran is not a record (cr5,
    ``uniformity.py:771``)."""
    from gcpsig.controls.runners.uniformity import NullStreamVerdict

    assert NullStreamVerdict.__dataclass_params__.frozen  # type: ignore[attr-defined]
