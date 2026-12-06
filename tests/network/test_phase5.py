"""Tests for ``gcpsig.network.phase5`` — the Phase 5 runner and its battery.

Two layers:

* **Structure / determinism / validation** — fast, small windows, low ``B``.
* **Discrimination battery** (``@pytest.mark.slow``) — pushes the §6.8
  generators through the runner on faithful in-memory windows and asserts the
  §6.7 behaviour on the M_b primary (per-second cross-egg correlation matrix,
  amendment 2026-06-24): (ii) inter-egg correlation REJECTS the primary
  (Outcome 1), (iii) individual-variance inflation leaves the primary NULL and
  the D⁽²⁾ second-moment NULL (Outcome 6 + the (iv)-vs-(iii) discrimination),
  (iv) shared volatility leaves the primary NULL but D⁽²⁾ REJECTS (Outcome 8's
  nonlinear branch), and a null-vs-null control does not reject.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    SharedVolatilityGenerator,
    TrialSumGenerator,
    VarianceInflationGenerator,
)
from gcpsig.mmd import linear_mmd_squared, permutation_test, rbf_mmd_squared
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.phase5 import (
    SUMMARY_NAMES,
    Phase5Result,
    SummaryTest,
    _child_seeds,
    _second_moment,
    _second_moment_offdiag,
    run_phase5,
)
from gcpsig.network.statistics import (
    MatrixSummaryTriple,
    correlation_matrix,
    cosine_normalise,
    leading_eigenvector_participation,
    matrix_summary_triple,
    offdiagonal_mean,
)
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window

_DT = datetime(2000, 1, 1, tzinfo=timezone.utc)


def _windows(
    generator: TrialSumGenerator,
    n_windows: int,
    *,
    seed0: int,
    n_seconds: int,
    n_eggs: int = 6,
) -> list[Window]:
    """Build ``n_windows`` in-memory windows from a generator (distinct seeds)."""
    out: list[Window] = []
    for k in range(n_windows):
        trial_sums = generator.generate(n_seconds, n_eggs, seed=seed0 + k)
        out.append(
            Window(
                t_start=_DT,
                duration_seconds=n_seconds,
                egg_ids=tuple(range(1, n_eggs + 1)),
                trial_sums=trial_sums,
                valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
            )
        )
    return out


# ---------------------------------------------------------------------------
# Structure / determinism / validation (fast)
# ---------------------------------------------------------------------------


#: Every ``run_phase5`` call here is below the pre-registered ``B_PREREG`` floor, which
#: `require_prereg_permutations` requires be declared rather than passed silently (wired into
#: Phase 5 on 2026-08-27; §6.7 had specified B = 10,000 and nothing enforced it). Unit tests
#: are exactly the legitimate sub-floor case the reason string exists to make visible.
_SUB_FLOOR = "unit test — structure and determinism, not a reported verdict"

#: The battery reads REJECT/NO-REJECT decisions from the §6.8 generators, not p-value
#: magnitudes, and runs at B = _B for wall-clock. Named separately from `_SUB_FLOOR` so the
#: two reasons cannot be conflated by a later edit.
_SUB_FLOOR_BATTERY = "unit test — generator discrimination battery, decisions not magnitudes"


class TestStructure:
    def test_reports_all_fields(self) -> None:
        events = _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 5, seed0=900, n_seconds=120)
        result = run_phase5(events, baselines, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
        assert isinstance(result, Phase5Result)
        assert result.depth == 5
        assert result.B == 200
        assert result.n_event_windows == 4
        assert result.n_baseline_windows == 5
        # Four primary p-values. NOT `0 < p <= 1` — permutation.py computes
        # (1 + n_ge)/(B + 1), so that holds for every run including the pathological one
        # where every verdict sits at the floor. Assert the property the fixture supports:
        # a null-vs-null contrast does not reject.
        pv = result.primary_p_values
        assert set(pv) == {"offdiagonal_mean", "spectral_radius", "participation_ratio", "joint"}
        assert pv["joint"] > 0.05, f"null-vs-null joint rejected: {pv}"
        assert result.second_moment.result.p_value > 0.05
        # Per-summary tests expose both kernels and the directional means.
        for summary in (
            result.offdiagonal_mean,
            result.spectral_radius,
            result.participation_ratio,
        ):
            assert isinstance(summary, SummaryTest)
            assert summary.headline.B == 200
            assert summary.robustness.B == 200
        # 1/IPR against an oracle, not against its own codomain: `1 <= x <= N` holds for
        # every real eigenvector by Cauchy-Schwarz, so the range check was vacuous.
        expected = float(
            np.mean(
                [
                    leading_eigenvector_participation(correlation_matrix(z_score(w.trial_sums).T))
                    for w in events
                ]
            )
        )
        assert result.diagnostics.event_inverse_participation == pytest.approx(expected)

    def test_depth_is_accepted_but_ignored(self) -> None:
        # depth is retained for call-site compatibility but ignored — the M_b
        # primary and D⁽²⁾ are level-free (amendment 2026-06-24); it is echoed.
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        at_four = run_phase5(
            events, baselines, depth=4, B=100, seed=1, exploratory_reason=_SUB_FLOOR
        )
        at_six = run_phase5(
            events, baselines, depth=6, B=100, seed=1, exploratory_reason=_SUB_FLOOR
        )
        assert at_four.depth == 4
        assert at_six.depth == 6
        # "Ignored" is a claim about TWO runs. Echoing the value and listing the key set
        # is true of an implementation that uses `depth` for anything at all.
        assert at_four.primary_p_values == at_six.primary_p_values
        assert at_four.second_moment.result.p_value == at_six.second_moment.result.p_value

    def test_determinism_under_seed(self) -> None:
        events = _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 4, seed0=900, n_seconds=120)
        a = run_phase5(events, baselines, B=200, seed=7, exploratory_reason=_SUB_FLOOR)
        b = run_phase5(events, baselines, B=200, seed=7, exploratory_reason=_SUB_FLOOR)
        assert a.primary_p_values == b.primary_p_values
        assert a.second_moment.result.p_value == b.second_moment.result.p_value

    def test_too_few_windows_rejected(self) -> None:
        one = _windows(BinomialNullGenerator(), 1, seed0=10, n_seconds=120)
        many = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ValueError, match="≥2 event and ≥2 baseline"):
            run_phase5(one, many, B=100, exploratory_reason=_SUB_FLOOR)

    def test_invalid_b_rejected(self) -> None:
        """``B = 0`` must be rejected by the ``B < 1`` guard, not by the floor guard.

        Two guards now stand in front of this call and ``ProtocolViolationError`` subclasses
        ``ValueError``, so a bare ``pytest.raises(ValueError)`` on ``B=0`` passes whichever
        one fires — ``docs/testing_instructions.md`` §2.6. Declaring the sub-floor reason
        disarms the floor guard so this test reaches the one it is named for, and the
        assertion below pins the type as well as which guard it came from.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ValueError) as excinfo:
            run_phase5(events, baselines, B=0, exploratory_reason=_SUB_FLOOR)
        assert not isinstance(excinfo.value, ProtocolViolationError)
        # There are THREE guards, not two: `permutation_test` carries its own `B < 1`
        # check raising a plain ValueError with a byte-identical message, so deleting
        # run_phase5's guard left this green. Separate them by ORDERING against a guard of
        # a different TYPE — no message wording is pinned.
        with pytest.raises(ValueError):
            run_phase5(
                events,
                baselines,
                B=0,
                exploratory_reason=_SUB_FLOOR,
                active_set_shortfall_reason=True,  # type: ignore[arg-type]
            )
        with pytest.raises(TypeError):
            run_phase5(
                events,
                baselines,
                B=100,
                exploratory_reason=_SUB_FLOOR,
                active_set_shortfall_reason=True,  # type: ignore[arg-type]
            )

    def test_sub_floor_b_is_rejected_without_a_reason(self) -> None:
        """The §6.7 floor itself: a production-shaped call at B = 200 must not run.

        This is the guard F2 found missing. §6.7 specifies "the same MMD framework
        (B = 10,000 permutations)"; before 2026-08-27 Phase 5 checked only ``B >= 1``, so a
        reported cross-egg verdict could be computed at B = 200 with its achievable p-value
        floored at 1/201 and nothing would object.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ProtocolViolationError):
            run_phase5(events, baselines, B=200, seed=1)


# ---------------------------------------------------------------------------
# Discrimination battery (slow): the §6.8 generators through Phase 5
# ---------------------------------------------------------------------------

_T = 600
_N_EV = 16
_N_BL = 20
_B = 1000
_ALPHA = 0.05  # "does not reject" = p > _ALPHA; "rejects" = p < _ALPHA

# The joint RBF on the M_b triple is the primary verdict; the three per-summary
# coordinates are its decomposition, and any one can marginally fluctuate under
# the null (e.g. (iii)'s off-diagonal coordinate). Assertions are therefore on
# the verdict that each scenario is about: the joint for the relational
# rejection/null, the off-diagonal (correlation) coordinate for (iv)'s
# "no linear correlation", and D⁽²⁾ for the second-moment side.


def _baseline_windows() -> list[Window]:
    return _windows(BinomialNullGenerator(), _N_BL, seed0=500, n_seconds=_T)


@pytest.mark.slow
class TestDiscriminationBattery:
    def test_inter_egg_correlation_rejects_primary(self) -> None:
        # (ii): genuine inter-egg correlation -> M_b primary rejects (Outcome 1).
        events = _windows(InterEggCorrelationGenerator(rho=0.7), _N_EV, seed0=2000, n_seconds=_T)
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
        assert result.offdiagonal_mean.headline.p_value < _ALPHA
        assert result.joint_headline.p_value < _ALPHA
        # The off-diagonal mean rises under correlation (direction read off the means).
        assert result.offdiagonal_mean.event_mean > result.offdiagonal_mean.baseline_mean

    def test_variance_inflation_leaves_primary_and_second_moment_null(self) -> None:
        # (iii): individual-variance inflation -> primary verdict NULL (Outcome 6)
        # AND D⁽²⁾ NULL (the (iv)-vs-(iii) discrimination — D⁽²⁾ is blind to (iii)).
        events = _windows(
            VarianceInflationGenerator(variance_scale=3.0), _N_EV, seed0=3000, n_seconds=_T
        )
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
        assert result.joint_headline.p_value > _ALPHA  # primary verdict does not reject
        assert result.second_moment.result.p_value > _ALPHA  # D⁽²⁾ blind to (iii)

    def test_shared_volatility_null_correlation_but_second_moment_rejects(self) -> None:
        # (iv): shared volatility -> no inter-egg CORRELATION (off-diagonal null)
        # but D⁽²⁾ REJECTS (Outcome 8's nonlinear branch). The omnibus joint RBF
        # may itself flag (iv)'s spectral fingerprint (by design — def-3), so the
        # "(iv) has no linear correlation" claim is asserted on the off-diagonal
        # coordinate, and the detection on D⁽²⁾.
        events = _windows(
            SharedVolatilityGenerator(sigma_log_sd=0.8), _N_EV, seed0=4000, n_seconds=_T
        )
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
        assert result.offdiagonal_mean.headline.p_value > _ALPHA  # no inter-egg correlation
        assert result.second_moment.result.p_value < _ALPHA  # D⁽²⁾ detects the variance coupling

    def test_null_control_does_not_reject(self) -> None:
        # Null vs null (the pseudorandom / shuffled-event control essence):
        # the primary verdict and the second-moment do not reject.
        events = _windows(BinomialNullGenerator(), _N_EV, seed0=8000, n_seconds=_T)
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
        assert result.joint_headline.p_value > _ALPHA
        assert result.second_moment.result.p_value > _ALPHA


def _standardised_triples(
    event_windows: list[Window], baseline_windows: list[Window]
) -> tuple[np.ndarray, np.ndarray]:
    """Rebuild §6.7's coordinate-standardised triples from the **public** path.

    Deliberately does not call ``phase5._standardise_pooled``: §6.7's "coordinate-
    standardised feature vectors" is transcribed here from the protocol, so the oracle
    below does not read the machinery it is checking (``docs/testing_instructions.md``
    §2.3).
    """

    def triples(windows: list[Window]) -> np.ndarray:
        return np.vstack(
            [
                np.asarray(
                    matrix_summary_triple(correlation_matrix(z_score(w.trial_sums).T)),
                    dtype=np.float64,
                )
                for w in windows
            ]
        )

    event, baseline = triples(event_windows), triples(baseline_windows)
    pooled = np.vstack([event, baseline])
    mean, std = pooled.mean(axis=0), pooled.std(axis=0)
    return (event - mean) / std, (baseline - mean) / std


class TestJointKernelAssignment:
    """§6.7 pins *which* kernel is the joint headline; nothing in this surface did.

    §6.7 argues the choice at length — "The joint test on the triple uses the RBF kernel
    (median-heuristic σ) on coordinate-standardised feature vectors as the headline, with
    the linear kernel reported alongside" — and the joint headline is the Phase-5 verdict
    §7.2 zones. Measured 2026-09-08: swapping ``joint_headline`` and ``joint_robustness``
    left all 51 tests then in this file green. The only guards that noticed anywhere in the repo
    were two ``event_set_calibration`` tests asserting equality against a *second
    implementation of the same test*, which is self-consistency rather than conformance.
    """

    def test_the_joint_headline_is_rbf_and_the_robustness_is_linear(self) -> None:
        events = _windows(BinomialNullGenerator(), 5, seed0=10, n_seconds=200)
        baselines = _windows(BinomialNullGenerator(), 5, seed0=900, n_seconds=200)
        result = run_phase5(events, baselines, B=100, seed=3, exploratory_reason=_SUB_FLOOR)

        event_std, baseline_std = _standardised_triples(events, baselines)
        rbf = rbf_mmd_squared(event_std, baseline_std, sigma=None)
        linear = linear_mmd_squared(event_std, baseline_std)

        # Without this the assertions below could not tell the two kernels apart, and the
        # swap they exist to catch would pass.
        assert rbf != pytest.approx(linear, rel=1e-6), (
            f"oracle is vacuous: the two kernels agree on this fixture "
            f"(rbf={rbf!r}, linear={linear!r})"
        )
        assert result.joint_headline.observed == pytest.approx(rbf, rel=1e-12)
        assert result.joint_robustness.observed == pytest.approx(linear, rel=1e-12)


class TestActiveEggComposition:
    """§6.7's exact-active-egg-set preference, enforced at the only point that can see it.

    §6.7 prefers an exact active-egg-set match "when no exact-set match exists" falling back
    to §4.5's ±2 count criterion *with its shortfall flag*, and gives the reason: it "cancels
    the N-dependence of the spectral-radius and participation-ratio summaries in the
    event-vs-baseline contrast". Until 2026-09-08 ``run_phase5`` never read
    :attr:`Window.egg_ids`, so it could do neither. Measured on pure null-vs-null windows,
    a count mismatch legal under §4.5 criterion 3 drove the joint headline to its floor.

    Baseline *construction* stays deferred (orchestration); what is enforced here is the
    part this entry point can check — that the contrast it was handed is not composition-
    contaminated without someone saying so.
    """

    def test_mismatched_active_egg_counts_are_refused(self) -> None:
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120, n_eggs=8)
        with pytest.raises(ProtocolViolationError):
            run_phase5(events, baselines, B=100, seed=1, exploratory_reason=_SUB_FLOOR)

    def test_counts_heterogeneous_within_one_arm_are_refused_too(self) -> None:
        """Both arms are pooled: a mixed *event* arm contaminates the contrast identically."""
        mixed = _windows(BinomialNullGenerator(), 2, seed0=10, n_seconds=120, n_eggs=6) + _windows(
            BinomialNullGenerator(), 2, seed0=50, n_seconds=120, n_eggs=8
        )
        baselines = _windows(BinomialNullGenerator(), 4, seed0=900, n_seconds=120, n_eggs=6)
        with pytest.raises(ProtocolViolationError):
            run_phase5(mixed, baselines, B=100, seed=1, exploratory_reason=_SUB_FLOOR)

    def test_the_shortfall_flag_permits_the_fallback_and_is_recorded(self) -> None:
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120, n_eggs=8)
        result = run_phase5(
            events,
            baselines,
            B=100,
            seed=1,
            exploratory_reason=_SUB_FLOOR,
            active_set_shortfall_reason="no exact-set match in the baseline pool",
        )
        assert result.active_egg_counts == (6, 8)
        assert result.active_set_shortfall == "no exact-set match in the baseline pool"

    def test_a_declared_shortfall_survives_equal_counts(self) -> None:
        """The flag records the caller's declaration, not the runner's count check.

        §6.7's preference is on the active-egg **set**; the ±2 count criterion is the
        *fallback*. A caller can be in the fallback regime — no exact-set match existed —
        and still land on equal counts. Echoing only on a count mismatch made
        ``Phase5Result`` assert *no shortfall was taken* for exactly that case, which is a
        false disclosure rather than a missing one.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120, n_eggs=6)
        result = run_phase5(
            events,
            baselines,
            B=100,
            seed=1,
            exploratory_reason=_SUB_FLOOR,
            active_set_shortfall_reason="no exact-set match in the baseline pool",
        )
        assert result.active_egg_counts == (6,)
        assert result.active_set_shortfall == "no exact-set match in the baseline pool"

    def test_matched_counts_need_no_flag_and_record_none(self) -> None:
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120, n_eggs=6)
        result = run_phase5(events, baselines, B=100, seed=1, exploratory_reason=_SUB_FLOOR)
        assert result.active_egg_counts == (6,)
        assert result.active_set_shortfall is None

    def test_egg_identity_is_deliberately_not_checked(self) -> None:
        """Disjoint egg ids at equal N are accepted — measured to be bit-identical.

        The tempting fix was an exact-*set* check. Measured first: the same null contrast
        with events on eggs 1-6 and baselines on eggs 11-16 returns a bit-identical p-value
        to the same-set contrast, because ``run_phase5`` reads the ids only to count them.
        A set check would have refused a contrast that is provably unaffected, so the guard
        is on the count — the property that is load-bearing.
        """
        events = _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=200, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 4, seed0=900, n_seconds=200, n_eggs=6)
        relabelled = [
            Window(
                t_start=w.t_start,
                duration_seconds=w.duration_seconds,
                egg_ids=tuple(i + 10 for i in w.egg_ids),
                trial_sums=w.trial_sums,
                valid_mask=w.valid_mask,
            )
            for w in baselines
        ]
        same_set = run_phase5(events, baselines, B=200, seed=5, exploratory_reason=_SUB_FLOOR)
        disjoint = run_phase5(events, relabelled, B=200, seed=5, exploratory_reason=_SUB_FLOOR)
        assert disjoint.active_egg_counts == (6,)
        assert disjoint.active_set_shortfall is None
        assert disjoint.primary_p_values == same_set.primary_p_values

    def test_a_blank_shortfall_reason_does_not_silence_the_guard(self) -> None:
        """``""`` is the canonical placeholder and defeated both halves of the design.

        It is exactly as cheap to type as ``True`` — which the ``TypeError`` branch
        rejects — it silenced the count guard, and it then made
        ``Phase5Result.active_set_shortfall`` **falsy**, so ``if result.active_set_shortfall:``
        read as *no shortfall was declared*. That is the false disclosure the
        unconditional echo had just removed, reintroduced through the boundary value.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120, n_eggs=8)
        for placeholder in ("", "   "):
            with pytest.raises(ValueError):
                run_phase5(
                    events,
                    baselines,
                    B=100,
                    seed=1,
                    exploratory_reason=_SUB_FLOOR,
                    active_set_shortfall_reason=placeholder,
                )

    def test_a_blank_exploratory_reason_does_not_run_a_verdict(self) -> None:
        """The sibling hole, twenty lines from the one round 3 closed.

        ``require_prereg_permutations`` checks ``isinstance(..., str)`` then returns, so
        ``""`` walks through the guard that rejects ``True`` — and ``run_phase5`` is the
        sole §6.7 verdict entry point, so a blank reason ran a reported verdict at B = 50.
        The canonical fix belongs in ``mmd.permutation``; this is the in-surface half, and
        the in-surface defect is that one function validated one of its two reason
        parameters.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        for placeholder in ("", "   "):
            with pytest.raises(ValueError):
                run_phase5(events, baselines, B=50, seed=1, exploratory_reason=placeholder)

    def test_the_shortfall_opt_out_is_a_reason_not_a_boolean(self) -> None:
        """A bare ``True`` must not disarm the guard — the same design as ``B``'s opt-out."""
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120, n_eggs=6)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120, n_eggs=8)
        with pytest.raises(TypeError):
            run_phase5(
                events,
                baselines,
                B=100,
                seed=1,
                exploratory_reason=_SUB_FLOOR,
                active_set_shortfall_reason=True,  # type: ignore[arg-type]
            )


class TestCoverageDisclosure:
    """§6.7 fixes N and says nothing about coverage; the summaries depend on both.

    Measured 2026-09-08 (``docs/phase5_diagnostics.md``): on null data the participation
    ratio is ``N / (1 + (N−1)/(c·T))`` to measurement precision, so the *effective*
    sample ``c·T`` moves it exactly as ``N`` does. A coverage imbalance inside §4.5
    criterion 5's ±0.10 drives the joint headline to its floor with no effect present,
    and ``active_egg_counts`` reports ``N`` uniform throughout. Recorded rather than
    gated: choosing a coverage tolerance is a pre-registration matter.
    """

    @staticmethod
    def _gapped(n: int, *, seed0: int, n_eggs: int, coverage: float) -> list[Window]:
        """Windows with whole SECONDS dropped — ``build_window``'s documented gap shape."""
        rng = np.random.default_rng(seed0)
        out: list[Window] = []
        for k in range(n):
            trial_sums = BinomialNullGenerator().generate(240, n_eggs, seed=seed0 + k)
            trial_sums = np.asarray(trial_sums, dtype=np.float64)
            if coverage < 1.0:
                drop = rng.choice(240, size=round((1.0 - coverage) * 240), replace=False)
                trial_sums[drop, :] = np.nan
            out.append(
                Window(
                    t_start=_DT,
                    duration_seconds=240,
                    egg_ids=tuple(range(1, n_eggs + 1)),
                    trial_sums=trial_sums,
                    valid_mask=~np.isnan(trial_sums),
                )
            )
        return out

    def test_d2_is_coverage_invariant_after_the_2026_09_08_amendment(self) -> None:
        """D⁽²⁾ with unmeasured cells excluded — the amendment's whole point.

        Before it, ``u_i(t) = −⟨z_i²⟩`` at every imputed second, landing on every egg
        at once: a rank-1 common factor, which is what generator (iv) injects. On pure
        null data a coverage imbalance drove D⁽²⁾ to its p-floor, manufacturing §6.7's
        *purely-nonlinear-coupling* reading from an archive gap.
        """
        # Exact form of the claim: masking seconds must equal DELETING them.
        # Deterministic, so it cannot pass on a lucky draw — the first version of this
        # test asserted a mean-difference bound that sampling noise alone exceeded at
        # n_eggs = 6, and the residual pointed the wrong way for contamination.
        rng = np.random.default_rng(11)
        full = BinomialNullGenerator().generate(400, 6, seed=5).astype(np.float64)
        gap = rng.choice(400, size=60, replace=False)
        masked = full.copy()
        masked[gap, :] = np.nan
        kept = np.setdiff1d(np.arange(400), gap)

        def _win(trial_sums: np.ndarray) -> Window:
            return Window(
                t_start=_DT,
                duration_seconds=trial_sums.shape[0],
                egg_ids=tuple(range(1, 7)),
                trial_sums=trial_sums,
                valid_mask=~np.isnan(trial_sums),
            )

        assert _second_moment_offdiag(_win(masked)) == _second_moment_offdiag(_win(full[kept]))

    def test_d2_survives_per_egg_missingness_at_production_n(self) -> None:
        """The archive's gaps are per-egg, and a per-SECOND rule collapses on them.

        Measured on the one real day (``tests/fixtures/basketdata-1998-08-21.csv``):
        cell coverage 0.9171, fully-measured seconds 0.7007 against ∏ᵢcᵢ = 0.7057, and
        **no** second lacking every egg. Retention under a per-second rule is ``c^N`` —
        6 of 900 at N = 65, c = 0.9171 — and the D⁽²⁾ it returned there was **+0.0187**,
        a larger artefact than leaving the imputation in place. Excluding unmeasured
        *cells* costs no other egg's data.
        """
        rng = np.random.default_rng(4242)
        trial_sums = BinomialNullGenerator().generate(900, 65, seed=1).astype(np.float32)
        trial_sums[rng.random((900, 65)) > 0.9171] = np.nan
        window = Window(
            t_start=_DT,
            duration_seconds=900,
            egg_ids=tuple(range(1, 66)),
            trial_sums=trial_sums,
            valid_mask=~np.isnan(trial_sums),
        )
        fully_measured = int(window.valid_mask.all(axis=1).sum())
        assert fully_measured < 50, (
            f"fixture no longer exercises the collapse (fully-measured {fully_measured})"
        )
        # Null data: D⁽²⁾ must stay near zero. At THIS fixture there is exactly 1
        # fully-measured second and the per-second rule does not return a value at all —
        # zero Gram diagonal, `cosine_normalise` raises. Over 20 mask draws at this
        # geometry it raises in 12 and returns up to 0.0136 in the other 8, against
        # 0.000485 unfixed. (This comment cited "+0.0187 here" for a figure measured at a
        # different geometry; the direction held, the number did not occur here.)
        assert abs(_second_moment_offdiag(window)) < 0.005

    def test_d2_leaves_out_every_pair_of_an_unmeasured_egg(self) -> None:
        """An egg with no measured second has no valued pair (§6.7, amendment 2026-12-06, sixth
        entry): its four pairs are left out and counted, and D⁽²⁾ is the mean over the other six.
        Until that amendment the window raised. Oracle: the same window without the egg, whose
        six pairs all have a value."""
        trial_sums = BinomialNullGenerator().generate(300, 5, seed=2).astype(np.float32)
        trial_sums[:, 2] = np.nan
        window = Window(
            t_start=_DT,
            duration_seconds=300,
            egg_ids=(11, 12, 13, 14, 15),
            trial_sums=trial_sums,
            valid_mask=~np.isnan(trial_sums),
        )
        kept = trial_sums[:, [0, 1, 3, 4]]
        without = Window(
            t_start=_DT,
            duration_seconds=300,
            egg_ids=(11, 12, 14, 15),
            trial_sums=np.ascontiguousarray(kept),
            valid_mask=~np.isnan(kept),
        )
        value, left_out = _second_moment(window)
        assert left_out == 4 and _second_moment(without)[1] == 0
        assert value == pytest.approx(_second_moment_offdiag(without), rel=1e-12, abs=1e-15)

    def test_d2_no_longer_reads_a_coverage_gap_as_coupling(self) -> None:
        """The end-to-end consequence, at a geometry where the noise floor is small."""
        events = self._gapped(10, seed0=10, n_eggs=20, coverage=1.0)
        baselines = self._gapped(10, seed0=900, n_eggs=20, coverage=0.85)
        result = run_phase5(events, baselines, B=200, seed=4, exploratory_reason=_SUB_FLOOR)
        assert result.second_moment.result.p_value > 0.05

    def test_d2_is_byte_identical_at_full_coverage(self) -> None:
        """The restriction selects every second when nothing is missing.

        This is what makes every D⁽²⁾ measurement recorded before 2026-09-08
        ``unaffected`` rather than merely argued to be — see the amendment's
        measurement-cascade field.
        """
        windows = _windows(BinomialNullGenerator(), 1, seed0=77, n_seconds=400, n_eggs=6)
        window = windows[0]
        z = z_score(window.trial_sums)
        squared = z * z
        u = squared - squared.mean(axis=0, keepdims=True)
        unrestricted = offdiagonal_mean(cosine_normalise(u.T @ u))
        assert _second_moment_offdiag(window) == unrestricted

    def test_per_arm_coverage_is_reported(self) -> None:
        """Reported as the arm MEAN, and the arm is deliberately not uniform.

        The first version of this test built every window in an arm at one coverage, so
        mean and median coincided and ``np.mean -> np.median`` survived the mutation
        campaign. A skewed arm separates them: three windows at 1.0 and one at 0.6 have
        mean 0.90 and median 1.0.
        """
        events = self._gapped(3, seed0=10, n_eggs=6, coverage=1.0) + self._gapped(
            1, seed0=50, n_eggs=6, coverage=0.6
        )
        baselines = self._gapped(4, seed0=900, n_eggs=6, coverage=0.75)
        result = run_phase5(events, baselines, B=100, seed=1, exploratory_reason=_SUB_FLOOR)
        # DIFFERENT per arm: with both at 0.90 the two fields were interchangeable and a
        # source-side swap left the whole surface green — and the arm-to-arm DIFFERENCE is
        # the entire point of the disclosure.
        assert result.event_coverage == pytest.approx(0.90, abs=0.01)
        assert result.baseline_coverage == pytest.approx(0.75, abs=0.01)
        # The existing guard cannot see this: N is uniform across both arms.
        assert result.active_egg_counts == (6,)


class TestSummaryNameOrdering:
    """``SUMMARY_NAMES`` re-types ``MatrixSummaryTriple``'s field order across a module
    boundary, and the coupling between them is **positional**.

    ``_summarise_window`` does ``np.asarray(matrix_summary_triple(m_b))``; ``run_phase5``
    then slices ``event_triples[:, col:col+1]`` under ``enumerate(SUMMARY_NAMES)`` and
    assigns ``summary_tests[0]/[1]/[2]`` to the named ``Phase5Result`` fields. So the
    NamedTuple's declaration order *is* the column order, and nothing said so.

    Measured 2026-09-08: swapping ``spectral_radius`` and ``participation_ratio`` in the
    declaration leaves **all 77 tests in this surface green** — ``matrix_summary_triple``
    builds the tuple by keyword, so it stays internally correct and
    ``test_triple_matches_individual`` still passes — while every §6.7 p-value is filed
    under the wrong summary name. It was caught 12.5 minutes away in another package by two
    ``test_outcome8_control.py`` cases, presenting as *"the Outcome-8 control failed"* —
    which under ``CLAUDE.md`` reads as a §7.5 calibration failure needing an amendment
    rather than as a two-line naming bug. ``power_sweep`` routes the §7.4 Outcome 1/6/8
    discrimination on ``eff["spectral_radius"]``.
    """

    def test_summary_names_match_the_triple_field_order(self) -> None:
        assert SUMMARY_NAMES == MatrixSummaryTriple._fields

    def test_each_reported_field_carries_its_own_name(self) -> None:
        """The SECOND positional joint, which the field-order pin above cannot see.

        ``run_phase5`` slices columns under ``enumerate(SUMMARY_NAMES)`` and then assigns
        ``summary_tests[0]/[1]/[2]`` to three *named* ``Phase5Result`` fields. That is a
        second, independent coupling. Measured 2026-09-08: swapping the last two
        assignments leaves the whole surface green while ``result.spectral_radius.name``
        reads ``"participation_ratio"`` — every §6.7 p-value filed under the wrong summary,
        which is exactly what the class was added to prevent and did not.

        A set comparison of ``primary_p_values``' keys cannot catch it: those keys are
        string literals, so the comparison is order-blind and result-blind.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        result = run_phase5(events, baselines, B=100, seed=1, exploratory_reason=_SUB_FLOOR)
        assert (
            result.offdiagonal_mean.name,
            result.spectral_radius.name,
            result.participation_ratio.name,
        ) == SUMMARY_NAMES
        assert set(result.primary_p_values) == {*SUMMARY_NAMES, "joint"}


class TestStudy2D2Agreement:
    """Phase 5 and Study 2 §15 hold two implementations of one pre-registered object.

    ``squared_increment_correlation_matrix`` is ``correlation_matrix(np.square(...))`` with
    no cell exclusion; ``_second_moment_offdiag`` excludes unmeasured cells (amendment
    2026-09-08, second entry). They must agree wherever Study 2 operates — which is
    everywhere, because ``proposal_study2.tex`` pre-commits Study 2 to **complete-case
    bins**. That pre-commitment is a sentence in a ``.tex`` and no code enforces it, so this
    is the pin: if the binning rule is relaxed, or either construction moves, this fails
    instead of the two silently diverging.

    Below full coverage they differ *by design* — measured 0.0718 against 0.000098 at
    c = 0.85 on null data, the artefact the amendment removed from Phase 5 and which Study 2
    is protected from by its binning rule rather than by its code.
    """

    def test_the_two_constructions_agree_at_full_coverage(self) -> None:
        from gcpsig.study2.gdelt.sweep.structure.matrix import (
            squared_increment_correlation_matrix,
        )

        for seed in (1, 2, 3, 4, 5):
            trial_sums = BinomialNullGenerator().generate(400, 8, seed=seed)
            window = Window(
                t_start=_DT,
                duration_seconds=400,
                egg_ids=tuple(range(1, 9)),
                trial_sums=trial_sums,
                valid_mask=np.ones((400, 8), dtype=bool),
            )
            study2 = offdiagonal_mean(
                squared_increment_correlation_matrix(z_score(window.trial_sums).T)
            )
            # Tolerance, not `==`: re-measured 2026-09-08, bit-identical in 5/20 seeds
            # with max |diff| 4.77e-17 on values of magnitude 2e-5 to 2e-2 — so the
            # bound is ~20x the worst residual and ~1e-13 relative. Asserting equality
            # would be flaky by construction. (The first version of this comment said
            # 14/20 and 6.3e-17; both were stale and both moved in the direction that
            # strengthens the choice.)
            assert _second_moment_offdiag(window) == pytest.approx(study2, abs=1e-15)


class TestD2UnderTheAlternative:
    """The regime all four D⁽²⁾ coverage tests miss, and miss *doubly*.

    *Resolved by amendment 2026-12-04 (third entry):* D⁽²⁾ is now normalised pair by pair over
    the seconds both eggs measured, so it no longer attenuates by the coverage, and the
    separation test below, an ``xfail(strict=True)`` until then, passes. The history follows.

    ``_gapped`` drops whole SECONDS (shared gaps, so every pair's overlap is 1 and there
    is nothing to attenuate) and every one of those tests uses ``BinomialNullGenerator``
    (ρ = 0, so there is no coupling to attenuate either). The bias in
    ``_second_moment_offdiag``'s available-case normalisation therefore cannot appear in
    any of them — it needs real coupling *and* the archive's independent per-cell gaps.

    Measured 2026-09-08, both arms carrying IDENTICAL true coupling, only coverage
    differing by 0.10 (the §4.5 criterion-5 bound), N = 30, T = 900:

    ======================  ===============  ==================
    generator               shared gaps      independent gaps
    ======================  ===============  ==================
    pure null                      0.20 sd             0.05 sd
    real second-moment             0.06 sd        **5.61 sd**
    ======================  ===============  ==================

    Round 4 established that the archive's gaps are independent and corrected the
    construction for it; the validation was never re-run in the regime that correction
    established. That is the same defect shape as the one it fixed.
    """

    @staticmethod
    def _arm(gen: TrialSumGenerator, coverage: float, seed0: int) -> list[Window]:
        """Windows with INDEPENDENT per-cell gaps — the shape the real archive has."""
        out: list[Window] = []
        for k in range(12):
            trial_sums = np.asarray(gen.generate(600, 20, seed=seed0 + k), dtype=np.float32)
            rng = np.random.default_rng(seed0 + k + 7777)
            trial_sums[rng.random((600, 20)) > coverage] = np.nan
            out.append(
                Window(
                    t_start=_DT,
                    duration_seconds=600,
                    egg_ids=tuple(range(1, 21)),
                    trial_sums=trial_sums,
                    valid_mask=~np.isnan(trial_sums),
                )
            )
        return out

    def test_the_value_is_flat_in_coverage(self) -> None:
        """Pairwise-complete normalisation (amendment 2026-12-04, third entry): a correlation.

        Oracle: under independent per-cell gaps the pair's common seconds are a random subset,
        so the correlation estimated on them does not depend on the coverage. The earlier
        marginal-denominator estimator, computed beside it, scales by ≈ c on the same windows,
        which is what makes this test able to fail.
        """
        gen = SharedVolatilityGenerator(sigma_log_sd=0.5)
        full_windows, gapped_windows = self._arm(gen, 1.0, 100), self._arm(gen, 0.80, 100)
        full = np.mean([_second_moment_offdiag(w) for w in full_windows])
        gapped = np.mean([_second_moment_offdiag(w) for w in gapped_windows])
        assert gapped / full == pytest.approx(1.0, abs=0.05)
        earlier = np.mean([_marginal_denominator_d2(w) for w in gapped_windows])
        assert earlier / full == pytest.approx(0.80, abs=0.06)

    def test_equal_coupling_with_unequal_coverage_does_not_separate(self) -> None:
        gen = SharedVolatilityGenerator(sigma_log_sd=0.5)
        event = np.array([_second_moment_offdiag(w) for w in self._arm(gen, 0.82, 100)])
        baseline = np.array([_second_moment_offdiag(w) for w in self._arm(gen, 0.92, 900)])
        sd = np.sqrt((event.std() ** 2 + baseline.std() ** 2) / 2)
        separation = abs(event.mean() - baseline.mean()) / (sd * np.sqrt(2 / len(event)))
        assert separation < 2.0


def _demeaned_squares(window: Window) -> tuple[np.ndarray, np.ndarray]:
    """§6.7's u_i(t) = z_i(t)² − ⟨z_i²⟩ over egg i's own measured seconds, zero where unmeasured."""
    z = z_score(window.trial_sums)
    valid = window.valid_mask
    squared = z * z
    mean = (squared * valid).sum(axis=0) / valid.sum(axis=0)
    return np.where(valid, squared - mean, 0.0), valid


def _marginal_denominator_d2(window: Window) -> float:
    """D⁽²⁾ as it was until amendment 2026-12-04 (third entry): the Gram ``uᵀu`` cosine-normalised
    by its own diagonal, so each egg's norm runs over its own measured seconds."""
    u, _ = _demeaned_squares(window)
    return offdiagonal_mean(cosine_normalise(u.T @ u))


def _pairwise_complete_by_hand(window: Window) -> tuple[float, int]:
    """D⁽²⁾ written out pair by pair from amendment 2026-12-04 (third entry): each pair's
    correlation Σuᵢuⱼ / √(Σuᵢ² Σuⱼ²), every sum over the seconds both eggs measured; a pair
    with no such second, or a zero sum of squares for either egg, has no value and is counted."""
    u, valid = _demeaned_squares(window)
    values: list[float] = []
    left_out = 0
    n = u.shape[1]
    for i in range(n):
        for j in range(i + 1, n):
            common = valid[:, i] & valid[:, j]
            a = float((u[common, i] ** 2).sum())
            b = float((u[common, j] ** 2).sum())
            if not common.any() or a <= 0.0 or b <= 0.0:
                left_out += 1
                continue
            values.append(float((u[common, i] * u[common, j]).sum()) / np.sqrt(a * b))
    return float(np.mean(values)), left_out


def _with_gaps(window: Window, missing: np.ndarray) -> Window:
    trial_sums = np.array(window.trial_sums, dtype=np.float32)
    trial_sums[missing] = np.nan
    return Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=window.egg_ids,
        trial_sums=trial_sums,
        valid_mask=~missing,
    )


class TestD2IsPairwiseComplete:
    """§6.7's D⁽²⁾ under amendment 2026-12-04 (third entry): each pair normalised over the seconds
    both eggs measured, a pair with no value left out of the mean and counted."""

    _GENERATORS = (
        BinomialNullGenerator(),
        SharedVolatilityGenerator(sigma_log_sd=0.3),
        InterEggCorrelationGenerator(rho=0.05),
    )

    @pytest.mark.parametrize("generator", _GENERATORS, ids=lambda g: type(g).__name__)
    def test_full_coverage_is_the_earlier_estimator_to_the_bit(
        self, generator: TrialSumGenerator
    ) -> None:
        """Production shape, 65 eggs and 900 s: the norms come from the Gram's own diagonal."""
        for window in _windows(generator, 3, seed0=41, n_seconds=900, n_eggs=65):
            assert _second_moment(window) == (_marginal_denominator_d2(window), 0)

    def test_whole_second_gaps_are_the_earlier_estimator_to_the_bit(self) -> None:
        """Every egg misses the same seconds, so each pair's common seconds are both eggs' own."""
        rng = np.random.default_rng(5)
        for window in _windows(
            SharedVolatilityGenerator(0.3), 3, seed0=7, n_seconds=900, n_eggs=65
        ):
            missing = np.repeat(rng.random((900, 1)) < 0.15, 65, axis=1)
            gapped = _with_gaps(window, missing)
            assert _second_moment(gapped) == (_marginal_denominator_d2(gapped), 0)

    def test_independent_gaps_give_the_pairwise_complete_value(self) -> None:
        rng = np.random.default_rng(6)
        for window in _windows(
            SharedVolatilityGenerator(0.3), 3, seed0=9, n_seconds=900, n_eggs=20
        ):
            gapped = _with_gaps(window, rng.random((900, 20)) < 0.2)
            value, left_out = _second_moment(gapped)
            by_hand, hand_left_out = _pairwise_complete_by_hand(gapped)
            assert value == pytest.approx(by_hand, rel=1e-10, abs=1e-15)
            assert left_out == hand_left_out == 0
            assert value != _marginal_denominator_d2(gapped)

    def test_a_pair_with_no_common_second_is_left_out_and_counted(self) -> None:
        (window,) = _windows(SharedVolatilityGenerator(0.3), 1, seed0=13, n_seconds=600)
        missing = np.zeros((600, 6), dtype=bool)
        missing[300:, 0] = True  # egg 1 measures seconds 0-299 only
        missing[:300, 1] = True  # egg 2 measures seconds 300-599 only
        gapped = _with_gaps(window, missing)
        value, left_out = _second_moment(gapped)
        by_hand, hand_left_out = _pairwise_complete_by_hand(gapped)
        assert left_out == hand_left_out == 1
        assert value == pytest.approx(by_hand, rel=1e-10, abs=1e-15)
        assert _second_moment_offdiag(gapped) == value

    def test_a_window_with_no_pair_that_has_a_value_has_no_d2(self) -> None:
        """A window where no pair has a value has no D⁽²⁾ (amendment 2026-12-06, sixth entry):
        ``None``, its one pair counted; the number-returning reader refuses it. Mirror: the same
        window without its gaps has a value."""
        (window,) = _windows(BinomialNullGenerator(), 1, seed0=17, n_seconds=600, n_eggs=2)
        missing = np.zeros((600, 2), dtype=bool)
        missing[300:, 0] = True
        missing[:300, 1] = True
        assert _second_moment(_with_gaps(window, missing)) == (None, 1)
        with pytest.raises(ValueError):
            _second_moment_offdiag(_with_gaps(window, missing))
        value, left_out = _second_moment(window)
        assert value is not None and left_out == 0

    def test_run_phase5_reads_the_estimator_and_reports_each_windows_pairs(self) -> None:
        """Through Phase 5's entry point: the arm means are the windows' pairwise-complete values,
        and each window's pairs left out are reported in order."""
        events = _windows(SharedVolatilityGenerator(0.3), 4, seed0=50, n_seconds=600)
        missing = np.zeros((600, 6), dtype=bool)
        missing[300:, 0] = True
        missing[:300, 1] = True
        events = [_with_gaps(w, missing) if k % 2 == 0 else w for k, w in enumerate(events)]
        baselines = _windows(SharedVolatilityGenerator(0.3), 5, seed0=950, n_seconds=600)
        result = run_phase5(events, baselines, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
        moment = result.second_moment
        assert moment.event_pairs_left_out == (1, 0, 1, 0)
        assert moment.baseline_pairs_left_out == (0, 0, 0, 0, 0)
        hand = np.array([[_pairwise_complete_by_hand(w)[0]] for w in events])
        assert moment.event_mean == pytest.approx(float(hand.mean()), rel=1e-10)
        earlier = np.array([[_marginal_denominator_d2(w)] for w in baselines])
        assert moment.baseline_mean == float(earlier.mean())


class TestChildSeedWiring:
    """Which child stream feeds which reported quantity — the coupling the ``seed``
    docstring calls load-bearing and nothing tested.

    ``run_phase5`` argues that each summary's linear headline and its RBF robustness arm
    share a stream, "so a difference between them is attributable to the kernel rather
    than to different draws", and the same for the joint pair; five streams serve five
    reported quantities. ``test_determinism_under_seed`` compares a run against *itself*,
    so it is satisfied by any wiring at all.

    Measured 2026-09-08: four independent reassignments — reversing the five child seeds,
    offsetting each robustness seed by 1, moving ``joint_robustness`` onto the D² stream,
    and pointing D² at the first summary's stream — each changed every reported p-value
    and left all 84 tests green.

    The oracle recomputes the nine ``permutation_test`` calls from ``_child_seeds`` and
    the documented slot map. It is a mapping claim, so re-deriving the map is the point;
    the *statistics* come from the public ``gcpsig.mmd`` entry points, not from
    ``phase5``'s private wrappers.
    """

    B = 200
    SEED = 17

    def _fixture(self) -> tuple[list[Window], list[Window]]:
        return (
            _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=150),
            _windows(BinomialNullGenerator(), 4, seed0=900, n_seconds=150),
        )

    def test_every_reported_test_lands_on_its_documented_stream(self) -> None:
        """On the registered triple, so the oracle computes the triples by hand; the standardised
        triple has its own tests (``TestTheTripleAgainstItsOwnNull``)."""
        events, baselines = self._fixture()
        result = run_phase5(
            events,
            baselines,
            B=self.B,
            seed=self.SEED,
            exploratory_reason=_SUB_FLOOR,
            null_draws=None,
        )
        seeds = _child_seeds(self.SEED, 5)

        def triples(windows: list[Window]) -> np.ndarray:
            return np.vstack(
                [
                    np.asarray(
                        matrix_summary_triple(correlation_matrix(z_score(w.trial_sums).T)),
                        dtype=np.float64,
                    )
                    for w in windows
                ]
            )

        event_t, baseline_t = triples(events), triples(baselines)

        # Slots 0-2: one per summary, SHARED between the linear headline and the RBF
        # robustness arm. Sharing is the documented design, so both are pinned to the
        # same seed; a per-arm offset breaks this.
        reported = (result.offdiagonal_mean, result.spectral_radius, result.participation_ratio)
        for col, summary in enumerate(reported):
            ev, bl = event_t[:, col : col + 1], baseline_t[:, col : col + 1]
            headline = permutation_test(ev, bl, linear_mmd_squared, self.B, seed=seeds[col])
            robustness = permutation_test(
                ev, bl, lambda a, b: rbf_mmd_squared(a, b, sigma=None), self.B, seed=seeds[col]
            )
            assert summary.headline.p_value == headline.p_value, summary.name
            assert summary.robustness.p_value == robustness.p_value, summary.name

        # Slot 3: the joint pair, also shared between its two kernels.
        pooled = np.vstack([event_t, baseline_t])
        mean, std = pooled.mean(axis=0), pooled.std(axis=0)
        std = np.where(std > 0.0, std, 1.0)
        ev_std, bl_std = (event_t - mean) / std, (baseline_t - mean) / std
        assert (
            result.joint_headline.p_value
            == permutation_test(
                ev_std,
                bl_std,
                lambda a, b: rbf_mmd_squared(a, b, sigma=None),
                self.B,
                seed=seeds[3],
            ).p_value
        )
        assert (
            result.joint_robustness.p_value
            == permutation_test(ev_std, bl_std, linear_mmd_squared, self.B, seed=seeds[3]).p_value
        )

        # Slot 4: D2, which must not reuse any of the four above.
        ev_d2 = np.array([[_second_moment_offdiag(w)] for w in events])
        bl_d2 = np.array([[_second_moment_offdiag(w)] for w in baselines])
        assert (
            result.second_moment.result.p_value
            == permutation_test(ev_d2, bl_d2, linear_mmd_squared, self.B, seed=seeds[4]).p_value
        )


# ---------------------------------------------------------------------------
# The triple against its own null (amendment 2026-11-27)
# ---------------------------------------------------------------------------


class TestTheTripleAgainstItsOwnNull:
    """§6.7's summaries read less their null mean, over their null SD, window by window."""

    def _window(self, n_eggs: int, *, seed: int, gap: int = 0, start_s: int = 0) -> Window:
        trial_sums = BinomialNullGenerator().generate(300, n_eggs, seed=seed).astype(np.float32)
        valid = np.ones((300, n_eggs), dtype=bool)
        valid[:gap] = False
        trial_sums[~valid] = np.nan
        return Window(
            t_start=_DT + timedelta(seconds=start_s),
            duration_seconds=300,
            egg_ids=tuple(range(1, n_eggs + 1)),
            trial_sums=trial_sums,
            valid_mask=valid,
        )

    def test_the_batched_draws_are_the_production_summaries_draw_by_draw(self) -> None:
        import gcpsig.network.phase5 as p5

        valid = np.ones((200, 5), dtype=bool)
        valid[:30] = False
        valid[50:60, 2] = False
        got = p5.null_moments(valid, draws=73, seed=np.random.SeedSequence(4))
        rng = np.random.default_rng(np.random.SeedSequence(4))
        rows = []
        for first in range(0, 73, p5._NULL_CHUNK):
            k = min(p5._NULL_CHUNK, 73 - first)
            z = rng.standard_normal((k, 200, 5))
            for draw in np.where(valid[None], z, 0.0):
                rows.append(matrix_summary_triple(correlation_matrix(draw.T)))
        rows_a = np.asarray(rows, dtype=np.float64)
        np.testing.assert_allclose(got[0], rows_a.mean(axis=0), rtol=1e-10, atol=1e-13)
        np.testing.assert_allclose(got[1], rows_a.std(axis=0, ddof=1), rtol=1e-8)

    def test_a_windows_triple_is_its_registered_one_against_its_seeded_null(self) -> None:
        import gcpsig.network.phase5 as p5

        w = self._window(6, seed=1, gap=40, start_s=900)
        moments = p5.null_moments(w.valid_mask, draws=300, seed=p5.window_null_seed(w))
        want = (p5.registered_triple(w) - moments[0]) / moments[1]
        np.testing.assert_array_equal(p5.standardised_triple(w, draws=300), want)
        again = self._window(6, seed=1, gap=40, start_s=900)
        np.testing.assert_array_equal(
            p5.standardised_triple(again, draws=300), p5.standardised_triple(w, draws=300)
        )
        other = self._window(6, seed=1, gap=40, start_s=1_800)
        assert not np.array_equal(
            p5.standardised_triple(other, draws=300), p5.standardised_triple(w, draws=300)
        )

    def test_an_egg_count_moves_the_registered_ratio_and_not_the_standardised_one(self) -> None:
        import gcpsig.network.phase5 as p5

        def ratios(n: int, *, standardised: bool) -> float:
            values = []
            for k in range(30):
                w = self._window(n, seed=100 * n + k, start_s=k)
                t = (
                    p5.standardised_triple(w, draws=200)
                    if standardised
                    else p5.registered_triple(w)
                )
                values.append(t[2])
            return float(np.mean(values))

        assert ratios(10, standardised=False) - ratios(6, standardised=False) == pytest.approx(
            4.0, abs=0.3
        )
        assert abs(ratios(10, standardised=True)) < 0.6
        assert abs(ratios(6, standardised=True)) < 0.6

    def test_fewer_draws_or_the_registered_triple_need_a_reason_at_the_entry_point(self) -> None:
        import gcpsig.network.phase5 as p5

        p5.require_null_draws(p5.NULL_DRAWS, context="x", exploratory_reason=None)
        for draws in (None, p5.NULL_DRAWS - 1):
            with pytest.raises(ProtocolViolationError):
                p5.require_null_draws(draws, context="x", exploratory_reason=None)
        with pytest.raises(TypeError):
            p5.require_null_draws(None, context="x", exploratory_reason="  ")
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ProtocolViolationError):
            run_phase5(events, baselines, B=10_000, null_draws=None)
        result = run_phase5(events, baselines, B=9, exploratory_reason=_SUB_FLOOR, null_draws=40)
        assert result.null_draws == 40

    def test_the_period_reading_reads_the_same_triple(self) -> None:
        import gcpsig.network.period as np5
        import gcpsig.network.phase5 as p5

        w = self._window(5, seed=3, start_s=60)
        np.testing.assert_array_equal(np5.tile_triple(w), p5.standardised_triple(w))
        with pytest.raises(ProtocolViolationError):
            np5.tile_triple(w, null_draws=None)
        np.testing.assert_array_equal(
            np5.tile_triple(w, null_draws=None, exploratory_reason="unit test"),
            p5.registered_triple(w),
        )


class TestTheShortfallFlagEventByEvent:
    """§6.7's flag read per event when the caller says which event each baseline was matched to
    (``baseline_events``): the oracle is the egg sets the windows are built with."""

    REASON = "unit test of the per-event shortfall flag"

    def _w(self, eggs: tuple[int, ...], seed: int) -> Window:
        trial_sums = BinomialNullGenerator().generate(120, len(eggs), seed=seed).astype(np.float32)
        return Window(
            t_start=_DT,
            duration_seconds=120,
            egg_ids=eggs,
            trial_sums=trial_sums,
            valid_mask=np.ones((120, len(eggs)), dtype=bool),
        )

    def _contrast(
        self, off: tuple[int, ...] | None = None
    ) -> tuple[list[Window], list[Window], list[int]]:
        """Two events of five and seven eggs, three exact-set baselines each; ``off`` replaces
        the first event's last baseline with one on those eggs."""
        sets = [(1, 2, 3, 4, 5), (1, 2, 3, 4, 5, 6, 7)]
        events = [self._w(s, seed=10 + i) for i, s in enumerate(sets)]
        baselines, owners = [], []
        for i, s in enumerate(sets):
            for j in range(3):
                baselines.append(self._w(s, seed=100 + 10 * i + j))
                owners.append(i)
        if off is not None:
            baselines[2] = self._w(off, seed=999)
        return events, baselines, owners

    def _run(self, events: list[Window], baselines: list[Window], **kw: object) -> Phase5Result:
        return run_phase5(
            events,
            baselines,
            B=50,
            seed=0,
            exploratory_reason=self.REASON,
            null_draws=None,
            **kw,  # type: ignore[arg-type]
        )

    def test_events_of_different_counts_with_their_own_sets_need_no_flag(self) -> None:
        events, baselines, owners = self._contrast()
        r = self._run(events, baselines, baseline_events=owners)
        assert r.baselines_off_event_set == 0 and r.active_set_shortfall is None
        assert r.active_egg_counts == (5, 7)
        with pytest.raises(ProtocolViolationError):
            self._run(events, baselines)  # read flat, two counts need the flag

    def test_a_baseline_off_its_events_set_needs_the_flag_and_is_counted(self) -> None:
        events, baselines, owners = self._contrast(off=(1, 2, 3, 4))
        with pytest.raises(ProtocolViolationError):
            self._run(events, baselines, baseline_events=owners)
        r = self._run(
            events, baselines, baseline_events=owners, active_set_shortfall_reason="fell back"
        )
        assert r.baselines_off_event_set == 1 and r.active_set_shortfall == "fell back"

    def test_the_set_is_read_not_only_the_count(self) -> None:
        """A baseline of the event's count on other eggs is off its set."""
        events, baselines, owners = self._contrast(off=(1, 2, 3, 4, 9))
        assert len(baselines[2].egg_ids) == len(events[0].egg_ids)
        with pytest.raises(ProtocolViolationError):
            self._run(events, baselines, baseline_events=owners)

    @pytest.mark.parametrize("bad", ["short", "out_of_range", "event_without_baseline"])
    def test_a_pairing_that_does_not_name_each_baselines_event_is_refused(self, bad: str) -> None:
        events, baselines, owners = self._contrast()
        pairing = {
            "short": owners[:-1],
            "out_of_range": [*owners[:-1], 2],
            "event_without_baseline": [0] * len(owners),
        }[bad]
        # The reason keeps the shortfall guard, a ValueError too, from answering for this one.
        with pytest.raises(ValueError) as refused:
            self._run(
                events, baselines, baseline_events=pairing, active_set_shortfall_reason="declared"
            )
        assert not isinstance(refused.value, ProtocolViolationError)


class TestTheNullTable:
    """A calibration's limit for every-second-valid windows: one table of draws per (count, T)."""

    REASON = "unit test of the null table"

    def _w(self, n: int = 6, seconds: int = 300, gap: int = 0, seed: int = 1) -> Window:
        trial_sums = BinomialNullGenerator().generate(seconds, n, seed=seed).astype(np.float32)
        valid = np.ones((seconds, n), dtype=bool)
        valid[:gap] = False
        trial_sums[~valid] = np.nan
        return Window(
            t_start=_DT + timedelta(seconds=seed),
            duration_seconds=seconds,
            egg_ids=tuple(range(1, n + 1)),
            trial_sums=trial_sums,
            valid_mask=valid,
        )

    def test_a_tables_moments_are_a_windows_own_nulls_within_their_draws_error(self) -> None:
        """Two independent estimates of the same null: the table's and a window's own draws."""
        import gcpsig.network.phase5 as p5

        table = p5.build_null_table([6], 300, draws=4_000, seed=11)
        own = p5.null_moments(
            np.ones((300, 6), dtype=bool), draws=4_000, seed=np.random.SeedSequence(99)
        )
        se = own[1] * np.sqrt(2.0 / 4_000)
        assert np.all(np.abs(table.moments[(6, 300)][0] - own[0]) < 5 * se)
        assert np.all(np.abs(table.moments[(6, 300)][1] / own[1] - 1.0) < 0.06)

    def test_with_a_table_no_window_draws_its_own_null(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import gcpsig.network.phase5 as p5

        table = p5.build_null_table([6], 300, draws=200, seed=12)

        def no_draws(*a: object, **kw: object) -> None:
            raise AssertionError("a window drew its own null")

        monkeypatch.setattr(p5, "null_moments", no_draws)
        w = self._w()
        m = table.moments[(6, 300)]
        np.testing.assert_array_equal(
            p5.standardised_triple(w, table=table), (p5.registered_triple(w) - m[0]) / m[1]
        )
        events = [self._w(seed=s) for s in range(4)]
        baselines = [self._w(seed=10 + s) for s in range(4)]
        r = run_phase5(
            events, baselines, B=50, seed=0, exploratory_reason=self.REASON, null_table=table
        )
        assert r.null_draws == 200

    def test_a_table_needs_a_reason_through_each_entry_point(self) -> None:
        import gcpsig.network.phase5 as p5
        from gcpsig.network.period import tile_triple

        table = p5.build_null_table([6], 300, draws=50, seed=13)
        events = [self._w(seed=s) for s in range(4)]
        baselines = [self._w(seed=10 + s) for s in range(4)]
        with pytest.raises(ProtocolViolationError):
            run_phase5(
                events,
                baselines,
                B=10_000,
                seed=0,
                null_table=table,
            )
        with pytest.raises(ProtocolViolationError):
            tile_triple(self._w(), null_table=table)
        m = table.moments[(6, 300)]
        w = self._w()
        np.testing.assert_array_equal(
            tile_triple(w, null_table=table, exploratory_reason=self.REASON),
            (p5.registered_triple(w) - m[0]) / m[1],
        )

    def test_a_window_with_an_invalid_second_or_another_key_is_refused(self) -> None:
        import gcpsig.network.phase5 as p5

        table = p5.build_null_table([6], 300, draws=50, seed=14)
        with pytest.raises(ValueError):
            table.lookup(self._w(gap=1))
        with pytest.raises(KeyError):
            table.lookup(self._w(n=7))
        with pytest.raises(KeyError):
            table.lookup(self._w(seconds=301))


def test_a_null_tables_fallback_reads_a_partial_windows_own_draws() -> None:
    """Outside the table a window reads production's own draws, the same stream and count."""
    import gcpsig.network.phase5 as p5

    table = p5.NullTable(
        draws=50,
        moments=p5.build_null_table([6], 300, draws=50, seed=15).moments,
        fallback_draws=80,
    )
    t = TestTheNullTable()
    for w in (t._w(gap=20), t._w(n=7)):
        np.testing.assert_array_equal(
            p5.standardised_triple(w, table=table), p5.standardised_triple(w, draws=80)
        )
    full = t._w()
    m = table.moments[(6, 300)]
    np.testing.assert_array_equal(
        p5.standardised_triple(full, table=table), (p5.registered_triple(full) - m[0]) / m[1]
    )


class TestTheJointInterval:
    """The joint headline's event bootstrap, which §7.1 reads at p ≥ 0.20."""

    REASON = "unit test of the joint interval"

    def _w(self, seed: int, rho: float = 0.0) -> Window:
        rng = np.random.default_rng(seed)
        common = rng.standard_normal((300, 1))
        z = np.sqrt(rho) * common + np.sqrt(1 - rho) * rng.standard_normal((300, 6))
        trial_sums = np.clip(np.round(100 + z * np.sqrt(50)), 0, 200).astype(np.float32)
        return Window(
            t_start=_DT + timedelta(seconds=seed),
            duration_seconds=300,
            egg_ids=tuple(range(1, 7)),
            trial_sums=trial_sums,
            valid_mask=np.ones((300, 6), dtype=bool),
        )

    def _run(self, rho: float, **kw: object) -> Phase5Result:
        events = [self._w(s, rho) for s in range(30)]
        baselines = [self._w(100 + s) for s in range(60)]
        return run_phase5(
            events,
            baselines,
            B=200,
            seed=0,
            exploratory_reason=self.REASON,
            null_draws=None,
            **kw,  # type: ignore[arg-type]
        )

    def test_it_is_the_rbf_event_bootstrap_on_the_tests_own_standardised_triples(self) -> None:
        import gcpsig.network.phase5 as p5
        from gcpsig.mmd.bootstrap import rbf_event_bootstrap_interval
        from gcpsig.mmd.kernels import median_heuristic_sigma

        r = self._run(0.0, bootstrap_resamples=300, bootstrap_seed=5)
        events = [self._w(s) for s in range(30)]
        baselines = [self._w(100 + s) for s in range(60)]
        ev = np.vstack([p5._summarise_window(w, None).primary_triple for w in events])
        bl = np.vstack([p5._summarise_window(w, None).primary_triple for w in baselines])
        ev_std, bl_std = p5._standardise_pooled(ev, bl)
        want = rbf_event_bootstrap_interval(
            ev_std, bl_std, sigma=median_heuristic_sigma(ev_std, bl_std), n_boot=300, seed=5
        )
        assert r.joint_interval == want

    def test_a_correlated_set_lies_above_zero_and_a_null_covers_it(self) -> None:
        strong = self._run(0.3, bootstrap_resamples=300, bootstrap_seed=6)
        null = self._run(0.0, bootstrap_resamples=300, bootstrap_seed=6)
        assert strong.joint_interval is not None and null.joint_interval is not None
        assert strong.joint_interval[0] is not None and strong.joint_interval[0] > 0.0
        assert null.joint_interval[0] is not None and null.joint_interval[0] <= 0.0

    def test_no_interval_unless_asked_and_none_without_its_seed(self) -> None:
        assert self._run(0.0).joint_interval is None
        with pytest.raises(ValueError):
            self._run(0.0, bootstrap_resamples=300)


class TestTheGramHoistMovesNoP:
    """Phase 5's nine tests on the gathered-Gram engine against the engine they ran on before,
    each statistic rebuilt on every draw (docs/optimization_ledger.md, row 23, ≤ULP): every
    test's p and B exactly, and its observed statistic and draws within 1e-12 of its draws'
    scale. Bit for bit on the i7-9750H's OpenBLAS kernels; on an AVX-512 kernel a Gram entry's
    last place can depend on where its rows sit in the product, and on Vanda's it moved the
    linear joint test's statistics by at most two last places at the production geometry, and no
    p (2026-12-04)."""

    @staticmethod
    def _old_engine(monkeypatch: pytest.MonkeyPatch) -> None:
        from gcpsig.mmd import linear_mmd_squared, permutation_test
        from gcpsig.network import phase5 as p5

        statistic = {
            p5._rbf_pooled_gram: p5._rbf_statistic,
            p5._linear_pooled_gram: linear_mmd_squared,
        }

        def old(X: Any, Y: Any, gram: Any, B: int, *, seed: int | None = None) -> Any:
            return permutation_test(X, Y, statistic[gram], B, seed=seed)

        monkeypatch.setattr(p5, "gram_permutation_test", old)

    @staticmethod
    def _fields(r: Any) -> list[Any]:
        tests = [
            *(
                t
                for s in (r.offdiagonal_mean, r.spectral_radius, r.participation_ratio)
                for t in (s.headline, s.robustness)
            ),
            r.joint_headline,
            r.joint_robustness,
            r.second_moment.result,
        ]
        return tests

    def test_every_test_is_as_before(self, monkeypatch: pytest.MonkeyPatch) -> None:
        events = _windows(BinomialNullGenerator(), 6, seed0=10, n_seconds=60)
        baselines = _windows(BinomialNullGenerator(), 30, seed0=100, n_seconds=60)
        new = run_phase5(events, baselines, B=99, seed=3, exploratory_reason=_SUB_FLOOR)
        self._old_engine(monkeypatch)
        old = run_phase5(events, baselines, B=99, seed=3, exploratory_reason=_SUB_FLOOR)
        pairs = list(zip(self._fields(new), self._fields(old), strict=True))
        assert len(pairs) == 9
        for a, b in pairs:
            assert (a.p_value, a.B) == (b.p_value, b.B)
            scale = 1e-12 * float(np.max(np.abs(b.permutation_distribution)))
            assert abs(a.observed - b.observed) <= scale
            np.testing.assert_allclose(
                a.permutation_distribution, b.permutation_distribution, rtol=0, atol=scale
            )

    def test_the_joint_headline_read_alone_is_run_phase5_s(self) -> None:
        from gcpsig.network.phase5 import phase5_joint_headline

        events = _windows(BinomialNullGenerator(), 6, seed0=20, n_seconds=60)
        baselines = _windows(BinomialNullGenerator(), 30, seed0=200, n_seconds=60)
        whole = run_phase5(events, baselines, B=99, seed=4, exploratory_reason=_SUB_FLOOR)
        alone = phase5_joint_headline(
            events, baselines, B=99, seed=4, exploratory_reason=_SUB_FLOOR
        )
        assert alone.observed == whole.joint_headline.observed
        assert np.array_equal(
            alone.permutation_distribution, whole.joint_headline.permutation_distribution
        )
        assert alone.p_value == whole.joint_headline.p_value

    def test_the_joint_headline_read_alone_passes_run_phase5_s_guards(self) -> None:
        from gcpsig.mmd import ProtocolViolationError
        from gcpsig.network.phase5 import phase5_joint_headline

        events = _windows(BinomialNullGenerator(), 6, seed0=20, n_seconds=60)
        baselines = _windows(BinomialNullGenerator(), 30, seed0=200, n_seconds=60)
        with pytest.raises(ProtocolViolationError):
            phase5_joint_headline(events, baselines, B=99, seed=4)
