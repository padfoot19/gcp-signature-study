"""§6.9.1's and §6.9.3's shared statistic: Test A by stratum and the paired bootstrap over events.

Oracles, by part:

- **A replicate**: the resampled rows laid out one by one, duplicates and all, and production's
  unbiased linear MMD² taken on them; the tie correction from §6.9.5's sentence, the resampled
  rows' covariance trace over their number, typed here.
- **The resample**: counts that sum to the event set's size, and one resample for every stratum.
- **The verdict**: §6.9.1's three clauses worked by hand on hand-built pairs.
- **The reading**: constructions whose answer is known, a stratum carrying a large effect and
  strata carrying none.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.alternatives import stratified as st
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.paths.features import phi_weight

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


def _trace_over_n(rows: F64) -> float:
    """§6.9.5's tie term: the trace of the rows' covariance, over their number."""
    centred = rows - rows.mean(axis=0)
    return float((centred**2).sum() / rows.shape[0] / rows.shape[0])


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
                expected -= _trace_over_n(x)
                if baselines == "matched":
                    expected -= _trace_over_n(y)
            assert replicate == pytest.approx(expected, rel=1e-9, abs=1e-12)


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


def test_a_resample_that_leaves_a_read_stratum_an_arm_of_one_row_is_refused() -> None:
    # Two events a stratum, read at a minimum of two: some resample draws one of them once or
    # not at all, where the estimator divides by n (n − 1) = 0.
    rng = np.random.default_rng(11)
    strata = [_stratum(rng, "a", [1, 2]), _stratum(rng, "b", [3, 4])]
    counts = st.bootstrap_counts(4, 200, 1)
    assert (counts[:, :2].sum(axis=1) < 2).any()
    with pytest.raises(ValueError):
        st.run_stratified_test(
            strata,
            [1, 2, 3, 4],
            control_id="x",
            depth=DEPTH,
            c_phi=C,
            seed=1,
            n_boot=200,
            min_events=2,
        )
    # Beside a stratum under the minimum no pair is read, so nothing is refused; the stratum's own
    # interval is withheld all the same.
    lone = st.run_stratified_test(
        [strata[0], _stratum(rng, "thin", [3])],
        [1, 2, 3, 4],
        control_id="x",
        depth=DEPTH,
        c_phi=C,
        seed=1,
        n_boot=200,
        min_events=2,
    )
    assert lone.verdict == "underpowered" and lone.mmd2_interval == {"a": None, "thin": None}
    replicates = st.paired_bootstrap(strata, [1, 2, 3, 4], depth=DEPTH, c_phi=C, n_boot=200, seed=1)
    assert not np.isfinite(replicates["a"][counts[:, :2].sum(axis=1) < 2]).any()
    assert np.isfinite(replicates["a"][counts[:, :2].sum(axis=1) >= 2]).all()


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
