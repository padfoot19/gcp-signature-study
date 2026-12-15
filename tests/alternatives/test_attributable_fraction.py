"""§7.7's residual at the least-exposed unit and attributable fraction (amendment 2026-12-06, fifth).

The estimator (:func:`gcpsig.alternatives.population_density.residual_fraction`), §7.7's reading of
it (:mod:`gcpsig.alternatives.attribution`), and the battery record that carries both
(:mod:`gcpsig.alternatives.battery_eval`, :mod:`gcpsig.alternatives.battery_run`).

Oracles, by part:

- **The point estimates**: a five-unit fit worked on paper (below, in
  :class:`TestTheEstimates`), the amendment's own definitions r = α̂ + β̂·x_min and
  f = β̂·(x̄ − x_min)/(α̂ + β̂·x̄), the identity f = 1 − r/Δ̄ the amendment states, and an exact
  line, whose residuals are all zero, so its HC3 intervals have zero width.
- **The HC3 covariance**: the amendment's matrix formula (XᵀX)⁻¹ Xᵀ diag(eᵢ²/(1 − hᵢ)²) X (XᵀX)⁻¹
  written out in the test with numpy on the raw design [1, x], its residuals from
  ``numpy.linalg.lstsq`` and its leverages from the hat matrix, so nothing of the estimator's own
  fit is read. ``statsmodels`` is not installed in the project's environment, so it is not compared.
- **The delta method**: the fraction's gradient by central finite differences of
  f(α, β) = β·D/(α + β·x̄), applied to the test's own covariance.
- **The quantile**: t₀.₉₇₅(n − 2) for both intervals (amendment 2026-12-06, fifth and seventh
  entries), checked against a printed table's value at the test's n.
- **The readings**: §7.7's sentences, each through the battery's real entry point
  (:func:`gcpsig.alternatives.battery_eval.evaluate_central`) on per-egg mean squares built to a
  known line, the stratified tests' verdicts set by hand, each reading with a positive control.

The tolerances are measured at §6.9.2's scale (regressor 3 to 8, Δ about 1e-3, 20 to 300 units,
5,000 fits, 2026-12-06): the estimator's variances agree with the raw-design sandwich to 1.6e-13
(residual) and 1.3e-12 (fraction) relative, and f with 1 − r/Δ̄ to 4.3e-16 on the scale
max(1, |r/Δ̄|). The two variances are the same in ℝ and not in float64: the raw design's XᵀX is
the worse conditioned, which is why the estimator works on the centred regressor.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from functools import cache
from types import SimpleNamespace
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest
from scipy.stats import t as student_t

import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.period_battery as pb
from gcpsig.alternatives import attribution as at
from gcpsig.alternatives import population_density as pd_
from gcpsig.alternatives.attribution import BatteryVerdicts, Coordinate, MaskFamily, Residual
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import CATEGORIES
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS
from gcpsig.supervised.outcome import BaseOutcome

F64 = npt.NDArray[np.float64]
T0 = datetime(2005, 1, 1, tzinfo=UTC)
EGGS = tuple(range(1, 13))
FAMILY = {e: FAMILIES[(e - 1) // 4] for e in EGGS}
#: The battery's minimums with §6.9.2's set low enough for six units of one event each.
MINIMUMS = {**PROVISIONAL_MINIMUMS, "events_per_egg": 1, "contributing_eggs": 3}

#: Six units' regressors, out of order, so the least-exposed unit is not the first (unit 1, 4.0).
X = {1: 6.5, 2: 4.0, 3: 5.0, 4: 7.0, 5: 4.5, 6: 6.0}
#: Small deviations from a line, uncorrelated with it in sign.
NOISE = {1: 0.002, 2: -0.002, 3: -0.001, 4: 0.001, 5: 0.002, 6: -0.002}


def _raw_sandwich(x: F64, y: F64) -> tuple[F64, F64]:
    """(α̂, β̂) and the amendment's HC3 covariance on the raw design, built from nothing of ours."""
    design = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(design, y, rcond=None)
    e = y - design @ coef
    bread = np.linalg.inv(design.T @ design)
    h = np.einsum("ij,jk,ik->i", design, bread, design)
    meat = design.T @ (design * (e**2 / (1.0 - h) ** 2)[:, None])
    return np.asarray(coef, dtype=np.float64), np.asarray(bread @ meat @ bread, dtype=np.float64)


def _scale_data(seed: int, n: int) -> tuple[F64, F64]:
    """Units at §6.9.2's scale: log10 population 3 to 8, Δ about 1e-3, noise growing with x."""
    rng = np.random.default_rng(seed)
    x = rng.uniform(3.0, 8.0, n)
    y = 2e-4 * x - 5e-4 + rng.normal(0.0, 1e-3, n) * (0.5 + 0.2 * x)
    return x, y


class TestTheEstimates:
    """Five units worked on paper. x = 1..5 and Δ = 1, 3, 2, 5, 4 (given out of order below).

    x̄ = 3, Σ(x − x̄)² = 10, Σ(x − x̄)(Δ − Δ̄) = 8, so β̂ = 4/5 and α̂ = 3 − 12/5 = 3/5; Δ̄ = 3,
    x_min = 1, D = 2. The residual r = 3/5 + 4/5 = 7/5 and the fraction f = (4/5)·2/3 = 8/15,
    which is 1 − (7/5)/3. The fitted values 1.4, 2.2, 3.0, 3.8, 4.6 leave e = −0.4, 0.8, −1.0, 1.2,
    −0.6; the leverages 1/5 + (x − 3)²/10 are 0.6, 0.3, 0.2, 0.3, 0.6, so e/(1 − h) = −1, 8/7,
    −5/4, 12/7, −3/2. r's weights on Δ, 1/5 − 2(x − 3)/10, are 3/5, 2/5, 1/5, 0, −1/5, and
    Var(r) = 9/25 + (64/49)(4/25) + (25/16)(1/25) + 0 + (9/4)(1/25) = 14141/19600. f's weights,
    (D/Δ̄)((x − 3)/10 − β̂/(5Δ̄)), are −38, −23, −8, 7, 22 over 225, and
    Var(f) = (1444 + 33856/49 + 100 + 144 + 1089)/50625 = 169929/2480625.
    """

    X = np.asarray([3.0, 5.0, 1.0, 4.0, 2.0])
    Y = np.asarray([2.0, 4.0, 1.0, 5.0, 3.0])

    def test_the_paper_values(self) -> None:
        got = pd_.residual_fraction(self.X, self.Y)
        assert (got.n, got.x_min, got.x_bar, got.delta_bar) == (5, 1.0, 3.0, 3.0)
        assert got.beta == pytest.approx(0.8, rel=1e-15)
        assert got.intercept == pytest.approx(0.6, rel=1e-14)
        assert got.residual == pytest.approx(1.4, rel=1e-15)
        assert got.fraction == pytest.approx(8 / 15, rel=1e-15)
        assert got.residual_se**2 == pytest.approx(float(Fraction(14141, 19600)), rel=1e-13)
        assert got.fraction_se is not None
        assert got.fraction_se**2 == pytest.approx(float(Fraction(169929, 2480625)), rel=1e-13)
        half = float(student_t.ppf(0.975, 3)) * got.residual_se
        assert got.residual_interval == pytest.approx((1.4 - half, 1.4 + half), rel=1e-14)
        # The interval straddles zero: no residual shown, and the fraction is still reported.
        assert got.reading is Residual.NO_RESIDUAL_SHOWN and got.fraction_undefined is None

    def test_the_fit_is_the_slope_s_own(self) -> None:
        """β̂ and α̂ are :func:`ols_slope`'s bit for bit: one fit, read twice."""
        got = pd_.residual_fraction(self.X, self.Y)
        slope = pd_.ols_slope(self.X, self.Y)
        assert (got.beta, got.intercept) == (slope.beta, slope.intercept)
        # r = α̂ + β̂·x_min, the amendment's own form, to the rounding α̂ carries.
        assert got.residual == pytest.approx(slope.intercept + slope.beta * got.x_min, abs=1e-15)

    def test_an_exact_line_has_zero_width_intervals(self) -> None:
        """Every residual eᵢ is zero, so HC3's covariance, and both intervals, vanish."""
        x = np.asarray([7.25, 4.5, 6.0, 5.0])
        y = 0.5 + 0.25 * x  # dyadic throughout, so the fit is exact
        got = pd_.residual_fraction(x, y)
        assert (got.residual_se, got.fraction_se) == (0.0, 0.0)
        assert got.residual == 0.5 + 0.25 * 4.5
        assert got.residual_interval == (got.residual, got.residual)
        assert got.fraction == 0.25 * (5.6875 - 4.5) / (0.5 + 0.25 * 5.6875)
        assert got.fraction_interval == (got.fraction, got.fraction)
        # A zero-width interval at a residual on Δ̄'s side (both positive) is substantial.
        assert got.reading is Residual.SUBSTANTIAL

    @pytest.mark.parametrize("seed", range(40))
    def test_the_fraction_is_one_less_the_residual_over_the_mean(self, seed: int) -> None:
        """f = 1 − r/Δ̄ (the amendment), to the measured 4.3e-16, with a tenfold margin."""
        got = pd_.residual_fraction(*_scale_data(seed, 20 + 7 * seed))
        assert got.fraction is not None
        ratio = got.residual / got.delta_bar
        assert abs(got.fraction - (1.0 - ratio)) <= 4e-15 * max(1.0, abs(ratio))


class TestTheCovariance:
    @pytest.mark.parametrize("seed", range(30))
    def test_the_residual_s_variance_is_the_raw_design_sandwich_s(self, seed: int) -> None:
        x, y = _scale_data(seed, 20 + 9 * seed)
        got = pd_.residual_fraction(x, y)
        coef, cov = _raw_sandwich(x, y)
        c = np.asarray([1.0, x.min()])
        assert got.residual_se**2 == pytest.approx(float(c @ cov @ c), rel=1e-10)
        # The same covariance's (β, β) element is the slope's HC3 variance (§6.9.2).
        slope = pd_.ols_slope(x, y)
        t = float(student_t.ppf(0.975, x.size - 2))
        assert ((slope.interval[1] - slope.beta) / t) ** 2 == pytest.approx(cov[1, 1], rel=1e-10)
        assert (got.intercept, got.beta) == pytest.approx(tuple(coef), rel=1e-9)
        half = t * got.residual_se
        assert got.residual_interval == pytest.approx(
            (got.residual - half, got.residual + half), rel=1e-15, abs=1e-18
        )

    @pytest.mark.parametrize("seed", range(30))
    def test_the_fraction_s_variance_is_the_delta_method_s(self, seed: int) -> None:
        x, y = _scale_data(100 + seed, 20 + 9 * seed)
        got = pd_.residual_fraction(x, y)
        (alpha, beta), cov = _raw_sandwich(x, y)
        reach = float(x.mean() - x.min())

        def f(a: float, b: float) -> float:
            return b * reach / (a + b * float(x.mean()))

        ha, hb = 1e-6 * abs(alpha) + 1e-9, 1e-6 * abs(beta) + 1e-9
        gradient = np.asarray(
            [
                (f(alpha + ha, beta) - f(alpha - ha, beta)) / (2 * ha),
                (f(alpha, beta + hb) - f(alpha, beta - hb)) / (2 * hb),
            ]
        )
        assert got.fraction is not None and got.fraction_se is not None
        assert got.fraction == pytest.approx(f(alpha, beta), rel=1e-9)
        assert got.fraction_se**2 == pytest.approx(float(gradient @ cov @ gradient), rel=1e-6)
        assert got.fraction_interval is not None
        margin = (got.fraction_interval[1] - got.fraction_interval[0]) / 2
        quantile = float(student_t.ppf(0.975, x.size - 2))
        assert margin == pytest.approx(quantile * got.fraction_se, rel=1e-12)


#: t₀.₉₇₅ at 3 and 18 degrees of freedom, from a printed table of Student's t (to the ten digits
#: such tables give), not from scipy: the five-unit paper fit's n − 2 and §6.9.2's floor of 20 units'.
T_975 = {3: 3.1824463053, 18: 2.1009220402}


class TestTheQuantile:
    """Both intervals at t₀.₉₇₅(n − 2), β's quantile: the residual's by the fifth entry, the
    fraction's by the seventh, the owner's decision that it comes "at the same quantile" (amendment
    2026-12-06). The oracle is the tabled t at the test's n. The normal quantile, the delta method's
    textbook one, is 1.960 against 3.182 and 2.101, so it fails both."""

    def test_the_paper_fit_s_intervals_are_at_t_on_three_degrees(self) -> None:
        got = pd_.residual_fraction(TestTheEstimates.X, TestTheEstimates.Y)
        assert got.fraction is not None and got.fraction_se is not None
        assert got.fraction_interval is not None
        f_half = (got.fraction_interval[1] - got.fraction_interval[0]) / 2
        r_half = (got.residual_interval[1] - got.residual_interval[0]) / 2
        assert f_half / got.fraction_se == pytest.approx(T_975[3], rel=1e-10)
        assert r_half / got.residual_se == pytest.approx(T_975[3], rel=1e-10)
        # The paper's numbers: f = 8/15 ± 3.1824·√(169929/2480625).
        half = T_975[3] * float(Fraction(169929, 2480625)) ** 0.5
        assert got.fraction_interval == pytest.approx((8 / 15 - half, 8 / 15 + half), rel=1e-9)

    def test_twenty_units_intervals_are_at_t_on_eighteen_degrees(self) -> None:
        x, y = _scale_data(0, 20)
        got = pd_.residual_fraction(x, y)
        assert got.n == 20
        assert got.fraction_se is not None and got.fraction_interval is not None
        f_half = (got.fraction_interval[1] - got.fraction_interval[0]) / 2
        r_half = (got.residual_interval[1] - got.residual_interval[0]) / 2
        assert f_half / got.fraction_se == pytest.approx(T_975[18], rel=1e-10)
        assert r_half / got.residual_se == pytest.approx(T_975[18], rel=1e-10)


class TestTheRefusals:
    """The fit's own refusals, as :func:`ols_slope` makes them (§6.9.2's "Underpowered")."""

    def test_a_unit_of_leverage_one_is_refused(self) -> None:
        with pytest.raises(pd_.SlopeUndefinedError):
            pd_.residual_fraction(np.asarray([5.0, 5.0, 6.0]), np.asarray([0.1, 0.3, 0.9]))
        # Mirror: three units at three values are a fit.
        assert pd_.residual_fraction(np.asarray([4.0, 5.0, 6.0]), np.asarray([0.1, 0.3, 0.9]))

    def test_a_regressor_that_does_not_vary_and_too_few_units_are_refused(self) -> None:
        with pytest.raises(pd_.SlopeUndefinedError):
            pd_.residual_fraction(np.full(4, 5.0), np.asarray([0.1, 0.3, 0.9, 0.2]))
        with pytest.raises(ValueError) as short:
            pd_.residual_fraction(np.asarray([1.0, 2.0]), np.asarray([0.1, 0.3]))
        assert short.type is ValueError

    def test_the_test_s_residual_is_none_exactly_where_its_slope_is(self) -> None:
        effects = {e: pd_.EggEffect(e, d, 40, 400) for e, d in ((1, 0.1), (2, 0.3), (3, 0.9))}
        for regressor in ({1: 5.0, 2: 5.0, 3: 6.0}, {1: 5.0, 2: 5.0, 3: 5.0}):
            result = pd_.run_population_density_test(effects, {100.0: regressor}, min_eggs=3)
            assert result.slope is None and result.residual is None
            assert pd_.residual_entry(result)["reading"] == "not_estimable"
            assert pd_.residual_entry(result)["not_estimable"] == pd_.NO_FIT
        ok = pd_.run_population_density_test(effects, {100.0: {1: 4.0, 2: 5.0, 3: 6.0}}, min_eggs=3)
        assert ok.slope is not None and ok.residual is not None
        assert (ok.residual.beta, ok.residual.intercept) == (ok.slope.beta, ok.slope.intercept)
        assert ok.residual == pd_.residual_fraction(
            np.asarray([4.0, 5.0, 6.0]), np.asarray([0.1, 0.3, 0.9])
        )


# --------------------------------------------------------------------- through the battery


def _window(rng: np.random.Generator, t: datetime, *, gap: bool) -> Window:
    sums = rng.binomial(200, 0.5, size=(60, len(EGGS))).astype(np.float32)
    valid = np.ones(sums.shape, dtype=bool)
    if gap:
        valid[5, 0] = False
    return Window(
        t_start=t,
        duration_seconds=60,
        egg_ids=EGGS,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=EGGS,
    )


@cache
def _windows(gap: bool) -> be.BatteryData:
    """Forty events' real windows, for the views the evaluation reads besides §6.9.2's."""
    rng = np.random.default_rng(1)
    data = be.new_battery_data()
    for k in range(40):
        t = T0 + timedelta(days=k)
        event = _window(rng, t, gap=gap and k == 0)
        baselines = [_window(rng, t + timedelta(hours=h), gap=False) for h in (1, 2)]
        be.add_event(data, k, event, baselines, lambda e, w: FAMILY[e], tau=3, depth=5)
    return data


def _unit(egg: int) -> tuple[int, float, float]:
    return (egg, 0.0, 0.0)


def _site_of(egg: int, when: datetime) -> tuple[int, float, float]:
    return _unit(egg)


def _line(a: float, b: float, *, noise: bool = True) -> dict[int, float]:
    """Each unit's Δ on the line a + b·x, with :data:`NOISE` unless told otherwise."""
    return {u: a + b * x + (NOISE[u] if noise else 0.0) for u, x in X.items()}


def _evaluate(
    monkeypatch: pytest.MonkeyPatch,
    deltas: Mapping[int, float],
    *,
    device: str = "not_supported",
    category: str = "consistent",
    timing_p: float | None = None,
    regressor: Mapping[int, float] = X,
) -> dict[str, Any]:
    """The central battery on forty events, §6.9.2's per-egg mean squares giving each unit ``deltas``.

    Each unit is one egg at one site, one event window and one baseline window: its event mean
    square is its Δ and its baseline mean square zero, so its Δ is exactly ``deltas``. §6.9.1's and
    §6.9.3's verdicts are set (``device``, ``category``) at every reading and level; §6.9.4 reads
    p = ``timing_p`` on windows with a gap, or is artefact-free and not supported.
    """
    verdict = {"§6.9.1": device, "§6.9.3": category}

    def stratified(strata: Any, event_ids: Any, *, control_id: str, **kw: Any) -> Any:
        return SimpleNamespace(
            verdict=verdict[control_id],
            mmd2={},
            mmd2_interval={},
            unreadable={},
            contributing_events={},
            pairs=(),
        )

    monkeypatch.setattr(be, "run_stratified_test", stratified)
    squares = [("event", T0, dict(deltas)), ("baseline", T0, dict.fromkeys(deltas, 0.0))]
    data = replace(_windows(timing_p is not None), squares=squares)
    return be.evaluate_central(
        data,
        coding={k: CATEGORIES[k % 3] for k in range(40)},
        site_of=_site_of,
        log_population={100.0: {_unit(u): x for u, x in regressor.items()}},
        c_phi=0.5,
        boot_seed=3,
        timing_p=lambda d: 1.0 if timing_p is None else timing_p,
        depth=5,
        n_boot=50,
        minimums=MINIMUMS,
    )


def _fit_of(deltas: Mapping[int, float]) -> pd_.ResidualFraction:
    """The estimator on the units' points, read straight from ``X`` and ``deltas``."""
    units = sorted(deltas)
    return pd_.residual_fraction(
        np.asarray([X[u] for u in units]), np.asarray([deltas[u] for u in units])
    )


class TestTheReadingsThroughTheBattery:
    """§7.7's readings, each on the battery's real entry point, an Outcome-9 attribution unless said.

    Every case's §6.9.2 verdict is checked first: Outcome 9 needs it consistent.
    """

    def _read(self, record: Mapping[str, Any]) -> tuple[str, Mapping[str, Any]]:
        assert record["attribution"]["outcome"] == 9
        entry = record["attributable_fraction"]
        return entry["reading"], entry

    def test_a_residual_on_the_positive_mean_s_side_is_substantial_and_goes_to_7_5(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = _evaluate(monkeypatch, _line(0.5, 0.1))
        assert record["population_density"] == "consistent"
        reading, entry = self._read(record)
        assert record["population_residual"]["delta_bar"] > 0.0
        assert record["population_residual"]["residual_interval"][0] > 0.0
        assert (reading, entry["section_7_5"]) == ("substantial", at.SECTION_7_5_RESIDUAL)

    def test_a_residual_on_the_negative_mean_s_side_is_substantial_too(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = _evaluate(monkeypatch, {u: -d for u, d in _line(0.5, 0.1).items()})
        assert record["population_density"] == "consistent"
        reading, entry = self._read(record)
        assert record["population_residual"]["delta_bar"] < 0.0
        assert record["population_residual"]["residual_interval"][1] < 0.0
        assert (reading, entry["section_7_5"]) == ("substantial", at.SECTION_7_5_RESIDUAL)

    def test_a_residual_whose_interval_holds_zero_is_no_residual_shown(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The line meets zero at the least-exposed unit (x = 4): r is the noise there.
        record = _evaluate(monkeypatch, _line(-0.4, 0.1))
        assert record["population_density"] == "consistent"
        reading, entry = self._read(record)
        low, high = record["population_residual"]["residual_interval"]
        assert low < 0.0 < high
        assert (reading, entry["section_7_5"], entry["report"]) == (
            "no_residual_shown",
            None,
            at.REPORT_NO_RESIDUAL_SHOWN,
        )
        # The fraction is reported in either case, and decides nothing.
        assert entry["residual"]["fraction"] is not None

    def test_a_residual_wholly_on_the_other_side_reads_opposite_and_routes_nowhere(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # r = −0.95 + 0.2·4 = −0.15 at the least-exposed unit; Δ̄ = −0.95 + 0.2·5.5 = 0.15.
        record = _evaluate(monkeypatch, _line(-0.95, 0.2))
        assert record["population_density"] == "consistent"
        reading, entry = self._read(record)
        assert record["population_residual"]["delta_bar"] > 0.0
        assert record["population_residual"]["residual_interval"][1] < 0.0
        assert (reading, entry["section_7_5"], entry["report"]) == (
            "opposite_sign",
            None,
            at.REPORT_OPPOSITE_SIGN,
        )
        # Reported with its sign: the record states r itself.
        assert entry["residual"]["residual"] < 0.0

    def test_a_zero_mean_effect_leaves_the_fraction_undefined(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Δ = 0.5·(x − 5.5): dyadic, so the units' mean is exactly zero.
        deltas = {u: 0.5 * (x - 5.5) for u, x in X.items()}
        record = _evaluate(monkeypatch, deltas)
        assert record["population_density"] == "consistent"
        reading, entry = self._read(record)
        block = record["population_residual"]
        assert block["delta_bar"] == 0.0
        assert (block["fraction"], block["fraction_se"], block["fraction_interval"]) == (
            None,
            None,
            None,
        )
        assert block["fraction_undefined"] == pd_.FRACTION_UNDEFINED
        # Δ̄ has no side, so the residual, wholly negative, is neither substantial nor opposite.
        assert block["residual_interval"] == [-0.75, -0.75]
        assert reading == "no_residual_shown" and entry["section_7_5"] is None
        # Positive control: the same line moved off zero has a fraction.
        moved = _evaluate(monkeypatch, {u: d + 0.25 for u, d in deltas.items()})
        assert moved["population_residual"]["fraction"] is not None
        assert moved["population_residual"]["fraction_undefined"] is None

    @pytest.mark.parametrize(
        ("rule", "device", "category", "timing_p", "deltas"),
        [
            # §6.9.2 consistent and §6.9.3 not: a partial EMI signature, rule 5.
            (5, "not_supported", "not_supported", None, _line(0.5, 0.1)),
            # §6.9.4 consistent, the rest not supported: rule 1, Outcome 10.
            (1, "not_supported", "not_supported", 0.001, _line(0.3, 0.0)),
            # §6.9.1 consistent, the rest not supported: rule 3, Outcome 7.
            (3, "consistent", "not_supported", None, _line(0.3, 0.0)),
            # Every test not supported: rule 4, the base outcome retained.
            (4, "not_supported", "not_supported", None, _line(0.3, 0.0)),
        ],
    )
    def test_every_other_attribution_reads_it_not_estimable(
        self,
        monkeypatch: pytest.MonkeyPatch,
        rule: int,
        device: str,
        category: str,
        timing_p: float | None,
        deltas: dict[int, float],
    ) -> None:
        record = _evaluate(monkeypatch, deltas, device=device, category=category, timing_p=timing_p)
        assert record["attribution"]["rule"] == rule
        # The fit is there to read: what refuses it is the attribution.
        assert record["population_residual"]["reading"] != "not_estimable"
        entry = record["attributable_fraction"]
        assert (entry["estimable"], entry["reading"], entry["why"]) == (
            False,
            "not_estimable",
            at.FRACTION_NOT_ESTIMABLE,
        )
        assert (entry["residual"], entry["section_7_5"]) == (None, None)

    def test_the_positive_control_for_not_estimable_is_the_same_fit_under_outcome_9(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Rule 5's case above with §6.9.3 consistent: the same fit, estimable."""
        record = _evaluate(monkeypatch, _line(0.5, 0.1), category="consistent")
        assert record["attribution"]["rule"] == 2
        assert record["attributable_fraction"]["estimable"] is True

    def test_section_6_9_9_s_attribution_reads_it_not_estimable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A base Outcome 8 engages §6.9.9 alone: not estimable, however §6.9.2 and §6.9.3 read.

        The evaluation reads a strong confirmation only, so this goes through §7.7's own reader,
        the one the main-set composer applies to its base outcome.
        """
        record = _evaluate(monkeypatch, _line(0.5, 0.1))
        block = record["population_residual"]
        four = (Coordinate.NOT_SUPPORTED, Coordinate.CONSISTENT, Coordinate.CONSISTENT)
        for mask in MaskFamily:
            verdicts = BatteryVerdicts(*four, Coordinate.NOT_SUPPORTED, mask_family=mask)
            eight = at.attribute(
                BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE, verdicts
            )
            assert at.attributable_fraction(eight, block)["reading"] == "not_estimable"
            # Positive control: the same verdicts on a base Outcome 1 are Outcome 9.
            one = at.attribute(BaseOutcome.STRONG_CONFIRMATION, verdicts)
            assert at.attributable_fraction(one, block)["reading"] == "substantial"

    def test_no_fit_reads_not_estimable_in_the_record(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Two units at one regressor and one alone: leverage one, so no slope and no residual."""
        deltas = {1: 0.1, 2: 0.3, 3: 0.9}
        record = _evaluate(monkeypatch, deltas, regressor={1: 5.0, 2: 5.0, 3: 6.0})
        assert record["population_density"] == "underpowered"
        block = record["population_residual"]
        assert (block["reading"], block["not_estimable"], block["residual"]) == (
            "not_estimable",
            pd_.NO_FIT,
            None,
        )
        assert record["attributable_fraction"]["reading"] == "not_estimable"
        # Positive control: the third unit moved off the others' value is a fit.
        fitted = _evaluate(monkeypatch, deltas, regressor={1: 4.0, 2: 5.0, 3: 6.0})
        assert fitted["population_residual"]["reading"] != "not_estimable"


class TestTheRecord:
    """The record write: the evaluation's block is the estimator's on the same units, §6.9.2's
    entry carries it, and the archive's record keeps it and drops what the calibration's attribution
    read."""

    def test_the_central_record_carries_the_estimator_on_the_units(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        deltas = _line(0.5, 0.1)
        record = _evaluate(monkeypatch, deltas)
        want = _fit_of(deltas)
        block = record["population_residual"]
        assert block["n"] == 6 and block["radius_km"] == 100.0 and block["confidence"] == 0.95
        assert (block["x_min"], block["x_bar"]) == (4.0, want.x_bar)
        for name in ("delta_bar", "beta", "residual", "residual_se", "fraction", "fraction_se"):
            assert block[name] == getattr(want, name), name
        assert block["residual_interval"] == list(want.residual_interval)
        assert block["fraction_interval"] == list(want.fraction_interval or ())
        # Strict JSON: every number the record states is finite, and it reads back unchanged.
        text = json.dumps(record, allow_nan=False)
        assert json.loads(text)["population_residual"] == block

    def test_the_period_record_carries_it_too(self, monkeypatch: pytest.MonkeyPatch) -> None:
        deltas = _line(0.5, 0.1)
        acc = pb.PeriodAccumulator(families=("Mindsong", "Orion"), site_of=_site_of)
        rng = np.random.default_rng(5)
        width = sum(4**n for n in range(1, 6))
        for block in range(8):
            positions = [
                [
                    pb.TileReading(
                        start=T0 + timedelta(days=block, minutes=15 * j),
                        network=rng.standard_normal(width),
                        network_read=True,
                        family={f: rng.standard_normal(width) for f in ("Mindsong", "Orion")},
                        failed={},
                        squares=dict(deltas) if j == 0 else dict.fromkeys(deltas, 0.0),
                        metrics=rng.random(3),
                    )
                    for j in range(6)
                ]
            ]
            acc.add_block(block, positions)

        def stratified(strata: Any, n: int, *, control_id: str, **kw: Any) -> Any:
            verdict = "consistent" if control_id == "§6.9.3" else "not_supported"
            return SimpleNamespace(
                verdict=verdict,
                contributing_events={},
                mmd2={},
                mmd2_interval={},
                unreadable={},
                pairs=(),
            )

        monkeypatch.setattr(pb, "run_period_stratified_test", stratified)
        # §6.9.4's permutations need B = 10,000; its verdict is not what this reads.
        monkeypatch.setattr(
            pb,
            "run_period_timing_test",
            lambda *a, n_permutations, **kw: SimpleNamespace(
                rejected=False,
                joint_p=0.5,
                joint_statistic=0.0,
                per_metric_p=(0.5, 0.5, 0.5),
                per_metric_statistic=(0.0, 0.0, 0.0),
                event_metric_means=(0.0, 0.0, 0.0),
                shadow_metric_means=(0.0, 0.0, 0.0),
                n_permutations=n_permutations,
                silent_counts=kw.get("silent_counts"),
            ),
        )
        record = be.evaluate_period(
            acc,
            coding={k: CATEGORIES[k % 3] for k in range(8)},
            log_population={100.0: {_unit(u): x for u, x in X.items()}},
            c_phi=0.5,
            boot_seed=3,
            timing_seed=4,
            half="keep",
            depth=5,
            n_boot=50,
            b_timing=50,
            minimums=MINIMUMS,
        )
        effects, _ = acc.site_effects()
        want = pd_.residual_entry(
            pd_.run_population_density_test(
                effects,
                {100.0: {_unit(u): x for u, x in X.items()}},
                min_events=1,
                min_eggs=3,
            )
        )
        assert record["population_residual"] == want and want["reading"] == "substantial"
        assert record["attribution"]["outcome"] == 9
        assert record["attributable_fraction"]["reading"] == "substantial"
        # §6.9.2's slope, stated as the central record states it (since battery_run's version 4):
        # the one fit's β̂, which the residual block carries, and the least-squares slope of the
        # units' Δ on their regressor taken here from the raw design (oracle: _raw_sandwich, which
        # reads nothing of the estimator). Mirror: the central record states it the same way.
        units = sorted(effects, key=lambda unit: unit[0])
        x = np.asarray([X[unit[0]] for unit in units])
        y = np.asarray([effects[unit].delta for unit in units])
        assert record["population_slope"] == want["beta"] is not None
        assert record["population_slope"] == pytest.approx(_raw_sandwich(x, y)[0][1], rel=1e-12)
        central = _evaluate(monkeypatch, deltas)
        assert central["population_slope"] == central["population_residual"]["beta"]

    def test_section_6_9_2_s_entry_carries_the_block_and_the_archive_drops_the_reading(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        evaluation = _evaluate(monkeypatch, _line(0.5, 0.1))
        surviving = list(br.SECTIONS.values())
        entries = br.primary_entries(
            evaluation,
            surviving_tests=surviving,
            fallback_adopted=False,
            minimums=MINIMUMS,
            auxiliary={},
        )
        assert entries["population_density"]["residual"] == evaluation["population_residual"]
        assert all("residual" not in entries[t] for t in br.SECTIONS if t != "population_density")
        # A §6.9.2 demoted carries no verdict and no residual: no fit is read for the attribution.
        demoted = br.primary_entries(
            evaluation,
            surviving_tests=[s for s in surviving if s != "§6.9.2"],
            fallback_adopted=False,
            minimums=MINIMUMS,
            auxiliary={},
        )
        assert "residual" not in demoted["population_density"]
        body = br.battery_body(
            evaluation,
            carrier="central",
            carrying_half="keep",
            phase3_record={},
            phase5_record={},
            mask_family={},
            exploratory={},
            registered={
                "surviving_tests": surviving,
                "fallback_adopted": False,
                "minimums": MINIMUMS,
            },
            inputs={},
            auxiliary={},
        )
        kept = body["evaluation"]
        assert kept["population_residual"] == evaluation["population_residual"]
        assert "attribution" not in kept and "attributable_fraction" not in kept
        assert body["primary"]["population_density"]["residual"] == kept["population_residual"]


class TestTheReader:
    """:func:`attributable_fraction` for an Outcome-9 attribution: the record's block is read, and
    refused where it is not one §6.9.2's consistent fit can have written."""

    NINE = at.attribute(
        BaseOutcome.STRONG_CONFIRMATION,
        BatteryVerdicts(
            Coordinate.NOT_SUPPORTED,
            Coordinate.CONSISTENT,
            Coordinate.CONSISTENT,
            Coordinate.NOT_SUPPORTED,
        ),
    )

    def _block(self) -> dict[str, Any]:
        x = np.asarray(list(X.values()))
        y = np.asarray(list(_line(0.5, 0.1).values()))
        result = SimpleNamespace(residual=pd_.residual_fraction(x, y), radius_km=100.0)
        return pd_.residual_entry(result)  # type: ignore[arg-type]

    def test_an_outcome_9_attribution_with_no_residual_is_refused(self) -> None:
        assert self.NINE.outcome == 9
        with pytest.raises(ValueError):
            at.attributable_fraction(self.NINE, None)
        no_fit = SimpleNamespace(residual=None, radius_km=100.0)
        with pytest.raises(ValueError):
            at.attributable_fraction(self.NINE, pd_.residual_entry(no_fit))  # type: ignore[arg-type]
        # Mirror: an estimable block is read.
        assert at.attributable_fraction(self.NINE, self._block())["estimable"] is True

    def test_a_reading_its_own_interval_does_not_give_is_refused(self) -> None:
        block = self._block()
        assert block["reading"] == "substantial"
        with pytest.raises(ValueError):
            at.attributable_fraction(self.NINE, {**block, "reading": "no_residual_shown"})
        # Mirror: the reading its numbers give is read back as written.
        assert at.attributable_fraction(self.NINE, block)["residual"] == block

    def test_the_reading_is_strict_at_zero_and_needs_a_side(self) -> None:
        """An endpoint at zero is not clear of it (§6.9.2's "excludes zero"); a zero Δ̄ has no side."""
        assert at.residual_reading((0.0, 1.0), 1.0) is Residual.NO_RESIDUAL_SHOWN
        assert at.residual_reading((2**-30, 1.0), 1.0) is Residual.SUBSTANTIAL
        assert at.residual_reading((-1.0, 0.0), -1.0) is Residual.NO_RESIDUAL_SHOWN
        assert at.residual_reading((-1.0, -(2**-30)), -1.0) is Residual.SUBSTANTIAL
        assert at.residual_reading((-1.0, -(2**-30)), 1.0) is Residual.OPPOSITE_SIGN
        assert at.residual_reading((2**-30, 1.0), -1.0) is Residual.OPPOSITE_SIGN
        assert at.residual_reading((2**-30, 1.0), 0.0) is Residual.NO_RESIDUAL_SHOWN
        assert at.residual_reading((-1.0, -(2**-30)), 0.0) is Residual.NO_RESIDUAL_SHOWN

    @pytest.mark.parametrize(
        ("interval", "delta_bar"),
        [
            ((float("nan"), 1.0), 1.0),
            ((1.0, float("nan")), 1.0),
            ((1.0, float("inf")), 1.0),
            ((float("-inf"), 1.0), 1.0),
            ((1.0, -1.0), 1.0),
            ((0.5, 1.0), float("nan")),
            ((0.5, 1.0), float("inf")),
        ],
    )
    def test_numbers_that_are_no_interval_or_no_mean_are_refused_and_not_read(
        self, interval: tuple[float, float], delta_bar: float
    ) -> None:
        """A NaN endpoint fails every comparison, so it read ``no_residual_shown``, and a reversed
        interval ``substantial``, until 2026-12-15. Through the record's reader too, which
        re-derives the reading: whichever of the three readings the record states beside those
        numbers, it is refused."""
        with pytest.raises(ValueError):
            at.residual_reading(interval, delta_bar)
        block = {**self._block(), "residual_interval": list(interval), "delta_bar": delta_bar}
        for stated in ("substantial", "opposite_sign", "no_residual_shown"):
            with pytest.raises(ValueError):
                at.attributable_fraction(self.NINE, {**block, "reading": stated})

    def test_an_interval_of_one_point_is_read(self) -> None:
        """The refusal's edge: equal endpoints are an interval (a fit with no residual has one)."""
        assert at.residual_reading((0.5, 0.5), 1.0) is Residual.SUBSTANTIAL
