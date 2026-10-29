"""Tests for the per-window §6.8(v) generator-(v) Outcome-8 control.

Validates, on the M_b Phase-5 primary (amendments 2026-06-24/25), the per-window
construction check: the detection pole (Phase 5 detects (v)), the invisibility pole (Test A
null on (v)), the measured discrimination structure (spectral identity (ii)≈(v)≫(iii);
off-diagonal sign +for(ii)/−for(v)), and the proxy routing (ii)→1, (iii)→6, (v)→8. Since the
2026-09-25 second amendment this is a check of how the generators build the aggregate, not
§6.8(v)(c)'s evidence for the {1, 6, 8} discrimination: that is the set-level control's
(``event_set_calibration``). This docstring presented it as that evidence (claims lens C8).
"""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np
import pytest

from gcpsig.controls.runners.power_sweep import (
    Outcome8ControlResult,
    _aggregate_variance_ratio,
    _route_outcome,
    _run_phase5_effects,
    run_outcome8_control,
)


@pytest.mark.slow
def test_outcome8_control_conjunction_and_discrimination() -> None:
    r = run_outcome8_control(
        rho_grid=(0.05, 0.1, 0.2),
        discrimination_rho=0.1,
        variance_scale=2.0,
        n_simulations_per_cell=16,
        B=150,
        n_event_paths=16,
        n_baseline_paths=16,
        n_eggs_per_window=12,
        seed=99,
    )
    assert isinstance(r, Outcome8ControlResult)
    # Overall conjunction + discrimination pass on the M_b primary.
    assert r.passed
    assert r.conjunction_passed
    assert r.discrimination_passed
    assert r.failure_reason is None

    # Detection pole: Phase 5 detects (v) (joint power high across the grid).
    assert all(p >= 0.8 for p in r.phase5_power_grid.values())
    # Invisibility pole + a clean detection window.
    assert r.window_nonempty
    assert r.detection_window[0] is not None
    assert r.aggregate_invisible_passed

    # The measured discrimination structure (amendment 2026-06-25): all three
    # M_b summaries detect (v), but the spectral effect is identical for (ii)/(v)
    # and absent for (iii), while the off-diagonal effect is oppositely signed.
    assert r.spectral_identity_passed
    assert r.offdiag_sign_passed
    eff = r.per_summary_effects
    assert eff["sign_balanced"]["spectral_radius"] > 0.3
    assert eff["inter_egg_correlation"]["spectral_radius"] > 0.3
    assert abs(eff["variance_inflation"]["spectral_radius"]) < 0.3
    assert eff["inter_egg_correlation"]["offdiagonal_mean"] > 0.0
    assert eff["sign_balanced"]["offdiagonal_mean"] < 0.0

    # The {1, 6, 8} routing, and the (visibility, structure) signature behind it.
    assert r.discrimination_routes == {
        "inter_egg_correlation": 1,
        "variance_inflation": 6,
        "sign_balanced": 8,
    }
    assert r.discrimination["sign_balanced"]["aggregate_variance_ratio"] < 1.05
    assert r.discrimination["inter_egg_correlation"]["aggregate_variance_ratio"] > 1.5
    assert r.discrimination["variance_inflation"]["aggregate_variance_ratio"] > 1.5


@pytest.mark.slow
def test_outcome8_control_deterministic() -> None:
    a = run_outcome8_control(
        rho_grid=(0.1, 0.2),
        discrimination_rho=0.1,
        n_simulations_per_cell=4,
        B=80,
        n_event_paths=12,
        n_baseline_paths=12,
        n_eggs_per_window=10,
        seed=7,
    )
    b = run_outcome8_control(
        rho_grid=(0.1, 0.2),
        discrimination_rho=0.1,
        n_simulations_per_cell=4,
        B=80,
        n_event_paths=12,
        n_baseline_paths=12,
        n_eggs_per_window=10,
        seed=7,
    )
    assert a.per_summary_effects == b.per_summary_effects
    assert a.discrimination == b.discrimination
    assert a.phase5_power_grid == b.phase5_power_grid
    assert a.aggregate_typeI_grid == b.aggregate_typeI_grid


def test_outcome8_control_rejects_discrimination_rho_outside_grid() -> None:
    with pytest.raises(ValueError, match="discrimination_rho"):
        run_outcome8_control(rho_grid=(0.1, 0.2), discrimination_rho=0.3, B=100)


class TestOutcome8ControlGuardBoundaries:
    """The geometry guards, from the side that locates them.

    Only ``discrimination_rho`` had a rejection test, and the two runs that exercise
    the rest are ``@pytest.mark.slow`` and pass comfortably legal geometries — so the
    sample-size floors and the ``alpha``/``target_power`` ranges could each move by one
    and nothing would notice. The guards run in declaration order, so a value that is
    legal for the guard under test is shown legal by the call reaching the *next* guard
    and failing there: that separates "this guard accepted it" from "the whole call
    happened to succeed", without paying for a run.
    """

    @staticmethod
    def _run(**over: Any) -> Outcome8ControlResult:
        """A one-rho, one-simulation call with only the guard's operand varied."""
        kwargs: dict[str, Any] = {
            "rho_grid": (0.1,),
            "discrimination_rho": 0.1,
            "depth": 4,
            "T_seconds": 30,
            "B": 10,
            "n_simulations_per_cell": 1,
        }
        kwargs.update(over)
        return run_outcome8_control(**kwargs)

    def test_each_path_count_is_checked_independently(self) -> None:
        """Under ``and`` a singleton sample passes whenever the other side is fine."""
        for ev, bl in ((1, 8), (8, 1)):
            with pytest.raises(ValueError, match="n_event_paths and n_baseline_paths"):
                self._run(n_event_paths=ev, n_baseline_paths=bl, n_eggs_per_window=1)

    def test_two_paths_a_side_is_the_smallest_legal_sample(self) -> None:
        """``>= 2`` tightened to ``> 2`` refuses the minimum the unbiased MMD² needs."""
        with pytest.raises(ValueError, match="n_eggs_per_window"):
            self._run(n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=1)

    def test_one_egg_cannot_carry_inter_egg_structure(self) -> None:
        """A network of one egg, for which every inter-egg summary this control measures is
        undefined, is refused.

        Since the odd-N guard joined this one (conformance F2), one egg is refused by both
        clauses, so ``>= 2`` loosened to ``>= 1`` is an equivalent mutant: the ``< 2`` clause binds
        only at n ≤ 0, and the parity clause is pinned by the odd-count test (linear lens,
        2026-09-26). It said the loosening admitted one egg."""
        with pytest.raises(ValueError, match="n_eggs_per_window"):
            self._run(n_event_paths=4, n_baseline_paths=4, n_eggs_per_window=1, alpha_rejection=1.5)

    @pytest.mark.parametrize("odd", [3, 5])
    def test_an_odd_egg_count_is_refused_at_entry(
        self, odd: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """F2 (conformance lens, 2026-09-25): §6.8(v) loads half the eggs +√ρ and half −√ρ.

        At odd N the generator leaves one egg unloaded, so (v)'s spectral radius is 1 + (N−2)ρ, not
        (ii)'s 1 + (N−1)ρ: at N = 3 the spectral-identity check failed by construction and the
        control reported an Outcome-8 finding. Two eggs, the smallest even count, stays legal.
        """
        import gcpsig.controls.runners.power_sweep as ps

        ran: list[int] = []
        real = ps._run_phase5_cell

        def cell(*args: Any, **kwargs: Any) -> Any:
            ran.append(1)
            return real(*args, **kwargs)

        monkeypatch.setattr(ps, "_run_phase5_cell", cell)
        with pytest.raises(ValueError):
            self._run(n_event_paths=4, n_baseline_paths=4, n_eggs_per_window=odd)
        # "At entry": the first cell the control runs is a Phase-5 cell, so a guard moved after
        # the cells passed the raise alone (vacuity lens F7, 2026-09-26).
        assert ran == []

    def test_alpha_just_above_one_is_rejected(self) -> None:
        """``alpha_rejection < 1.0``: an out-of-range 1.5 does not locate the bound.

        A ceiling that had loosened to 1.1 still refuses 1.5, so the tightest value on
        the wrong side is the one that has to be tried. ``target_power`` is inclusive at
        1.0 by contrast — "every replicate rejects" is a legal, if strict, target — and
        the two bounds are checked in the same expression, so both are pinned here.
        """
        for out_of_range in ({"alpha_rejection": 1.05}, {"target_power": 1.05}):
            with pytest.raises(ValueError, match="alpha_rejection"):
                self._run(n_event_paths=4, n_baseline_paths=4, n_eggs_per_window=4, **out_of_range)

    def test_the_correlation_ceiling_is_located_just_above_one(self) -> None:
        """ρ ∈ [0, 1) with 1.05 — 1.5 does not distinguish a ceiling that crept to 1.1.

        ``variance_scale`` is set to an illegal 0.0 so a loosened ceiling falls through
        to the *next* guard and is named by its message instead of this one.
        """
        with pytest.raises(ValueError, match=r"rho_grid values must lie"):
            self._run(rho_grid=(0.1, 1.05), variance_scale=0.0)

    def test_a_zero_variance_scale_is_refused(self) -> None:
        """``variance_scale > 0`` at its boundary: 0.0 is not a variance scale.

        Only negative values would be caught by a ``< 0`` guard, and no test passes one.
        Zero would hand generator (iii) a degenerate all-constant window, whose
        correlation matrix — and therefore the whole Outcome-6 arm of the discrimination
        — is undefined. ``discrimination_rho`` is put off the grid so the loosened guard
        is named by the following one.
        """
        with pytest.raises(ValueError, match="variance_scale must be positive"):
            self._run(discrimination_rho=0.2, variance_scale=0.0)

    def test_zero_simulations_per_cell_is_refused_by_name(self) -> None:
        """``n_simulations_per_cell >= 1``: an empty cell divides by zero downstream.

        Loosened to ``>= 0`` the guard stops naming the problem and the run reaches
        ``_run_phase5_cell``, where every rate is ``counts[key] / 0``. The paired
        ``n_event_paths=1`` shows the *next* guard is where a legal 0 would land.
        """
        with pytest.raises(ValueError, match="n_simulations_per_cell must be"):
            self._run(n_simulations_per_cell=0, n_event_paths=1)

    def test_two_eggs_is_the_smallest_legal_window(self) -> None:
        """``n_eggs_per_window >= 2`` — the *accepted* side, which nothing had exercised.

        The rejection at one egg is covered above; tightened to ``>= 3`` the minimum
        inter-egg network is refused instead, and the existing tests all pass 8 or more.
        """
        with pytest.raises(ValueError, match="alpha_rejection"):
            self._run(n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=2, alpha_rejection=1.5)

    def test_a_curve_reaching_the_target_exactly_confirms(self) -> None:
        """``phase5_power[r] >= target_power`` — the confirming rho at equality.

        Power lives on the ``k / n_simulations`` lattice, so equality with the target is
        not a contrived input: at ``target_power = 1.0`` — the strictest legal target,
        "every replicate rejects" — a curve that reaches full power sits exactly on it.
        Under ``>`` no rho could ever confirm at that target, and the invisibility pole,
        the per-summary breakdown and the conjunction verdict are all read *at* the
        confirming rho, so the control would silently stop having one.
        """
        r = run_outcome8_control(
            rho_grid=(0.5,),
            discrimination_rho=0.5,
            n_simulations_per_cell=1,
            B=60,
            n_event_paths=8,
            n_baseline_paths=8,
            n_eggs_per_window=10,
            depth=4,
            T_seconds=60,
            target_power=1.0,
            seed=3,
        )
        assert r.phase5_power_grid[0.5] == 1.0, "fixture must sit exactly on the target"
        assert r.confirming_rho == 0.5
        assert r.per_summary_at_confirming, "the per-summary breakdown is read at that rho"


class TestRouteOutcome:
    """The {1, 6, 8} routing table, as a table.

    ``_route_outcome`` is the rule the whole discrimination reduces to, and it was
    reachable only through a full control run that always produces the three *expected*
    signatures — so the three ``and``s were free, and so was every cell of the table
    they do not visit. Under ``or`` in either of the last two branches the function
    stops returning ``None``: an invisible generator with no structure routes to 6 or 8
    rather than to "unclassified", and ``discrimination_routes`` would report a named
    outcome for a signature the amendment does not name.

    The expected column is the docstring's table, written out rather than run.
    """

    @pytest.mark.parametrize(
        ("visible", "invisible", "structure", "expected"),
        [
            (True, False, True, 1),  # aggregate-visible inter-egg correlation
            (True, False, False, 6),  # aggregate deviation without coordination
            (False, True, True, 8),  # structured correlation, aggregate-invisible
            (False, True, False, None),  # invisible and unstructured: unclassified
            (False, False, True, None),  # dead band between the two ratio thresholds
            (False, False, False, None),  # dead band, no structure
            # Both thresholds satisfied at once (visible_ratio <= invisible_ratio):
            # visibility wins, because it is tested first.
            (True, True, True, 1),
            (True, True, False, 6),
        ],
    )
    def test_the_table_matches_the_documented_routing(
        self, visible: bool, invisible: bool, structure: bool, expected: int | None
    ) -> None:
        assert (
            _route_outcome(
                aggregate_visible=visible,
                aggregate_invisible=invisible,
                has_structure=structure,
            )
            == expected
        )


class TestOutcome8WindowAndVerdict:
    """The window bound and the overall verdict, on a run where they are *not* satisfied.

    The two runs at the top of this file are the control passing: every conjunct true,
    every route as expected. That leaves the conjunctions themselves unconstrained —
    ``a and b`` and ``a or b`` agree whenever both sides hold — and it leaves two rules
    with only one of their branches ever taken:

    * ``confirming_rho`` is the *first* ρ whose Phase-5 power reaches the target. With a
      single-ρ grid, or a grid where only one rung confirms, first and last coincide.
    * ``window_nonempty`` requires the detection pole to sit *strictly below* the
      invisibility pole. Under ``or`` it is true whenever a detection pole exists at all.

    This fixture has two confirming rungs and puts the poles on top of each other: at seed 3,
    ρ = 0.4 generator (v) is already visible to Test A (1 of 1 replicate rejects, above the 0.10
    visibility level), so the aggregate is *not* invisible where Phase 5 first detects — which is
    the shape of the 2026-07-18 production finding, an absent window, reported rather than gated.
    That is one draw, chosen because it puts the poles together, not a property of (v): the same
    Test A rejects 0 of 1 at ρ = 0.5 on this seed, and at seeds 4, 5 and 7 the rates at 0.4 and 0.5
    swap (linear lens, 2026-09-26). The test is deterministic at seed 3. The discrimination still
    passes, so the overall verdict is the one place ``and`` and ``or`` disagree.
    """

    @staticmethod
    def _run() -> Outcome8ControlResult:
        return run_outcome8_control(
            rho_grid=(0.4, 0.5),
            discrimination_rho=0.4,
            depth=4,
            T_seconds=60,
            B=60,
            n_simulations_per_cell=1,
            n_event_paths=8,
            n_baseline_paths=8,
            n_eggs_per_window=10,
            target_power=1.0,
            seed=3,
        )

    def test_the_confirming_rho_is_the_lowest_one_that_detects(self) -> None:
        r = self._run()
        assert r.phase5_power_grid == {0.4: 1.0, 0.5: 1.0}, "both rungs must confirm"
        assert r.confirming_rho == 0.4

    def test_an_already_visible_aggregate_leaves_no_window_and_fails_the_verdict(self) -> None:
        r = self._run()
        assert r.detection_threshold_rho == 0.4
        assert r.deflation_upper_rho == 0.4, "Test A is already visible at the detection pole"
        assert r.window_nonempty is False
        assert r.aggregate_invisible_passed is False
        assert r.conjunction_passed is False
        # The other half of the verdict holds, so `and` vs `or` is decided here.
        assert r.discrimination_passed is True
        assert r.passed is False


class TestOffDiagonalSignDiscrimination:
    """The signed half of the discrimination, on a pair that cannot be oppositely signed.

    ``offdiag_sign_passed`` asks for ``+`` from (ii) *and* ``−`` from (v). Under ``or``
    either one alone suffices — and since (ii)'s off-diagonal effect is ``+ρ`` and (v)'s
    is ``−ρ/(N−1)`` by construction, at every ρ > 0 both hold and the two spellings
    agree on every fixture the file had.

    At ρ = 0 the two generators *are* the same binomial null, drawn from the same seed
    slot, so their measured effects are identical — whatever the noise. A pair of equal
    numbers cannot be one-positive-and-one-negative, so the honest verdict on a null is
    False; under ``or`` whichever sign the shared noise happens to take satisfies one
    conjunct and the null passes a sign discrimination.
    """

    def test_a_null_injection_cannot_pass_the_sign_test(self) -> None:
        r = run_outcome8_control(
            rho_grid=(0.0, 0.5),
            discrimination_rho=0.0,
            depth=4,
            T_seconds=60,
            B=20,
            n_simulations_per_cell=1,
            n_event_paths=6,
            n_baseline_paths=6,
            n_eggs_per_window=8,
            seed=3,
        )
        ii = r.per_summary_effects["inter_egg_correlation"]["offdiagonal_mean"]
        v = r.per_summary_effects["sign_balanced"]["offdiagonal_mean"]
        assert ii == v, "at rho=0 both generators are the same null draw"
        assert ii != 0.0, "one of the two halves must hold, or `or` is not exercised"
        assert r.offdiag_sign_passed is False


class TestPhase5EffectsAreMeans:
    """``_run_phase5_effects`` returns a mean per summary, not a sum.

    Every call in the non-slow tests uses ``n_simulations_per_cell=1``, where dividing by
    the count and multiplying by it are the same thing; the one call that does not is
    behind ``@pytest.mark.slow`` and only asserts inequalities that survive a uniform
    rescaling (the spectral-identity check compares the two effects to a *relative*
    tolerance, so scaling both by n² leaves it satisfied).

    A mean does not grow with the sample it averages. Three simulations of a strong,
    well-determined effect must land within a few percent of one; the summed spelling
    lands a factor of nine away.
    """

    KW: ClassVar[dict[str, Any]] = {
        "injection": "inter_egg_correlation",
        "magnitude": 0.6,
        "T_seconds": 40,
        "B": 10,
        "n_event_paths": 4,
        "n_baseline_paths": 4,
        "n_eggs_per_window": 8,
        "master_seed": 5,
    }

    def test_more_simulations_do_not_scale_the_effect(self) -> None:
        one = _run_phase5_effects(n_simulations=1, **self.KW)
        three = _run_phase5_effects(n_simulations=3, **self.KW)
        assert set(one) == {"offdiagonal_mean", "spectral_radius", "participation_ratio"}
        for key in one:
            assert three[key] == pytest.approx(one[key], rel=0.2), (
                f"{key}: averaging three simulations must not rescale the effect"
            )


class TestAggregateVarianceRatio:
    """The Monte Carlo proxy behind the visibility axis, against its closed-form model.

    ``_aggregate_variance_ratio`` is what decides ``aggregate_visible`` / ``aggregate_
    invisible``, and therefore the per-window {1, 6, 8} proxy routing (the comment above the
    routing call once called it "validated on the *ground-truth* visibility"; F1 replaced that
    at ``a7076a3`` with the construction-check reading, claims lens C8). Nothing
    tested it directly; the only assertions are inequalities inside the slow control
    run, at thresholds of 1.05 and 1.5.

    The model is closed form. ``network_average`` is ``(1/√N) Σᵢ zᵢ``, so under the null
    the aggregate has unit variance, under equicorrelation ρ it has ``1 + (N−1)ρ``, and
    under the sign-balanced generator the coupling cancels in the sum and leaves
    ``1 − ρ``. Those two expressions are the reason (ii) routes to Outcome 1 and (v) to
    Outcome 8, and they are quoted throughout the module's own docstrings.
    """

    @pytest.mark.parametrize(
        ("injection", "rho", "expected"),
        [
            ("inter_egg_correlation", 0.5, 1.0 + 9 * 0.5),  # 1 + (N-1)ρ
            ("sign_balanced", 0.5, 1.0 - 0.5),  # 1 - ρ
        ],
    )
    def test_matches_the_closed_form_for_the_two_relational_generators(
        self, injection: str, rho: float, expected: float
    ) -> None:
        ratio = _aggregate_variance_ratio(
            injection=injection,  # type: ignore[arg-type]
            magnitude=rho,
            T_seconds=200,
            n_eggs_per_window=10,
            master_seed=5,
        )
        assert ratio == pytest.approx(expected, rel=0.05)

    def test_the_magnitude_is_part_of_the_seed_entropy(self) -> None:
        """``round(magnitude * 1e6)`` — the entropy key that separates the arms.

        Under a division every magnitude rounds to the same key 0, so every call in the
        discrimination — (ii) at ρ, (iii) at its variance scale, (v) at ρ — draws the
        *same* injected and null samples, and the three ratios that are meant to be
        independent measurements share a denominator. That matters more here than a
        shared draw usually would: each ratio is read on its own against the fixed
        threshold 1, so correlating the arms does not cancel out the way it does in a
        paired comparison — one unlucky null realisation would tilt every verdict in
        the same direction at once, turning an independent per-arm risk into a
        common-mode one across the whole {1, 6, 8} routing.

        The ``1e6`` factor is not a local choice: it is the module's float-to-entropy
        resolution, documented in the module docstring's "Seeding scheme" section
        (``c_int = round(c * 1e6)``) and used again for the sweep's own cell keys
        (``_seed_for_cell_sim``; a line number cited here had drifted into a docstring, claims
        lens C8). A millionth of separation is therefore exactly
        the right probe — it is the finest difference the stated scheme promises to
        resolve, and it makes the generators differ by only 5×10⁻⁷ so that the seed,
        not the injection, is what the assertion sees.
        """
        kw: dict[str, Any] = {
            "injection": "variance_inflation",
            "T_seconds": 30,
            "n_eggs_per_window": 6,
            "master_seed": 5,
        }
        a = _aggregate_variance_ratio(magnitude=2.0, **kw)
        b = _aggregate_variance_ratio(magnitude=2.000001, **kw)
        assert abs(a - b) / a > 1e-3, "neighbouring magnitudes must be independent draws"

    def test_magnitudes_that_share_a_discrimination_run_draw_independently(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The property the entropy key exists for, at the separations actually used.

        The test above probes the scheme at its stated resolution; this one probes it
        where it is consumed. The discrimination routes three injections at three
        magnitudes in a single run, and a key that collapsed only at *coarse*
        separations — while still resolving a millionth — would pass above and still
        share draws in production. Same injection, two well-separated magnitudes, and
        the null halves must not coincide.
        """
        kw: dict[str, Any] = {
            "injection": "variance_inflation",
            "T_seconds": 30,
            "n_eggs_per_window": 6,
            "master_seed": 5,
        }
        import gcpsig.controls.runners.power_sweep as ps
        from gcpsig.controls.synthetic import BinomialNullGenerator

        # The ratios differ whenever the magnitudes do, shared draws or not, and the key set was
        # computed here from local constants: neither read a draw, and a key collapsing the four
        # magnitudes passed (vacuity lens F8, 2026-09-26). The null half is the draw the arms
        # would share; read the seed each magnitude draws it with.
        seeds: list[Any] = []

        class Spy(BinomialNullGenerator):
            def generate(self, *args: Any, **kwargs: Any) -> Any:
                seeds.append(kwargs.get("seed"))
                return super().generate(*args, **kwargs)

        monkeypatch.setattr(ps, "BinomialNullGenerator", Spy)
        for m in (0.5, 1.5, 2.0, 3.0):
            _aggregate_variance_ratio(magnitude=m, **kw)
        assert len(seeds) == 4 and len(set(seeds)) == 4, seeds


# ---------------------------------------------------------------------------
# Round-3 invariants (2026-09-24): the defaults, the bar, and the grid floor
# ---------------------------------------------------------------------------


def test_the_control_routes_the_triad_at_its_own_defaults() -> None:
    """I1: at the inherited N = 5, (ii)'s model ratio 1 + 4 × 0.1 = 1.40 sat under the 1.5 cut.

    The control then failed at its own defaults, and the aggregator reported the geometry as an
    Outcome-8 finding. Its default is now the recorded pass's N = 16.
    """
    import gcpsig.controls.runners.power_sweep as ps

    result = ps.run_outcome8_control(n_simulations_per_cell=2, B=50, seed=1)
    assert result.config_echo["n_eggs_per_window"] == 16
    assert dict(result.discrimination_routes) == {
        "inter_egg_correlation": 1,
        "variance_inflation": 6,
        "sign_balanced": 8,
    }


def _stub_cells(
    monkeypatch: pytest.MonkeyPatch, test_a: dict[float, float], phase5: dict[float, float]
) -> None:
    """Replace the four simulation cells with fixed rates, so the window is exact arithmetic.

    The discrimination arms get effects and ratios that route cleanly to (1, 6, 8), so only the
    window logic under test can fail the control.
    """
    import gcpsig.controls.runners.power_sweep as ps

    effects = {
        "inter_egg_correlation": {"spectral_radius": 1.0, "offdiagonal_mean": 0.1},
        "sign_balanced": {"spectral_radius": 1.0, "offdiagonal_mean": -0.01},
        "variance_inflation": {"spectral_radius": 0.0, "offdiagonal_mean": 0.0},
    }
    ratios = {"inter_egg_correlation": 2.0, "variance_inflation": 2.0, "sign_balanced": 1.0}

    def cell(*, magnitude_event: float, **_: Any) -> Any:
        return ps._CellOutcome(
            rejection_rate=test_a[magnitude_event], mean_mmd_squared=0.0, n_simulations=200
        )

    def p5(*, magnitude: float, **_: Any) -> dict[str, float]:
        j = phase5[magnitude]
        return {"joint": j, "offdiagonal_mean": j, "spectral_radius": j, "participation_ratio": j}

    def eff(*, injection: str, **_: Any) -> dict[str, float]:
        return {**effects[injection], "participation_ratio": 0.0}

    def ratio(*, injection: str, **_: Any) -> float:
        return ratios[injection]

    monkeypatch.setattr(ps, "_run_cell", cell)
    monkeypatch.setattr(ps, "_run_phase5_cell", p5)
    monkeypatch.setattr(ps, "_run_phase5_effects", eff)
    monkeypatch.setattr(ps, "_aggregate_variance_ratio", ratio)


def test_a_test_a_rate_exactly_at_the_bar_is_null(monkeypatch: pytest.MonkeyPatch) -> None:
    """I6: §6.8(v)(b) calls a rate *at* the 0.10 bar null; the deflation bound called it visible.

    Test A 10, 20, 20, 60 of 200 and Phase 5 80, 140, 180, 200 of 200 at ρ = 0.05, 0.1, 0.2,
    0.35. Detection crosses 0.8 at ρ = 0.15. Test A first *exceeds* 0.10 between 0.2 and 0.35, so
    the window is (0.15, 0.2). Under `>=` the bound fell at 0.1 and closed it.
    """
    import gcpsig.controls.runners.power_sweep as ps

    rhos = (0.05, 0.1, 0.2, 0.35)
    _stub_cells(
        monkeypatch,
        dict(zip(rhos, (10 / 200, 20 / 200, 20 / 200, 60 / 200), strict=True)),
        dict(zip(rhos, (80 / 200, 140 / 200, 180 / 200, 200 / 200), strict=True)),
    )
    result = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    assert result.aggregate_invisible_passed
    assert result.detection_window == pytest.approx((0.15, 0.2))
    assert result.window_nonempty and result.passed


def test_a_window_below_the_grid_is_unresolved_not_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """I8: both curves already past their targets at ρ_grid[0] were reported as an absent window."""
    import gcpsig.controls.runners.power_sweep as ps

    rhos = (0.05, 0.1, 0.2)
    _stub_cells(
        monkeypatch,
        dict(zip(rhos, (30 / 200, 120 / 200, 180 / 200), strict=True)),
        dict(zip(rhos, (180 / 200, 1.0, 1.0), strict=True)),
    )
    result = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    assert not result.window_nonempty
    assert result.detection_at_grid_floor and result.deflation_at_grid_floor


def test_a_harness_that_never_rejects_is_not_the_reported_finding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """S2: at B = 19 every rate was 0.0, and the failure read as the reported Outcome-8 finding."""
    import gcpsig.controls.runners.power_sweep as ps

    rhos = (0.05, 0.1, 0.2)
    _stub_cells(monkeypatch, dict.fromkeys(rhos, 0.0), dict.fromkeys(rhos, 0.0))
    dead = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    assert not dead.harness_informative and not dead.passed
    _stub_cells(monkeypatch, dict.fromkeys(rhos, 0.0), dict.fromkeys(rhos, 18 / 200))
    live = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    # 18 of 200 is the first count significant against Binomial(200, 0.05) at 0.05 / 3 (K3).
    assert live.harness_informative
    _stub_cells(monkeypatch, dict.fromkeys(rhos, 0.0), dict.fromkeys(rhos, 17 / 200))
    barely = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    assert not barely.harness_informative


def test_phase5_monotonicity_is_decided_on_the_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    """R1 (reuse lens, 2026-09-25): §6.8(v)(a)'s monotone check is the registered §6.8.3 rule.

    At n = 200, Phase-5 power 0.14 → 0.09 is 28 → 18 rejections, a step of 10 = 0.05 × 200: monotone
    at the registered tolerance. The floating-point form this replaced judged the same step not
    monotone, because ``0.14 − 0.05`` is 0.09000000000000001.
    """
    import gcpsig.controls.runners.power_sweep as ps

    rhos = (0.05, 0.1, 0.2)
    _stub_cells(monkeypatch, dict.fromkeys(rhos, 0.0), {0.05: 0.14, 0.1: 0.09, 0.2: 0.9})
    on_the_line = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    assert on_the_line.phase5_monotonic
    _stub_cells(monkeypatch, dict.fromkeys(rhos, 0.0), {0.05: 0.14, 0.1: 0.085, 0.2: 0.9})
    past_it = ps.run_outcome8_control(rho_grid=rhos, n_simulations_per_cell=200, B=10)
    assert not past_it.phase5_monotonic  # 28 → 17, a step of 11


def test_the_v_cells_share_the_ii_streams_as_disclosed(monkeypatch: pytest.MonkeyPatch) -> None:
    """R5 (reuse lens, 2026-09-25): cell seeds omit the injection, and ``_OUTCOME8_C`` says so.

    (ii) and (v) at the same (c, ρ) hand ``_generate_paths`` the same streams, so this control's
    (v) cells share draws with the legacy sweep's (ii) cells. The disclosure at ``_OUTCOME8_C`` is
    true only while this holds; a change to the seeding fails here and has to update it, and
    re-seeds the per-window record (``phase5_diagnostics.md`` 2026-06-25), a measurement cascade.
    """
    import gcpsig.controls.runners.power_sweep as ps

    real = ps._generate_paths
    seen: list[tuple[str, tuple[int, ...], tuple[int, ...]]] = []

    def spy(*, injection: str, seed_seq: np.random.SeedSequence, **kw: Any) -> Any:
        entropy = seed_seq.entropy
        assert isinstance(entropy, list)
        seen.append((injection, tuple(entropy), tuple(seed_seq.spawn_key)))
        return real(injection=injection, seed_seq=seed_seq, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(ps, "_generate_paths", spy)
    for injection in ("inter_egg_correlation", "sign_balanced"):
        ps._run_cell(
            injection=injection,
            c=ps._OUTCOME8_C,
            magnitude_event=0.1,
            magnitude_baseline=0.0,
            depth=4,
            T_seconds=20,
            B=9,
            n_event_paths=2,
            n_baseline_paths=2,
            n_eggs_per_window=4,
            n_simulations=1,
            alpha_rejection=0.5,
            master_seed=5,
        )
    ii = [(e, k) for inj, e, k in seen if inj == "inter_egg_correlation"]
    v = [(e, k) for inj, e, k in seen if inj == "sign_balanced"]
    assert ii and ii == v


def test_a_harness_is_informative_only_significantly_above_alpha() -> None:
    """The one predicate the §6.8(v) and (iv) controls read (R2), as decided on K3 (2026-09-28).

    A point is live when its count is significant against Binomial(n, alpha), one-sided exact, at
    0.05 over the number of points. Oracle: scipy's exact binomial, at the counts' edges. "Exceeds
    alpha" read a harness at its exact null rate live with probability 0.9989 at 900 × 11.
    """
    from scipy import stats

    from gcpsig.controls.runners.power_sweep import _harness_informative

    level = 0.05 / 7
    assert stats.binomtest(63, 900, 0.05, alternative="greater").pvalue < level
    assert stats.binomtest(62, 900, 0.05, alternative="greater").pvalue >= level
    assert _harness_informative([0.0] * 6 + [63 / 900], 0.05, 900)
    assert not _harness_informative([0.0] * 6 + [62 / 900], 0.05, 900)
    # The Bonferroni divisor is the number of points: on 2 points, 59 of 900 is live, 58 is not.
    assert _harness_informative([0.0, 59 / 900], 0.05, 900)
    assert not _harness_informative([0.0, 58 / 900], 0.05, 900)
    assert not _harness_informative([], 0.05, 900)
    assert not _harness_informative([1.0], 0.05, None), "no count, no test"
    with pytest.raises(ValueError):
        _harness_informative([0.123456], 0.05, 900)


@pytest.mark.parametrize(
    ("powers", "n"),
    [([0.45 - 1e-9], 400), ([(63 - 5e-7) / 900], 900), ([0.5, 0.45 - 1e-9], 400), ([0.45], 400)],
)
def test_the_harness_rule_reads_counts_as_the_monotone_rule_does(
    powers: list[float], n: int
) -> None:
    """One curve's powers are counts to both rules or to neither (the ``controls/`` round, lens 5, R3).

    The harness rule read counts at 1e-6, the tolerance ``lattice_counts`` replaced on 2026-09-25,
    so ``0.45 − 1e-9`` at n = 400 was the count 180 here and off-lattice to ``monotone_within``.
    Oracle: ``lattice_counts``, the shared reader.
    """
    from gcpsig.controls.calibration_utils import lattice_counts
    from gcpsig.controls.runners.power_sweep import _harness_informative

    if lattice_counts(powers, n) is None:
        with pytest.raises(ValueError):
            _harness_informative(powers, 0.05, n)
    else:
        assert _harness_informative(powers, 0.05, n)


_O8_RHOS = (0.05, 0.1, 0.2)
_O8_EFFECTS: dict[str, dict[str, float]] = {
    "inter_egg_correlation": {"spectral_radius": 1.0, "offdiagonal_mean": 0.1},
    "sign_balanced": {"spectral_radius": 1.0, "offdiagonal_mean": -0.01},
    "variance_inflation": {"spectral_radius": 0.0, "offdiagonal_mean": 0.0},
}
_O8_RATIOS = {"inter_egg_correlation": 2.0, "variance_inflation": 2.0, "sign_balanced": 1.0}
_O8_FLAGS = (
    "phase5_monotonic",
    "window_nonempty",
    "spectral_identity_passed",
    "offdiag_sign_passed",
    "aggregate_invisible_passed",
    "discrimination_passed",
)


def _with(d: dict[str, dict[str, float]], key: str, **over: float) -> dict[str, dict[str, float]]:
    return {**d, key: {**d[key], **over}}


#: (Test-A rates, Phase-5 rates, effects, variance ratios, the one flag that is False).
_O8_CASES: dict[str, tuple[Any, ...]] = {
    "all_true": ((0.05, 0.05, 0.05), (0.4, 0.7, 0.9), _O8_EFFECTS, _O8_RATIOS, None),
    "phase5_monotonic": (
        (0.05, 0.05, 0.05), (0.4, 0.9, 0.8), _O8_EFFECTS, _O8_RATIOS, "phase5_monotonic",
    ),
    "window_nonempty": ((0.0, 0.2, 0.05), (0.0, 0.5, 0.9), _O8_EFFECTS, _O8_RATIOS, "window_nonempty"),
    "spectral_identity": (
        (0.05, 0.05, 0.05), (0.4, 0.7, 0.9), _with(_O8_EFFECTS, "sign_balanced", spectral_radius=0.6),
        _O8_RATIOS, "spectral_identity_passed",
    ),
    "offdiag_sign": (
        (0.05, 0.05, 0.05), (0.4, 0.7, 0.9), _with(_O8_EFFECTS, "sign_balanced", offdiagonal_mean=0.01),
        _O8_RATIOS, "offdiag_sign_passed",
    ),
    "aggregate_invisible": (
        (0.0, 0.15, 0.15), (0.7, 0.9, 0.95), _O8_EFFECTS, _O8_RATIOS, "aggregate_invisible_passed",
    ),
    "discrimination": (
        (0.05, 0.05, 0.05), (0.4, 0.7, 0.9), _O8_EFFECTS, {**_O8_RATIOS, "variance_inflation": 1.2},
        "discrimination_passed",
    ),
}  # fmt: skip


@pytest.mark.parametrize("case", list(_O8_CASES))
def test_each_conjunct_false_alone_fails_the_verdict(
    monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """V1 (vacuity lens, 2026-09-25): every conjunct of ``passed``, false with the others true.

    The one fixture that read ``passed`` had two conjuncts false, and the others asserted only a
    flag, so dropping any operand of the conjunction, or ``discrimination_passed`` from ``passed``,
    left the file green. The first assertion checks the fixture: exactly the intended flag is
    False. ``detection_threshold_rho is not None`` is implied by ``window_nonempty``, so it has no
    case of its own.
    """
    import gcpsig.controls.runners.power_sweep as ps

    test_a, p5, effects, ratios, false_flag = _O8_CASES[case]
    ta = dict(zip(_O8_RHOS, test_a, strict=True))
    pp = dict(zip(_O8_RHOS, p5, strict=True))

    def cell(*, magnitude_event: float, **_: Any) -> Any:
        return ps._CellOutcome(
            rejection_rate=ta[magnitude_event], mean_mmd_squared=0.0, n_simulations=200
        )

    def phase5(*, magnitude: float, **_: Any) -> dict[str, float]:
        keys = ("joint", "offdiagonal_mean", "spectral_radius", "participation_ratio")
        return dict.fromkeys(keys, pp[magnitude])

    monkeypatch.setattr(ps, "_run_cell", cell)
    monkeypatch.setattr(ps, "_run_phase5_cell", phase5)
    monkeypatch.setattr(
        ps,
        "_run_phase5_effects",
        lambda *, injection, **_: {**effects[injection], "participation_ratio": 0.0},
    )
    monkeypatch.setattr(
        ps, "_aggregate_variance_ratio", lambda *, injection, **_: ratios[injection]
    )
    r = ps.run_outcome8_control(rho_grid=_O8_RHOS, n_simulations_per_cell=200, B=10)
    flags = {f: getattr(r, f) for f in _O8_FLAGS}
    assert flags == {f: f != false_flag for f in _O8_FLAGS}, "fixture must isolate one conjunct"
    assert r.passed is (false_flag is None)
    # A failed verdict names a reason, whichever conjunct failed it: dropping the off-diagonal
    # or the Test-A-invisibility reason left a failed verdict with none (cr1 replay at HEAD,
    # survivors at power_sweep.py:1326 and :1332).
    assert (r.failure_reason is None) is (false_flag is None)
    # The reason field exists exactly when there is no threshold (survivor at :1196).
    assert (r.detection_threshold_reason is None) is (r.detection_threshold_rho is not None)


def _run_o8(
    monkeypatch: pytest.MonkeyPatch,
    effects: dict[str, dict[str, float]],
    ratios: dict[str, float],
    **over: Any,
) -> Any:
    """``run_outcome8_control`` on ``_O8_CASES["all_true"]``'s rates, with the given effects and
    variance ratios."""
    import gcpsig.controls.runners.power_sweep as ps

    test_a, p5, *_ = _O8_CASES["all_true"]
    ta = dict(zip(_O8_RHOS, test_a, strict=True))
    pp = dict(zip(_O8_RHOS, p5, strict=True))
    monkeypatch.setattr(
        ps,
        "_run_cell",
        lambda *, magnitude_event, **_: ps._CellOutcome(
            rejection_rate=ta[magnitude_event], mean_mmd_squared=0.0, n_simulations=200
        ),
    )
    keys = ("joint", "offdiagonal_mean", "spectral_radius", "participation_ratio")
    monkeypatch.setattr(
        ps, "_run_phase5_cell", lambda *, magnitude, **_: dict.fromkeys(keys, pp[magnitude])
    )
    monkeypatch.setattr(
        ps,
        "_run_phase5_effects",
        lambda *, injection, **_: {**effects[injection], "participation_ratio": 0.0},
    )
    monkeypatch.setattr(
        ps, "_aggregate_variance_ratio", lambda *, injection, **_: ratios[injection]
    )
    return ps.run_outcome8_control(rho_grid=_O8_RHOS, n_simulations_per_cell=200, B=10, **over)


def test_identical_draws_give_a_variance_ratio_of_exactly_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The proxy is a ratio of two variances, so equal draws give exactly 1.

    ``null_net.var()`` → ``.std()`` survived (cr1 replay at HEAD, ``power_sweep.py:1541``): the
    null network variance is about 1, so the mixed ratio moves only by 1–4 %, and every fixture
    routed far from the cuts. With both generators returning one fixed draw the ratio is 1.0
    exactly, and the mixed form is √var ≠ 1.
    """
    import gcpsig.controls.runners.power_sweep as ps

    fixed = np.random.default_rng(0).binomial(200, 0.5, size=(60 * 20, 4)).astype(np.float64)

    class Same:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def generate(self, *args: Any, **kwargs: Any) -> np.ndarray:
            return fixed

    monkeypatch.setattr(ps, "BinomialNullGenerator", Same)
    monkeypatch.setattr(ps, "InterEggCorrelationGenerator", Same)
    ratio = ps._aggregate_variance_ratio(
        injection="inter_egg_correlation", magnitude=0.1, T_seconds=60, n_eggs_per_window=4,
        master_seed=1,
    )  # fmt: skip
    assert ratio == 1.0


class TestTheOutcome8BoundaryCells:
    """The per-window control's comparisons at their exact cuts (cr1's survivors, replayed at HEAD).

    Each survived because every fixture sat off the boundary. The cuts are the module defaults:
    spectral identity tolerance 0.35 relative to the larger effect, the off-diagonal signs strict,
    and the variance-ratio cuts 1.5 (visible, inclusive) and 1.05 (invisible, inclusive).
    """

    def test_the_spectral_identity_tolerance_is_relative_to_the_larger_effect(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # |1.5 − 1.0| = 0.5 ≤ 0.35 × 1.5 = 0.525, but > 0.35 × 1.0 (survivor at :1255, max → min).
        r = _run_o8(
            monkeypatch,
            _with(_O8_EFFECTS, "inter_egg_correlation", spectral_radius=1.5),
            _O8_RATIOS,
        )
        assert r.spectral_identity_passed is True

    @pytest.mark.parametrize("arm", ["inter_egg_correlation", "sign_balanced"])
    def test_an_off_diagonal_effect_of_exactly_zero_has_no_sign(
        self, monkeypatch: pytest.MonkeyPatch, arm: str
    ) -> None:
        # (ii) must be > 0 and (v) < 0, strictly (survivors at :1257, > → >= and < → <=).
        r = _run_o8(monkeypatch, _with(_O8_EFFECTS, arm, offdiagonal_mean=0.0), _O8_RATIOS)
        assert r.offdiag_sign_passed is False
        assert r.passed is False

    def test_a_structure_effect_exactly_at_the_minimum_is_structure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # (ii) and (v) at exactly spectral_structure_min = 0.3 carry structure, identically
        # (survivors at :1252, >= → >, and at :1291, the routing's >= → >).
        effects = _with(
            _with(_O8_EFFECTS, "inter_egg_correlation", spectral_radius=0.3),
            "sign_balanced",
            spectral_radius=0.3,
        )
        r = _run_o8(monkeypatch, effects, _O8_RATIOS)
        assert r.spectral_identity_passed is True
        assert r.discrimination_routes["inter_egg_correlation"] == 1

    def test_iii_exactly_at_the_minimum_has_structure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # (iii) must sit strictly below the minimum to count as structure-free (:1253, < → <=).
        r = _run_o8(
            monkeypatch, _with(_O8_EFFECTS, "variance_inflation", spectral_radius=0.3), _O8_RATIOS
        )
        assert r.spectral_identity_passed is False

    def test_a_gap_exactly_at_the_identity_tolerance_is_identical(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # |1 − 2| = 1 = 0.5 × max(1, 2), exact in binary: inside the tolerance (:1254, <= → <).
        r = _run_o8(
            monkeypatch,
            _with(_O8_EFFECTS, "inter_egg_correlation", spectral_radius=2.0),
            _O8_RATIOS,
            spectral_identity_rel_tol=0.5,
        )
        assert r.spectral_identity_passed is True

    def test_a_ratio_at_the_visible_cut_is_visible(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # ratio >= 1.5 routes (ii) to Outcome 1 (survivor at :1289, >= → >).
        r = _run_o8(monkeypatch, _O8_EFFECTS, {**_O8_RATIOS, "inter_egg_correlation": 1.5})
        assert r.discrimination_routes["inter_egg_correlation"] == 1
        assert r.discrimination_passed is True

    def test_a_ratio_at_the_invisible_cut_is_invisible(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # ratio <= 1.05 routes (v) to Outcome 8 (survivor at :1290, <= → <).
        r = _run_o8(monkeypatch, _O8_EFFECTS, {**_O8_RATIOS, "sign_balanced": 1.05})
        assert r.discrimination_routes["sign_balanced"] == 8
        assert r.discrimination_passed is True


@pytest.mark.parametrize(("rate", "expected"), [(29 / 200, False), (30 / 200, True)])
def test_harness_informative_is_located_at_the_callers_alpha(
    monkeypatch: pytest.MonkeyPatch, rate: float, expected: bool
) -> None:
    """V4 (vacuity lens, 2026-09-25): the entry point passes its own ``alpha_rejection``.

    The fixtures sat at 0.0 and 0.06 against the default 0.05, so any threshold in [0, 0.06) at the
    call site gave both answers. At a non-default 0.1 on 3 points of 200, 30 is the first count
    significant at 0.05 / 3 (K3, 2026-09-28); at the default 0.05, 29 would be live too.
    """
    import gcpsig.controls.runners.power_sweep as ps

    rhos = (0.05, 0.1, 0.2)
    _stub_cells(monkeypatch, dict.fromkeys(rhos, 0.0), dict.fromkeys(rhos, rate))
    r = ps.run_outcome8_control(
        rho_grid=rhos, n_simulations_per_cell=200, B=10, alpha_rejection=0.1
    )
    assert r.harness_informative is expected


def test_the_phase5_and_effects_cells_share_the_ii_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """V5 (vacuity lens, 2026-09-25): the other arms ``_OUTCOME8_C``'s disclosure names.

    The R5 pin watched only the Test-A cells; the Phase-5 and effects cells draw through
    ``_generate_windows`` on their own seed slots, and a (v)-only offset there passed the file.
    """
    import gcpsig.controls.runners.power_sweep as ps

    real = ps._generate_windows
    seen: list[tuple[str, str, tuple[int, ...], tuple[int, ...]]] = []
    arm = {"name": ""}

    def spy(*, injection: str, seed_seq: np.random.SeedSequence, **kw: Any) -> Any:
        entropy = seed_seq.entropy
        assert isinstance(entropy, list)
        seen.append((arm["name"], injection, tuple(entropy), tuple(seed_seq.spawn_key)))
        return real(injection=injection, seed_seq=seed_seq, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(ps, "_generate_windows", spy)
    common: dict[str, Any] = {
        "magnitude": 0.1,
        "T_seconds": 20,
        "B": 9,
        "n_event_paths": 4,
        "n_baseline_paths": 4,
        "n_eggs_per_window": 4,
        "n_simulations": 1,
        "master_seed": 5,
    }
    for injection in ("inter_egg_correlation", "sign_balanced"):
        arm["name"] = "phase5"
        ps._run_phase5_cell(injection=injection, depth=4, alpha_rejection=0.5, **common)
        arm["name"] = "effects"
        ps._run_phase5_effects(injection=injection, **common)
    for name in ("phase5", "effects"):
        ii = [(e, k) for a, i, e, k in seen if a == name and i == "inter_egg_correlation"]
        v = [(e, k) for a, i, e, k in seen if a == name and i == "sign_balanced"]
        assert ii and ii == v, name


def test_equal_seeds_give_the_ii_and_v_generators_shared_draws() -> None:
    """V5: equal seeds share *draws* only because both generators draw in the same order.

    At ρ = 0 the two generators are identical, so the variance-ratio cells agree exactly; at ρ > 0
    the eggs loaded +√ρ are byte-identical and the −√ρ eggs differ. A generator that drew its
    idiosyncratic noise first would keep the seeds equal and share nothing.
    """
    import gcpsig.controls.runners.power_sweep as ps
    from gcpsig.controls.synthetic import (
        InterEggCorrelationGenerator,
        SignBalancedInterEggGenerator,
    )

    kw: dict[str, Any] = {
        "magnitude": 0.0,
        "T_seconds": 20,
        "n_eggs_per_window": 4,
        "master_seed": 5,
    }
    assert ps._aggregate_variance_ratio(
        injection="inter_egg_correlation", **kw
    ) == ps._aggregate_variance_ratio(injection="sign_balanced", **kw)
    ii = InterEggCorrelationGenerator(rho=0.1).generate(50, 4, seed=7)
    v = SignBalancedInterEggGenerator(rho=0.1).generate(50, 4, seed=7)
    assert np.array_equal(ii[:, :2], v[:, :2])
    assert not np.array_equal(ii[:, 2:], v[:, 2:]), "the fixture must load the halves oppositely"


class TestTheOutcome8ReasonsAndBounds:
    """Round 8 (linear lens, 2026-09-25): defects in rounds 3–5's own repairs.

    The failure reason is prose. It was the contract when the aggregator wrote it verbatim into the
    lock-in record; since 2026-09-25 the aggregator ignores the per-window verdict (chunk 2, K4) and
    labels Outcome 8 from the set-level control's structured fields, so the prose is read only by
    a human (claims lens C5). The false claims stay asserted absent, as a record of what it says.
    """

    RHOS: ClassVar[tuple[float, float, float]] = (0.05, 0.1, 0.2)

    def _run(self, monkeypatch: pytest.MonkeyPatch, ta: Any, p5: Any, **kw: Any) -> Any:
        import gcpsig.controls.runners.power_sweep as ps

        _stub_cells(
            monkeypatch,
            dict(zip(self.RHOS, ta, strict=True)),
            dict(zip(self.RHOS, p5, strict=True)),
        )
        return ps.run_outcome8_control(rho_grid=self.RHOS, n_simulations_per_cell=200, B=10, **kw)

    def test_a_window_absent_above_the_floor_is_not_called_unresolved(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """L2: only the deflation bound at the floor means the window is absent, not unresolved.

        Test A is already past the 0.10 bar at the first rho, and detection is measured above it,
        so extending the grid downward cannot open a window.
        """
        r = self._run(monkeypatch, (0.15, 0.6, 0.9), (0.4, 0.9, 1.0))
        assert (r.detection_at_grid_floor, r.deflation_at_grid_floor) == (False, True)
        assert r.window_nonempty is False
        assert "unresolved below the rho grid" not in r.failure_reason
        assert "no clean Outcome-8 detection window" in r.failure_reason

    def test_a_detection_bound_at_the_floor_is_unresolved(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        r = self._run(monkeypatch, (0.15, 0.6, 0.9), (0.9, 1.0, 1.0))
        assert (r.detection_at_grid_floor, r.deflation_at_grid_floor) == (True, True)
        assert "unresolved below the rho grid" in r.failure_reason

    def test_a_zero_width_window_is_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """L3: both bounds at one rho. Test A is exactly at the bar there (null) and rises after;
        Phase 5 reaches 0.80 exactly there. A window lies between its bounds, so it is empty, as
        in the set-level twin; the invisibility check at that rho still passes.
        """
        r = self._run(monkeypatch, (0.05, 0.10, 0.30), (0.4, 0.8, 1.0))
        assert r.detection_window == (0.1, 0.1)
        assert r.aggregate_invisible_passed is True
        assert r.window_nonempty is False

    def test_a_harness_that_never_rejects_is_not_labelled_the_finding(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """L5: there is no confirming rho, and Test A never rejected, so neither claim is made."""
        r = self._run(monkeypatch, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
        assert r.harness_informative is False and r.confirming_rho is None
        assert "Test A not invisible" not in r.failure_reason
        assert "no clean Outcome-8 detection window" not in r.failure_reason

    def test_the_callers_tolerance_decides_phase5_monotonicity(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A step down of 0.06 (12 of 200) is not monotone at 0.05 and is at 0.10.

        No per-window test passed a non-default tolerance, so the check reading the registered
        constant instead of the caller's argument passed the file (vacuity cut list, round 8).
        """
        p5 = (0.50, 0.44, 0.9)
        assert self._run(monkeypatch, (0.0, 0.0, 0.0), p5).phase5_monotonic is False
        loose = self._run(monkeypatch, (0.0, 0.0, 0.0), p5, monotonic_tolerance=0.10)
        assert loose.phase5_monotonic is True

    @pytest.mark.parametrize(("first", "at_floor"), [(0.10, False), (0.105, True)])
    def test_the_deflation_floor_is_strict_at_the_bar(
        self, monkeypatch: pytest.MonkeyPatch, first: float, at_floor: bool
    ) -> None:
        """A Test-A rate exactly at 0.10 on the first rung is null, so that bound is not at the
        floor; just above it is (I6's strictness, applied to I8's flag)."""
        r = self._run(monkeypatch, (first, 0.3, 0.6), (0.4, 0.9, 1.0))
        assert r.deflation_at_grid_floor is at_floor

    @pytest.mark.parametrize("bad", [-1.0, float("nan"), float("inf")])
    def test_a_bad_tolerance_is_refused_before_any_cell(
        self, monkeypatch: pytest.MonkeyPatch, bad: float
    ) -> None:
        """L7: NaN, inf and negatives failed only after every Phase-5 cell had run."""
        import gcpsig.controls.runners.power_sweep as ps

        ran: list[float] = []

        def cell(*, magnitude: float, **_: Any) -> dict[str, float]:
            ran.append(magnitude)
            return dict.fromkeys(
                ("joint", "offdiagonal_mean", "spectral_radius", "participation_ratio"), 0.5
            )

        monkeypatch.setattr(ps, "_run_phase5_cell", cell)
        with pytest.raises(ValueError):
            ps.run_outcome8_control(
                rho_grid=self.RHOS, n_simulations_per_cell=10, B=10, monotonic_tolerance=bad
            )
        assert ran == []
