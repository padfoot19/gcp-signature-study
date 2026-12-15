"""§6.9.1's and §6.9.3's shared statistic: Test A by stratum and the paired bootstrap over events.

Oracles, by part:

- **A replicate**: the resampled rows laid out one by one, duplicates and all, and production's
  unbiased linear MMD² taken on them; the tie correction, one constant from the stratum's own rows
  (the owner's decision of 2026-12-08, item 6(a), amendment 2026-12-08, thirteenth entry), typed
  here.
- **The tie correction**: Efron's bias correction, E*[θ̂*] − θ̂ (Efron & Tibshirani 1993, ch. 10),
  by enumerating every resample of a six-event set and feeding all 6⁶ of them to the bootstrap in
  place of its draws, so the bootstrap mean is exact and carries no Monte Carlo error.
- **The resample**: counts that sum to the event set's size, and one resample for every stratum.
- **The verdict**: §6.9.1's three clauses worked by hand on hand-built pairs.
- **The reading**: constructions whose answer is known, a stratum carrying a large effect and
  strata carrying none.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.alternatives import stratified as st
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.paths.features import phi_weight, window_feature
from gcpsig.paths.window import Window

F64 = npt.NDArray[np.float64]

DEPTH = 2
DIM = 4 + 16
C = 0.5


def _stratum(
    rng: np.random.Generator,
    name: str,
    events: list[int],
    *,
    baselines_each: int = 3,
    shift: float = 0.0,
) -> st.StratumContrast:
    owners = [e for e in events for _ in range(baselines_each)]
    return st.StratumContrast(
        name=name,
        event_ids=tuple(events),
        baseline_event_ids=tuple(owners),
        events=rng.standard_normal((len(events), DIM)) + shift,
        baselines=rng.standard_normal((len(owners), DIM)),
    )


def _rows(
    stratum: st.StratumContrast, counts: F64, event_ids: list[int], *, matched: bool
) -> tuple[F64, F64]:
    """The φ-weighted rows of one resample, each event's rows repeated as often as it is drawn."""
    times = {event: int(c) for event, c in zip(event_ids, counts, strict=True)}
    x = phi_weight(stratum.events, c=C, depth=DEPTH)
    y = phi_weight(stratum.baselines, c=C, depth=DEPTH)
    xs = [row for row, event in zip(x, stratum.event_ids, strict=True) for _ in range(times[event])]
    ys = [
        row
        for row, event in zip(y, stratum.baseline_event_ids, strict=True)
        for _ in range(times[event] if matched else 1)
    ]
    return np.asarray(xs), np.asarray(ys)


def _tie_constant(stratum: st.StratumContrast, *, matched: bool) -> float:
    """Amendment 2026-12-08 (thirteenth entry)'s constant from the stratum's φ-weighted rows: the
    event arm's ``tr(Σ̂)/n`` at divisor n − 1 (``np.cov``); with ``matched``, each event's baseline
    sum about its rows' share of the baseline mean, over M(M − 1), less twice its covariance with
    the event's row over nM."""
    x = phi_weight(stratum.events, c=C, depth=DEPTH)
    n = int(x.shape[0])
    shift = float(np.trace(np.cov(x, rowvar=False, ddof=1))) / n
    if not matched:
        return shift
    y = phi_weight(stratum.baselines, c=C, depth=DEPTH)
    m, y_bar, x_bar = int(y.shape[0]), y.mean(axis=0), x.mean(axis=0)
    owners = np.asarray(stratum.baseline_event_ids)
    within = between = 0.0
    for event in sorted(set(stratum.baseline_event_ids)):
        rows = y[owners == event]
        residual = rows.sum(axis=0) - len(rows) * y_bar
        within += float(residual @ residual)
        if event in stratum.event_ids:
            between += float((x[stratum.event_ids.index(event)] - x_bar) @ residual)
    return shift + within / (m * (m - 1)) - 2.0 * between / (n * m)


@pytest.mark.parametrize("baselines", ["matched", "fixed"])
@pytest.mark.parametrize("tie_corrected", [False, True])
def test_a_replicate_is_the_unbiased_mmd_on_the_resampled_rows(
    baselines: st.BaselineResampling, tie_corrected: bool
) -> None:
    rng = np.random.default_rng(1)
    event_ids = list(range(100, 112))
    whole = _stratum(rng, "whole", event_ids)
    part = _stratum(rng, "part", event_ids[::2], baselines_each=2, shift=0.4)
    got = st.paired_bootstrap(
        [whole, part],
        event_ids,
        depth=DEPTH,
        c_phi=C,
        n_boot=25,
        seed=9,
        baselines=baselines,
        tie_corrected=tie_corrected,
    )
    counts = st.bootstrap_counts(len(event_ids), 25, 9)
    for stratum in (whole, part):
        for replicate, row in zip(got[stratum.name], counts, strict=True):
            x, y = _rows(stratum, row, event_ids, matched=baselines == "matched")
            if x.shape[0] < 2:
                assert not np.isfinite(replicate)
                continue
            expected = float(linear_mmd_squared(x, y))
            if tie_corrected:
                expected -= _tie_constant(stratum, matched=baselines == "matched")
            assert replicate == pytest.approx(expected, rel=1e-9, abs=1e-12)


#: The event set the enumeration resamples: 6⁶ = 46,656 resamples, every one.
N_ENUMERATED = 6


def _every_resample(monkeypatch: pytest.MonkeyPatch) -> int:
    """Feed :func:`st.paired_bootstrap` every resample of the event set in place of its draws."""
    import itertools

    every = np.asarray(
        [
            np.bincount(idx, minlength=N_ENUMERATED)
            for idx in itertools.product(range(N_ENUMERATED), repeat=N_ENUMERATED)
        ],
        dtype=np.float64,
    )

    def counts(n_events: int, n_boot: int, seed: int) -> F64:
        assert (n_events, n_boot) == (N_ENUMERATED, every.shape[0])
        return every

    monkeypatch.setattr(st, "bootstrap_counts", counts)
    return int(every.shape[0])


def _clustered(events: list[int], per_event: dict[int, int], seed: int) -> st.StratumContrast:
    """A stratum whose rows share a component by event: each event's baselines share one (an
    intra-class correlation of 0.5), and the event's own row carries it too, so the event arm, the
    baseline arm's clusters and the cross term each move the bootstrap."""
    rng = np.random.default_rng(seed)
    shared = rng.standard_normal((N_ENUMERATED, DIM))
    owners = [e for e in events for _ in range(per_event[e])]
    return st.StratumContrast(
        name="s",
        event_ids=tuple(events),
        baseline_event_ids=tuple(owners),
        events=rng.standard_normal((len(events), DIM)) + 0.5 + 0.8 * shared[events],
        baselines=np.asarray(
            [rng.standard_normal(DIM) * np.sqrt(0.5) + np.sqrt(0.5) * shared[e] for e in owners]
        ),
    )


def _bootstrap_means(
    stratum: st.StratumContrast, baselines: st.BaselineResampling, n_boot: int
) -> tuple[float, float, float]:
    """The stratum's MMD², and its replicates' means over every resample, uncorrected and
    corrected; a resample leaving an arm with fewer than two rows has no replicate, and is left
    out of both."""
    raw, corrected = (
        st.paired_bootstrap(
            [stratum],
            list(range(N_ENUMERATED)),
            depth=DEPTH,
            c_phi=C,
            n_boot=n_boot,
            seed=0,
            baselines=baselines,
            tie_corrected=tie,
        )["s"]
        for tie in (False, True)
    )
    finite = np.isfinite(raw)
    assert np.array_equal(finite, np.isfinite(corrected))
    observed = st.stratum_mmd2(stratum, depth=DEPTH, c_phi=C)
    assert observed is not None
    return observed, float(raw[finite].mean()), float(corrected[finite].mean())


class TestTheTieCorrectionByEnumeration:
    """Efron's bias correction removes the shift resampling adds, exactly where the arm sizes are
    fixed (round 1's conformance F1, round 8's F2; amendment 2026-12-08, thirteenth entry)."""

    def test_the_matched_reading_is_exact_where_every_event_carries_its_baselines(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every event of the set in the stratum with three baselines each: a replicate's arm sizes
        are fixed, and the corrected replicates' mean is the stratum's MMD² to rounding. The
        fixture is not saturated: the cross term alone is over a tenth of the shift, so a
        correction that left it out, or read the baselines as independent rows, would miss."""
        n_boot = _every_resample(monkeypatch)
        events = list(range(N_ENUMERATED))
        stratum = _clustered(events, dict.fromkeys(events, 3), seed=7)
        observed, raw, corrected = _bootstrap_means(stratum, "matched", n_boot)
        shift = raw - observed
        assert shift > 0.1
        x = phi_weight(stratum.events, c=C, depth=DEPTH)
        y = phi_weight(stratum.baselines, c=C, depth=DEPTH)
        sums = y.reshape(N_ENUMERATED, 3, DIM).sum(axis=1)
        cross = 2.0 * float(((x - x.mean(axis=0)) * (sums - sums.mean(axis=0))).sum()) / (6 * 18)
        assert abs(cross) > 0.1 * shift
        assert corrected == pytest.approx(observed, rel=1e-10, abs=1e-12)
        assert shift == pytest.approx(_tie_constant(stratum, matched=True), rel=1e-10)

    def test_the_fixed_reading_is_exact_on_a_stratum_of_part_of_the_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """With the baselines fixed, only the event arm moves; given how many of its four events a
        resample draws, they are drawn uniformly, so the constant is exact over the resamples that
        draw two or more. The per-replicate correction this replaced left 0.43 of the shift here
        (measured by the same enumeration, 2026-12-09)."""
        n_boot = _every_resample(monkeypatch)
        stratum = _clustered([0, 1, 2, 3], dict.fromkeys(range(4), 2), seed=5)
        observed, raw, corrected = _bootstrap_means(stratum, "fixed", n_boot)
        assert raw - observed > 0.1
        assert corrected == pytest.approx(observed, rel=1e-10, abs=1e-12)

    @pytest.mark.parametrize(
        ("events", "per_event", "measured"),
        [
            (list(range(6)), {e: 2 + e % 2 for e in range(6)}, -0.0097),
            ([0, 1, 2, 3], dict.fromkeys(range(4), 2), -0.0505),
        ],
    )
    def test_where_the_arm_sizes_vary_the_residual_is_the_one_measured(
        self,
        monkeypatch: pytest.MonkeyPatch,
        events: list[int],
        per_event: dict[int, int],
        measured: float,
    ) -> None:
        """Unequal baseline counts, or a stratum of part of the set: a replicate's arm sizes are
        random, its terms ratios, and no constant is exact. A change-detector, labelled as one
        (``docs/testing_instructions.md`` §5): the residual's share of the shift, measured
        2026-12-09 by this enumeration, at six events where second-order terms are largest; the
        per-replicate form this replaced left −0.110 and −0.087 of it on the same resamples. At a
        stratum's real size the residual is smaller still (round 8's conformance harness, re-run
        2026-12-09: within 0.008 of the shift at 30 to 300 events of 465 with an intra-class
        correlation of 0.3, against 0.20 to 0.24 under the per-replicate form)."""
        n_boot = _every_resample(monkeypatch)
        seed = 7 if len(events) == N_ENUMERATED else 5
        stratum = _clustered(events, per_event, seed=seed)
        observed, raw, corrected = _bootstrap_means(stratum, "matched", n_boot)
        assert (corrected - observed) / (raw - observed) == pytest.approx(measured, abs=0.002)


def test_one_resample_serves_every_stratum_and_follows_the_seed() -> None:
    counts = st.bootstrap_counts(40, 300, seed=3)
    assert counts.shape == (300, 40) and np.all(counts.sum(axis=1) == 40)
    assert counts.mean() == 1.0 and counts.max() > 1 and counts.min() == 0
    assert np.array_equal(counts, st.bootstrap_counts(40, 300, seed=3))
    assert not np.array_equal(counts, st.bootstrap_counts(40, 300, seed=4))
    # Two strata holding the same rows read the same replicates: the resample is shared.
    rng = np.random.default_rng(2)
    one = _stratum(rng, "one", list(range(40)))
    two = replace(one, name="two")
    got = st.paired_bootstrap([one, two], list(range(40)), depth=DEPTH, c_phi=C, n_boot=50, seed=5)
    assert np.array_equal(got["one"], got["two"])


def test_a_stratum_s_statistic_is_production_s_on_its_weighted_features() -> None:
    rng = np.random.default_rng(3)
    stratum = _stratum(rng, "s", list(range(9)), shift=0.3)
    expected = linear_mmd_squared(
        phi_weight(stratum.events, c=C, depth=DEPTH),
        phi_weight(stratum.baselines, c=C, depth=DEPTH),
    )
    assert st.stratum_mmd2(stratum, depth=DEPTH, c_phi=C) == pytest.approx(float(expected))
    lone = _stratum(rng, "lone", [1])
    assert st.stratum_mmd2(lone, depth=DEPTH, c_phi=C) is None


def test_a_stratum_s_term_scale_bounds_each_term_of_its_statistic() -> None:
    """Round 8, R4. Oracle: each arm's mean squared norm of its φ-weighted rows, summed row by row,
    and the estimator's three terms summed pair by pair; the scale is the larger mean, and no term
    exceeds it (``|⟨x, y⟩| ≤ (‖x‖² + ‖y‖²) / 2``). Each arm is made the larger once."""
    rng = np.random.default_rng(11)
    for spread, larger in (((1.0, 3.0), 1), ((3.0, 1.0), 0)):
        owners = tuple(e for e in range(5) for _ in range(3))
        stratum = st.StratumContrast(
            name="s",
            event_ids=tuple(range(5)),
            baseline_event_ids=owners,
            events=spread[0] * rng.standard_normal((5, DIM)) + 0.4,
            baselines=spread[1] * rng.standard_normal((15, DIM)),
        )
        x = phi_weight(stratum.events, c=C, depth=DEPTH)
        y = phi_weight(stratum.baselines, c=C, depth=DEPTH)
        means = [sum(float(r @ r) for r in rows) / len(rows) for rows in (x, y)]
        assert means.index(max(means)) == larger
        scale = st.stratum_term_scale(stratum, depth=DEPTH, c_phi=C)
        assert scale == pytest.approx(max(means), rel=1e-12)
        n, m = len(x), len(y)
        terms = (
            sum(float(x[i] @ x[j]) for i in range(n) for j in range(n) if i != j) / (n * (n - 1)),
            sum(float(y[i] @ y[j]) for i in range(m) for j in range(m) if i != j) / (m * (m - 1)),
            sum(float(x[i] @ y[j]) for i in range(n) for j in range(m)) / (n * m),
        )
        assert all(abs(t) <= scale for t in terms)


def test_rows_that_do_not_fit_the_event_set_are_refused() -> None:
    rng = np.random.default_rng(4)
    good = _stratum(rng, "good", [1, 2, 3])
    kwargs = {"depth": DEPTH, "c_phi": C, "n_boot": 5, "seed": 1}
    with pytest.raises(ValueError):
        st.paired_bootstrap([good], [1, 2, 2, 3], **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        st.paired_bootstrap([good], [1, 2], **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        st.paired_bootstrap([good, good], [1, 2, 3], **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        st.paired_bootstrap([replace(good, event_ids=(1, 1, 3))], [1, 2, 3], **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        st.paired_bootstrap([replace(good, event_ids=(1, 2))], [1, 2, 3], **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        st.paired_bootstrap([good], [1, 2, 3], depth=DEPTH, c_phi=C, n_boot=0, seed=1)
    with pytest.raises(ValueError):
        st.paired_bootstrap(
            [good],
            [1, 2, 3],
            depth=DEPTH,
            c_phi=C,
            n_boot=5,
            seed=1,
            baselines="both",  # type: ignore[arg-type]
        )


def _pair(status: str) -> st.PairDifference:
    return st.PairDifference("a", "b", 0.0, None, None, status)


def test_the_verdict_follows_section_6_9_1_s_three_clauses() -> None:
    assert st.decide([_pair("not_supported")] * 3) == "not_supported"
    # One powered pair whose interval excludes zero is enough, whatever the others read.
    assert (
        st.decide([_pair("consistent"), _pair("underpowered"), _pair("not_supported")])
        == "consistent"
    )
    # A stratum under the minimum, and no powered pair excluding zero.
    assert st.decide([_pair("not_supported"), _pair("underpowered")]) == "underpowered"
    assert st.decide([]) == "underpowered"
    assert (st.MIN_EVENTS, st.N_BOOT, st.CI_PERCENTILES) == (30, 5_000, (2.5, 97.5))


def test_a_stratum_carrying_a_large_effect_reads_consistent_and_strata_carrying_none_do_not() -> (
    None
):
    rng = np.random.default_rng(5)
    events = list(range(90))
    quiet = [_stratum(rng, name, events[i::3]) for i, name in enumerate("abc")]
    kwargs = {"control_id": "§6.9.3", "depth": DEPTH, "c_phi": C, "seed": 7, "n_boot": 400}
    null = st.run_stratified_test(quiet, events, **kwargs)  # type: ignore[arg-type]
    assert null.verdict == "not_supported" and null.rejected is False
    assert all(p.interval is not None and p.interval[0] < 0.0 < p.interval[1] for p in null.pairs)
    loud = [quiet[0], quiet[1], _stratum(rng, "c", events[2::3], shift=1.0)]
    got = st.run_stratified_test(loud, events, **kwargs)  # type: ignore[arg-type]
    assert got.verdict == "consistent" and got.rejected is True
    by_pair = {(p.first, p.second): p for p in got.pairs}
    assert by_pair["a", "b"].status == "not_supported"
    for pair in (by_pair["a", "c"], by_pair["b", "c"]):
        assert pair.status == "consistent" and pair.interval is not None and pair.interval[1] < 0.0
        assert pair.delta == pytest.approx(got.mmd2[pair.first] - got.mmd2["c"])  # type: ignore[operator]
    assert got.contributing_events == {"a": 30, "b": 30, "c": 30}
    # Each stratum's own interval is read from the same resamples: the loud one's is above zero.
    low, high = got.mmd2_interval["c"]  # type: ignore[misc]
    assert 0.0 < low < got.mmd2["c"] < high  # type: ignore[operator]
    assert got.mmd2_interval["a"][0] < 0.0 < got.mmd2_interval["a"][1]  # type: ignore[index]
    assert (got.control_id, got.n_boot, got.min_events) == ("§6.9.3", 400, 30)


def test_an_interval_with_an_endpoint_at_zero_contains_it_and_reads_not_supported() -> None:
    """§6.9.1's rule (shared by §6.9.3): a pair is ``consistent`` where its interval *excludes*
    zero, and an endpoint at zero does not. The degenerate input that reaches the boundary exactly
    is tied replicates: two families at the same events whose eggs all report the expected value
    every second. Each window's z-series is then zero, so its §5.1 lift is the same time-only
    path and every row of both strata is one vector (production's own feature of such a window,
    not zero: the lift's time channels move). Oracle: the two strata then hold the same sums on
    every resample, so their replicates are equal float for float, every difference is exactly 0
    and the interval is (0.0, 0.0), holding zero at both ends (end mutation campaign,
    ``stratified.py:616``, both clauses)."""
    flat = Window(
        t_start=datetime(2005, 1, 1, tzinfo=UTC),
        duration_seconds=60,
        egg_ids=(1, 2, 3),
        trial_sums=np.full((60, 3), 100.0, dtype=np.float32),
        valid_mask=np.ones((60, 3), dtype=bool),
    )
    # At a locked depth (§6.1), which the feature refuses to leave: 4 + 16 + 64 + 256 coordinates.
    row = window_feature(flat, tau=3, depth=4)
    assert row.shape == (340,) and np.any(row != 0.0)
    events = list(range(30))
    alike = [
        st.StratumContrast(
            name=name,
            event_ids=tuple(events),
            baseline_event_ids=tuple(e for e in events for _ in range(2)),
            events=np.tile(row, (30, 1)),
            baselines=np.tile(row, (60, 1)),
        )
        for name in ("a", "b")
    ]
    got = st.run_stratified_test(
        alike, events, control_id="§6.9.1", depth=4, c_phi=C, seed=1, n_boot=50
    )
    assert got.contributing_events == {"a": 30, "b": 30} and got.unreadable == {}
    (pair,) = got.pairs
    assert (pair.delta, pair.interval) == (0.0, (0.0, 0.0))
    assert (pair.excludes_zero, pair.status) == (False, "not_supported")
    assert (got.verdict, got.rejected) == ("not_supported", False)


def test_a_stratum_under_the_minimum_has_no_interval_and_makes_the_test_underpowered() -> None:
    rng = np.random.default_rng(6)
    events = list(range(100))
    strata = [
        _stratum(rng, "a", events[:40]),
        _stratum(rng, "b", events[40:80]),
        _stratum(rng, "thin", events[80:], shift=3.0),
    ]
    got = st.run_stratified_test(
        strata, events, control_id="§6.9.1", depth=DEPTH, c_phi=C, seed=1, n_boot=300
    )
    by_pair = {(p.first, p.second): p for p in got.pairs}
    # Twenty events are under the thirty §6.9.1 asks: the pair is descriptive whatever it shows.
    for key in (("a", "thin"), ("b", "thin")):
        assert by_pair[key].status == "underpowered"
        assert by_pair[key].interval is None and by_pair[key].excludes_zero is None
        assert by_pair[key].delta is not None and by_pair[key].delta < -1.0  # type: ignore[operator]
    assert by_pair["a", "b"].status == "not_supported"
    assert got.verdict == "underpowered" and got.rejected is False
    assert got.mmd2_interval["thin"] is None and got.mmd2_interval["a"] is not None
    # The minimum is a parameter §9.4 may raise: at twenty the thin stratum is read.
    lower = st.run_stratified_test(
        strata, events, control_id="§6.9.1", depth=DEPTH, c_phi=C, seed=1, n_boot=300, min_events=20
    )
    assert lower.verdict == "consistent"


def _unbiased(stratum: st.StratumContrast) -> float:
    """Production's unbiased linear MMD² on a stratum's φ-weighted rows, taken apart from it."""
    return float(
        linear_mmd_squared(
            phi_weight(stratum.events, c=C, depth=DEPTH),
            phi_weight(stratum.baselines, c=C, depth=DEPTH),
        )
    )


class TestAStratumWhoseBootstrapCannotBeRead:
    """Amendment 2026-12-08, twenty-third entry: a stratum at the minimum whose paired bootstrap
    cannot be read, a resample leaving it an arm of fewer than two rows, is read as one under the
    minimum, per pair, as the minimum reads (the owner's confirmation of 2026-12-09, question 10).
    Until 2026-12-10 the pair's difference raised, and the battery run stopped with no record.

    Oracles: the short resamples counted by hand on production's draws (:func:`st.bootstrap_counts`)
    from each arm's rows, laid out by the stratum's owners; each Δ from production's unbiased
    estimator on the φ-weighted rows, taken apart; the reading under the minimum as
    :func:`test_a_stratum_under_the_minimum_has_no_interval_and_makes_the_test_underpowered` pins
    it. Driven through :func:`st.run_stratified_test`, the entry the central reading takes."""

    def test_two_event_strata_at_a_minimum_of_two_are_read_under_it_and_nothing_is_refused(
        self,
    ) -> None:
        # Two events a stratum at a minimum of two: some resample draws one of them once or not
        # at all, where the estimator divides by n (n − 1) = 0. Each event brings three
        # baselines, so only the event arm runs short.
        rng = np.random.default_rng(11)
        strata = [_stratum(rng, "a", [1, 2]), _stratum(rng, "b", [3, 4])]
        counts = st.bootstrap_counts(4, 200, 1)
        short = {
            "a": int(np.count_nonzero(counts[:, :2].sum(axis=1) < 2)),
            "b": int(np.count_nonzero(counts[:, 2:].sum(axis=1) < 2)),
        }
        assert 0 < short["a"] < 200 and 0 < short["b"] < 200
        kwargs: dict[str, Any] = {
            "control_id": "x",
            "depth": DEPTH,
            "c_phi": C,
            "seed": 1,
            "n_boot": 200,
            "min_events": 2,
        }
        got = st.run_stratified_test(strata, [1, 2, 3, 4], **kwargs)
        assert got.contributing_events == {"a": 2, "b": 2}
        assert got.unreadable == short
        (pair,) = got.pairs
        assert (pair.status, pair.interval, pair.excludes_zero) == ("underpowered", None, None)
        assert pair.delta == pytest.approx(_unbiased(strata[0]) - _unbiased(strata[1]), rel=1e-12)
        assert got.mmd2_interval == {"a": None, "b": None}
        assert (got.verdict, got.rejected) == ("underpowered", False)
        # A stratum already under the minimum is under it, not unreadable: only "a" is named.
        lone = st.run_stratified_test(
            [strata[0], _stratum(rng, "thin", [3])], [1, 2, 3, 4], **kwargs
        )
        assert lone.unreadable == {"a": short["a"]}
        assert lone.verdict == "underpowered" and lone.mmd2_interval == {"a": None, "thin": None}
        # The replicates the rule reads as unreadable are exactly the short ones.
        replicates = st.paired_bootstrap(
            strata, [1, 2, 3, 4], depth=DEPTH, c_phi=C, n_boot=200, seed=1
        )
        assert not np.isfinite(replicates["a"][counts[:, :2].sum(axis=1) < 2]).any()
        assert np.isfinite(replicates["a"][counts[:, :2].sum(axis=1) >= 2]).all()

    def test_a_family_whose_baselines_sit_in_two_events_is_read_under_the_minimum_where_they_follow(
        self,
    ) -> None:
        """R8 I3's case: forty contributing events, its family-qualified baselines in two of them.
        Where the baselines follow their events, a resample drawing neither leaves the baseline
        arm empty; held fixed, all six are in every replicate, and that bootstrap is read."""
        rng = np.random.default_rng(12)
        events = list(range(40))
        a, b = _stratum(rng, "a", events), _stratum(rng, "b", events)
        thin = st.StratumContrast(
            name="thin",
            event_ids=tuple(events),
            baseline_event_ids=(0, 0, 0, 1, 1, 1),
            events=rng.standard_normal((40, DIM)),
            baselines=rng.standard_normal((6, DIM)),
        )
        kwargs: dict[str, Any] = {
            "control_id": "§6.9.1",
            "depth": DEPTH,
            "c_phi": C,
            "seed": 4,
            "n_boot": 300,
            "min_events": 30,
        }
        got = st.run_stratified_test([a, b, thin], events, **kwargs)
        counts = st.bootstrap_counts(40, 300, 4)
        # Every resample draws forty of thin's event rows; its baseline arm holds three rows a
        # draw of event 0 or 1, so it is short only where neither is drawn.
        short = int(np.count_nonzero(counts[:, :2].sum(axis=1) == 0))
        assert 0 < short < 300
        assert got.unreadable == {"thin": short}
        by_pair = {(p.first, p.second): p for p in got.pairs}
        for first in ("a", "b"):
            pair = by_pair[first, "thin"]
            assert (pair.status, pair.interval, pair.excludes_zero) == ("underpowered", None, None)
            want = _unbiased(a if first == "a" else b) - _unbiased(thin)
            assert pair.delta == pytest.approx(want, rel=1e-12)
        # The pair of two readable strata is read: one stratum's bootstrap does not stop the test.
        assert by_pair["a", "b"].interval is not None
        assert by_pair["a", "b"].status == "not_supported"
        assert got.verdict == "underpowered"
        assert got.mmd2_interval["thin"] is None and got.mmd2_interval["a"] is not None
        fixed = st.run_stratified_test([a, b, thin], events, baselines="fixed", **kwargs)
        assert fixed.unreadable == {}
        assert fixed.mmd2_interval["thin"] is not None
        assert all(p.status != "underpowered" for p in fixed.pairs)

    def test_one_short_resample_is_enough_to_read_a_stratum_under_the_minimum(self) -> None:
        """The amendment's "any" resample, at its floor: one short resample in twenty. The seed is
        chosen so that exactly one of production's resamples draws neither of the two events
        holding thin's baselines, which the test counts by hand on those draws; the reading is
        then the same as for many (the test above): thin is named with its count of one and each
        pair it is in is ``underpowered``. A rule that needed two short resamples would read thin
        and, its one short replicate not finite, refuse the whole test (end mutation campaign,
        ``stratified.py:586``)."""
        rng = np.random.default_rng(12)
        events = list(range(40))
        a, b = _stratum(rng, "a", events), _stratum(rng, "b", events)
        thin = st.StratumContrast(
            name="thin",
            event_ids=tuple(events),
            baseline_event_ids=(0, 0, 0, 1, 1, 1),
            events=rng.standard_normal((40, DIM)),
            baselines=rng.standard_normal((6, DIM)),
        )
        counts = st.bootstrap_counts(40, 20, 5)
        assert int(np.count_nonzero(counts[:, :2].sum(axis=1) == 0)) == 1
        got = st.run_stratified_test(
            [a, b, thin], events, control_id="§6.9.1", depth=DEPTH, c_phi=C, seed=5, n_boot=20
        )
        assert got.unreadable == {"thin": 1}
        by_pair = {(p.first, p.second): p for p in got.pairs}
        for first in ("a", "b"):
            pair = by_pair[first, "thin"]
            assert (pair.status, pair.interval, pair.excludes_zero) == ("underpowered", None, None)
        assert by_pair["a", "b"].interval is not None
        assert got.mmd2_interval["thin"] is None and got.verdict == "underpowered"

    def test_a_replicate_not_finite_for_another_reason_is_refused_and_not_read_as_unreadable(
        self,
    ) -> None:
        """A NaN in a feature row makes most replicates NaN with every arm at forty rows: not the
        case the amendment reads, so the test refuses it (ValueError) rather than reading the
        stratum as under the minimum. The same strata without the NaN are read, so the refusal is
        the NaN's."""
        rng = np.random.default_rng(13)
        events = list(range(40))
        a, b = _stratum(rng, "a", events), _stratum(rng, "b", events)
        broken = replace(b, events=b.events.copy())
        broken.events[5, 0] = np.nan
        kwargs: dict[str, Any] = {
            "control_id": "x",
            "depth": DEPTH,
            "c_phi": C,
            "seed": 1,
            "n_boot": 200,
        }
        with pytest.raises(ValueError):
            st.run_stratified_test([a, broken], events, **kwargs)
        clean = st.run_stratified_test([a, b], events, **kwargs)
        assert clean.unreadable == {} and clean.pairs[0].interval is not None


class TestAnObservedStatisticThatIsNoNumber:
    """The verdict reads each pair's interval, which comes from the replicates alone, so a stratum
    whose observed MMD² is NaN read ``consistent``, or any other verdict, beside a Δ of NaN until
    2026-12-15. A statistic that does not exist is ``None``, which only a stratum that is not read
    can have."""

    def _compose(
        self, observed: dict[str, float | None], *, contributing: int = 40
    ) -> st.StratifiedResult:
        rng = np.random.default_rng(1215)
        return st.compose_stratified(
            ["a", "b"],
            {"a": contributing, "b": 40},
            observed,
            {"a": 1.0 + 0.01 * rng.standard_normal(200), "b": 0.01 * rng.standard_normal(200)},
            short_resamples={"a": 0, "b": 0},
            control_id="§6.9.1",
            min_events=30,
            n_boot=200,
            depth=DEPTH,
            c_phi=C,
            baselines="matched",
            tie_corrected=False,
            resampled="events",
        )

    @pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf, None])
    def test_a_stratum_that_is_read_needs_a_finite_one(self, bad: float | None) -> None:
        assert self._compose({"a": 1.0, "b": 0.0}).verdict == "consistent"
        with pytest.raises(ValueError):
            self._compose({"a": bad, "b": 0.0})
        with pytest.raises(ValueError):
            self._compose({"a": 1.0, "b": bad})

    def test_a_stratum_under_the_minimum_may_have_none_but_not_a_nan(self) -> None:
        got = self._compose({"a": None, "b": 0.0}, contributing=1)
        assert (got.verdict, got.pairs[0].delta) == ("underpowered", None)
        with pytest.raises(ValueError):
            self._compose({"a": np.nan, "b": 0.0}, contributing=1)

    def test_the_test_itself_refuses_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Through :func:`st.run_stratified_test`, which hands each stratum's statistic over."""
        rng = np.random.default_rng(14)
        events = list(range(40))
        strata = [_stratum(rng, "a", events), _stratum(rng, "b", events)]

        def run() -> st.StratifiedResult:
            return st.run_stratified_test(
                strata, events, control_id="x", depth=DEPTH, c_phi=C, seed=1, n_boot=50
            )

        assert run().pairs[0].delta is not None
        monkeypatch.setattr(st, "stratum_mmd2", lambda *_a, **_k: float("nan"))
        with pytest.raises(ValueError):
            run()


def test_the_reading_of_the_bootstrap_is_recorded_with_the_result() -> None:
    rng = np.random.default_rng(8)
    events = list(range(64))
    strata = [_stratum(rng, "a", events[:32]), _stratum(rng, "b", events[32:])]
    kwargs = {"control_id": "x", "depth": DEPTH, "c_phi": C, "seed": 2, "n_boot": 200}
    written = st.run_stratified_test(strata, events, **kwargs)  # type: ignore[arg-type]
    other = st.run_stratified_test(strata, events, baselines="fixed", tie_corrected=True, **kwargs)  # type: ignore[arg-type]
    assert (written.baselines, written.tie_corrected) == ("matched", False)
    assert (other.baselines, other.tie_corrected) == ("fixed", True)
    assert written.pairs[0].interval != other.pairs[0].interval
    assert written.pairs[0].delta == other.pairs[0].delta
