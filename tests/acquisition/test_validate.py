"""Tests for ``gcpsig.acquisition.validate``.

The recipe implementations are pure functions on numpy arrays; unit tests
exercise them directly against hand-computed values. The full
``reproduce_stouffer_z`` integration tests are committed under
``@pytest.mark.integration`` and ``@pytest.mark.xfail`` because the GCP
archive is currently under repair (no parquet to reproduce against —
``docs/phase1_diagnostics.md``).
"""

from __future__ import annotations

import inspect
import itertools
import math
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from scipy import stats
from scipy.special import ndtri_exp

from gcpsig.acquisition import (
    EventRecord,
    EventRegistry,
    RecipeKind,
    StoufferReport,
    chi2_to_equivalent_chi2_600,
    composite_z,
    evaluate_event,
    load_event_registry,
    load_published_correspondence,
    load_published_results,
    reproduce_published_result,
    reproduce_stouffer_z,
    reproduction_report,
    route_recipe,
)
from gcpsig.acquisition._gcp_format import (
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.days_not_held import load_days_not_held
from gcpsig.acquisition.registry import ParseError
from gcpsig.acquisition.reproduction import DEFAULT_CORRESPONDENCE_PATH
from gcpsig.acquisition.validate import (
    COMPOSITE_DF_PER_EVENT,
    LOG_P_FLOOR,
    PHASE1_REPRODUCTION_TOLERANCE,
    PHASE1_TARGET_Z,
    RECIPE_2_BLOCK_SECONDS,
    SPEC_CUTOFF_WAYPOINT_TOLERANCE,
    SPEC_CUTOFF_WAYPOINT_Z,
    THEORETICAL_MEAN,
    THEORETICAL_STD,
    _load_window_array,
    _recipe_1_chi2,
    _recipe_2_chi2,
    _recipe_2_chi2_both,
)

#: How far one event's raw χ², converted to 600 df and composed, may come back from the Z its p
#: was built from (``docs/phase1_diagnostics.md`` 2026-12-07: 1.0e-13 at worst on the grid, where
#: it was off by up to 0.08 before round 11's C2 was fixed); ten times the measured worst.
CHAIN_TOLERANCE = 1e-12

# ---------------------------------------------------------------------------
# Hand-computed Recipe #1 chi² on a tiny known-input array
# ---------------------------------------------------------------------------


def _z(trial: float) -> float:
    return (trial - THEORETICAL_MEAN) / THEORETICAL_STD


def test_recipe_1_chi2_hand_computed_two_eggs_ten_seconds() -> None:
    """Recipe #1 chi² matches a closed-form computation on a hand-crafted array.

    Construction: 10 seconds × 2 eggs. All trials present, no NaN.
    Per-second Stouffer Z = (z₁ + z₂) / sqrt(2). chi² = sum Z².
    """
    rows: list[list[float]] = []
    expected_z_sec: list[float] = []
    for i in range(10):
        a = 100.0 + (i + 1)  # diverges from the mean so chi² isn't trivially zero
        b = 100.0 - 0.5 * (i + 1)
        rows.append([a, b])
        expected_z_sec.append((_z(a) + _z(b)) / math.sqrt(2.0))
    arr = np.array(rows, dtype=np.float64)

    chi2, df = _recipe_1_chi2(arr)
    expected_chi2 = sum(z * z for z in expected_z_sec)

    assert df == 10
    assert chi2 == pytest.approx(expected_chi2, rel=1e-12)


def test_recipe_1_chi2_drops_seconds_with_no_valid_eggs() -> None:
    """Seconds where every egg is NaN contribute neither to chi² nor df."""
    arr = np.array(
        [
            [105.0, 95.0],
            [np.nan, np.nan],  # all-NaN second — must be skipped
            [100.0, np.nan],
            [110.0, 90.0],
        ],
        dtype=np.float64,
    )
    chi2, df = _recipe_1_chi2(arr)
    # Manually compute on the three live seconds.
    z1 = (_z(105.0) + _z(95.0)) / math.sqrt(2.0)
    # Second 2 has only egg 0 reporting -> Stouffer Z over N=1 -> z(100.0)/sqrt(1) = 0.
    z3 = (_z(100.0) + 0.0) / math.sqrt(1.0)  # z(100) is exactly 0
    z4 = (_z(110.0) + _z(90.0)) / math.sqrt(2.0)
    expected = z1 * z1 + z3 * z3 + z4 * z4

    assert df == 3
    assert chi2 == pytest.approx(expected, rel=1e-12)


def test_recipe_1_chi2_zero_under_perfect_null() -> None:
    """Trial sums all equal to the theoretical mean produce chi² = 0."""
    arr = np.full((50, 4), THEORETICAL_MEAN, dtype=np.float64)
    chi2, df = _recipe_1_chi2(arr)
    assert chi2 == pytest.approx(0.0)
    assert df == 50


# ---------------------------------------------------------------------------
# Recipe #1.5 — sign invariance (chi² unchanged under per-window sign flip)
# ---------------------------------------------------------------------------


def test_recipe_1_5_uniform_negative_sign_gives_identical_chi2() -> None:
    """All-negative sign flip doesn't change chi² because Z² = (-Z)²."""
    rng = np.random.default_rng(42)
    arr = 100.0 + 10.0 * rng.standard_normal((100, 5))
    chi2_pos, df_pos = _recipe_1_chi2(arr)
    sign_neg = -np.ones(arr.shape[0], dtype=np.float64)
    chi2_neg, df_neg = _recipe_1_chi2(arr, sign_per_second=sign_neg)
    assert df_pos == df_neg
    assert chi2_pos == pytest.approx(chi2_neg, rel=1e-12)


def test_recipe_1_5_mixed_per_window_signs_give_identical_chi2() -> None:
    """Mixed-sign predictions across two concatenated windows: chi² is invariant.

    Recipe step 6 sums Z² over seconds; uniform per-window sign flips
    leave each second's Z² unchanged. The implementation honours the
    sign array but the test verifies the documented invariant.
    """
    rng = np.random.default_rng(7)
    window_a = 100.0 + 10.0 * rng.standard_normal((30, 4))
    window_b = 100.0 + 10.0 * rng.standard_normal((30, 4))
    arr = np.concatenate([window_a, window_b], axis=0)
    sign = np.concatenate([np.ones(30), -np.ones(30)]).astype(np.float64)
    chi2_no_flip, _ = _recipe_1_chi2(arr)
    chi2_with_flip, _ = _recipe_1_chi2(arr, sign_per_second=sign)
    assert chi2_no_flip == pytest.approx(chi2_with_flip, rel=1e-12)


# ---------------------------------------------------------------------------
# Multi-window concatenation under Recipe #1
# ---------------------------------------------------------------------------


def test_recipe_1_concatenation_matches_per_window_then_concat() -> None:
    """Concatenating per-window arrays first, then applying Recipe #1, agrees
    with the alternative of summing per-second Z² across windows.

    This is the algebraic identity behind recipe step 2 ("If more than
    one time period is specified, concatenate for each reg.").
    """
    rng = np.random.default_rng(3)
    w1 = 100.0 + 10.0 * rng.standard_normal((20, 3))
    w2 = 100.0 + 10.0 * rng.standard_normal((40, 3))
    w3 = 100.0 + 10.0 * rng.standard_normal((10, 3))
    chi2_w1, df1 = _recipe_1_chi2(w1)
    chi2_w2, df2 = _recipe_1_chi2(w2)
    chi2_w3, df3 = _recipe_1_chi2(w3)
    chi2_concat, df_concat = _recipe_1_chi2(np.concatenate([w1, w2, w3], axis=0))
    assert df_concat == df1 + df2 + df3
    assert chi2_concat == pytest.approx(chi2_w1 + chi2_w2 + chi2_w3, rel=1e-12)


# ---------------------------------------------------------------------------
# Recipe #2 — 15-minute block aggregation
# ---------------------------------------------------------------------------


def test_recipe_2_chi2_two_blocks_three_eggs_hand_computed() -> None:
    """Recipe #2 chi² on 1800 seconds × 3 eggs = 2 blocks × 3 eggs (df = 6).

    The data is contrived so each (block, egg) cell sums to a value we
    can compute by hand: every trial in block ``b``, egg ``e`` is
    100 + (b * 3 + e + 1).
    """
    n_seconds = 2 * RECIPE_2_BLOCK_SECONDS
    n_eggs = 3
    arr = np.zeros((n_seconds, n_eggs), dtype=np.float64)
    for b in range(2):
        offset = b * RECIPE_2_BLOCK_SECONDS
        for e in range(n_eggs):
            arr[offset : offset + RECIPE_2_BLOCK_SECONDS, e] = 100.0 + (b * 3 + e + 1)

    chi2, df = _recipe_2_chi2(arr)

    # Hand-compute: per (block, egg) the z-score is constant inside the block.
    expected_chi2 = 0.0
    for b in range(2):
        for e in range(n_eggs):
            const_z = (b * 3 + e + 1) / THEORETICAL_STD
            w = const_z * RECIPE_2_BLOCK_SECONDS / math.sqrt(RECIPE_2_BLOCK_SECONDS)
            expected_chi2 += w * w
    assert df == 6
    assert chi2 == pytest.approx(expected_chi2, rel=1e-12)


def test_recipe_2_chi2_drops_partial_trailing_block() -> None:
    """Trailing seconds that don't fill 900 are silently dropped."""
    n_seconds = RECIPE_2_BLOCK_SECONDS + 100  # 1 full block + 100 extra seconds
    arr = np.full((n_seconds, 2), 100.0, dtype=np.float64)
    chi2, df = _recipe_2_chi2(arr)
    assert chi2 == pytest.approx(0.0)
    assert df == 1 * 2  # only the full block counts


def test_recipe_2_chi2_short_window_under_block_size_yields_empty() -> None:
    arr = np.full((100, 4), 100.0, dtype=np.float64)
    chi2, df = _recipe_2_chi2(arr)
    assert chi2 == 0.0
    assert df == 0


# ---------------------------------------------------------------------------
# chi² composition / equivalent chi² on 600 df
# ---------------------------------------------------------------------------


def test_chi2_to_equivalent_chi2_600_preserves_p_value() -> None:
    """Round-trip: an arbitrary (chi², df) and its 600-equivalent share a p-value."""
    chi2_raw, df_raw = 1234.0, 1000
    chi2_600 = chi2_to_equivalent_chi2_600(chi2_raw, df_raw)
    p_raw = stats.chi2.sf(chi2_raw, df_raw)
    p_600 = stats.chi2.sf(chi2_600, 600)
    assert p_raw == pytest.approx(p_600, rel=1e-9)


def test_chi2_to_equivalent_chi2_600_preserves_p_value_at_one_degree_of_freedom() -> None:
    """The conversion holds at df = 1, the smallest df an event can legitimately have.

    The only conversion fixture ran at df = 1000, a thousand steps away from the
    ``df <= 0`` guard, so the guard could have been loosened to ``df <= 1``
    without a test noticing. A one-second event window (Recipe #1 counts one df
    per second with a valid egg) would then convert to a chi² of 0.0 — p = 1,
    the strongest possible null contribution — and be composed into the
    cumulative Z as if it were a measured result.
    """
    chi2_raw, df_raw = 20.0, 1
    chi2_600 = chi2_to_equivalent_chi2_600(chi2_raw, df_raw)
    assert chi2_600 > 0.0
    p_raw = stats.chi2.sf(chi2_raw, df_raw)
    p_600 = stats.chi2.sf(chi2_600, 600)
    assert p_raw == pytest.approx(p_600, rel=1e-9)


def test_chi2_to_equivalent_chi2_600_returns_zero_for_non_positive_df() -> None:
    """df ≤ 0 is "no data", which converts to 0.0 — not to ``chi2.sf(x, 0)`` = NaN.

    The tightest violating value for the same guard: ``scipy`` returns NaN for a
    zero-df survival function, so without the early return the conversion
    propagates NaN into the composite chi² and the cumulative Z becomes NaN.
    """
    assert chi2_to_equivalent_chi2_600(20.0, 0) == 0.0
    assert chi2_to_equivalent_chi2_600(0.0, 0) == 0.0


def test_composite_z_matches_direct_chi2_sf_isf_on_two_events() -> None:
    """``composite_z`` returns ``norm.isf(chi2.sf(sum, 600 * N))``."""
    chi2_600s = [620.0, 555.0]
    z = composite_z(chi2_600s)
    expected_p = stats.chi2.sf(sum(chi2_600s), 600 * 2)
    expected_z = stats.norm.isf(expected_p)
    assert z == pytest.approx(expected_z, rel=1e-12)


@pytest.mark.parametrize("df", [48, 600, 10800])
def test_an_events_chi2_converts_and_composes_to_its_own_z(df: int) -> None:
    """Recipe step 6, "equivalent chi^2 on 600df (p-values are identical)", then one event's
    composite: a raw χ² on ``df`` whose p is the normal score ``z``'s comes back as ``z``, at
    every hundredth from -8.3 to 8.3. Oracle: the identity, the raw χ² built by ``scipy`` from
    ``z``'s own tail, the small one (``chi2.ppf(norm.cdf(z))`` below 0).

    Round 11's C2: from -8.29 to -5.63 both functions read a lower tail out of the last bits of
    an upper-tail p just below 1, and the chain was off by up to 0.08 (at -8.29), whatever the
    df: 48 is a Recipe #2 window of four blocks and twelve eggs, 10800 a three-hour Recipe #1
    event. Each of check 2's per-event Z goes through this chain."""
    worst = (0.0, 0.0)
    for k in range(-830, 831):
        z = k / 100
        if z < 0:
            raw = float(stats.chi2.ppf(stats.norm.cdf(z), df))
        else:
            raw = float(stats.chi2.isf(stats.norm.sf(z), df))
        error = abs(composite_z([chi2_to_equivalent_chi2_600(raw, df)]) - z)
        worst = max(worst, (error, z))
    assert worst[0] < CHAIN_TOLERANCE, worst


def test_composite_z_empty_input_returns_nan() -> None:
    assert math.isnan(composite_z([]))


def test_composite_z_under_strong_null_yields_z_below_one() -> None:
    """If every event sits at the median of chi²(600), composite Z is small."""
    median_chi2_600 = float(stats.chi2.ppf(0.5, 600))
    z = composite_z([median_chi2_600] * 50)
    assert abs(z) < 1.0


def test_composite_z_under_strong_signal_yields_large_z() -> None:
    """Composite chi² well above the null produces a large positive Z."""
    above_median = float(stats.chi2.ppf(0.95, 600))
    z = composite_z([above_median] * 100)
    assert z > 5.0


# ---------------------------------------------------------------------------
# Recipe routing — surface strings observed in the live HTML
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("recipe", "expected"),
    [
        ("Stouffer Z Meanshift", RecipeKind.RECIPE_1),
        ("Stouffer Z", RecipeKind.RECIPE_1),
        ("Stouffer Z Sig Avg 37 10 min epochs", RecipeKind.RECIPE_1),
        ("Stouffer Z Sig Avg 3 20-min Epochs", RecipeKind.RECIPE_1),
        ("Stouffer Z Sig Avg 24 15 min epochs", RecipeKind.RECIPE_1),
        ("Sig Avg Stouffer Z Meanshift", RecipeKind.RECIPE_1),
        ("Stouffer Z Meanshift concatenation", RecipeKind.RECIPE_1),
        ("Serial Concatenation Stouffer Z", RecipeKind.RECIPE_1),
        ("Concatenate 11 Hrs Stouffer Z", RecipeKind.RECIPE_1),
        ("Concatenate 3x3hrs Stouffer Z", RecipeKind.RECIPE_1),
        ("Composite of 3 Stouffer Z Chisquares", RecipeKind.RECIPE_1),
        ("Composite of 5 Stouffer Z Chisquares", RecipeKind.RECIPE_1),
        ("Negative Stouffer Z", RecipeKind.RECIPE_1_5),
        ("Sum Variance (Sum block Z²)", RecipeKind.RECIPE_2),
        ("Sum Variance", RecipeKind.RECIPE_2),
        # Unsupported — Recipe #3 family and bespoke recipes.
        ("Variance Sig Avg 10 min epochs", RecipeKind.UNSUPPORTED),
        ("Cum Dev Var from Mean Var", RecipeKind.UNSUPPORTED),
        ("Devar-Netvar 13 Epochs Cumdev", RecipeKind.UNSUPPORTED),
        ("Covar, 13 Epoch 4-Min Smooth Dev*Prox", RecipeKind.UNSUPPORTED),
        ("Diff of Sum Variance", RecipeKind.UNSUPPORTED),
        ("Diff of Sig Avg of Var 10 min epochs", RecipeKind.UNSUPPORTED),
        ("Stf Z Diff Meanshift", RecipeKind.UNSUPPORTED),
        ("Concat 2-min Z(s) 31 days", RecipeKind.UNSUPPORTED),
        ("12:30-13:30, 22:30-23:30 on 7 Saturdays", RecipeKind.UNSUPPORTED),
        ("15:45-16:25 on 7 days", RecipeKind.UNSUPPORTED),
        ("", RecipeKind.UNSUPPORTED),
    ],
)
def test_route_recipe_table(recipe: str, expected: RecipeKind) -> None:
    """Every surface string the live HTML uses lands on the documented kind."""
    assert route_recipe(recipe) is expected


def test_route_recipe_normalises_whitespace() -> None:
    """Internal multi-space sequences and trailing whitespace don't change routing."""
    assert route_recipe("  Stouffer Z   Meanshift   ") is RecipeKind.RECIPE_1
    assert route_recipe("Stouffer Z\tSig Avg\t3 20-min Epochs") is RecipeKind.RECIPE_1


# ---------------------------------------------------------------------------
# evaluate_event against a synthetic parquet
# ---------------------------------------------------------------------------


def _write_synthetic_year_parquet(
    out_dir: Path,
    year: int,
    rows: list[dict[str, object]],
) -> Path:
    """Write a ``{year}.parquet`` matching ``PARQUET_SCHEMA``."""
    df = pd.DataFrame(rows)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["egg_id"] = df["egg_id"].astype("int32")
    df["trial_sum"] = df["trial_sum"].astype("float32")
    df["out_of_bound"] = df["out_of_bound"].astype("bool")
    df["rotten"] = df["rotten"].astype("bool")
    table = pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False)
    target = out_dir / f"{year}.parquet"
    pq.write_table(table, target)
    return target


def _make_event(
    event_id: int,
    *,
    recipe: str,
    windows: list[tuple[datetime, datetime]],
) -> EventRecord:
    return EventRecord(
        id=event_id,
        asterisk=False,
        description=f"synthetic-{event_id}",
        windows=tuple(windows),
        resolution="1-sec",
        recipe=recipe,
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


def test_evaluate_event_recipe_1_against_synthetic_parquet(tmp_path: Path) -> None:
    """``evaluate_event`` reads the parquet, dispatches to Recipe #1, and matches by hand."""
    rows: list[dict[str, object]] = []
    base = datetime(2010, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    expected_arr: list[list[float]] = []
    for second in range(5):
        ts = base + pd.Timedelta(seconds=second)
        a = 100.0 + (second + 1)
        b = 100.0 - (second + 1)
        rows.extend(
            [
                {
                    "timestamp": ts,
                    "egg_id": 1,
                    "trial_sum": a,
                    "out_of_bound": False,
                    "rotten": False,
                },
                {
                    "timestamp": ts,
                    "egg_id": 28,
                    "trial_sum": b,
                    "out_of_bound": False,
                    "rotten": False,
                },
            ]
        )
        expected_arr.append([a, b])
    _write_synthetic_year_parquet(tmp_path, 2010, rows)

    event = _make_event(
        1, recipe="Stouffer Z Meanshift", windows=[(base, base + pd.Timedelta(seconds=4))]
    )
    evaluation = evaluate_event(event, tmp_path)
    expected_chi2, expected_df = _recipe_1_chi2(np.array(expected_arr))

    assert evaluation.kind is RecipeKind.RECIPE_1
    assert evaluation.df_raw == expected_df == 5
    assert evaluation.chi2_raw is not None
    assert evaluation.chi2_raw == pytest.approx(expected_chi2, rel=1e-7)
    assert evaluation.chi2_600_equivalent is not None
    assert evaluation.excluded_reason is None


def test_evaluate_event_excludes_out_of_bound_by_default(tmp_path: Path) -> None:
    """Out-of-bound trials are NaN'd before the chi² computation when the flag is set."""
    base = datetime(2010, 6, 1, 0, 0, 0, tzinfo=timezone.utc)
    rows: list[dict[str, object]] = []
    for second in range(3):
        ts = base + pd.Timedelta(seconds=second)
        rows.append(
            {
                "timestamp": ts,
                "egg_id": 1,
                # Second 1 is out-of-bound — the flag must NaN it out.
                "trial_sum": 200.0 if second == 1 else 100.0 + (second + 1),
                "out_of_bound": second == 1,
                "rotten": False,
            }
        )
    _write_synthetic_year_parquet(tmp_path, 2010, rows)
    event = _make_event(
        1, recipe="Stouffer Z Meanshift", windows=[(base, base + pd.Timedelta(seconds=2))]
    )
    eval_excluded = evaluate_event(event, tmp_path, exclude_out_of_bound=True)
    eval_included = evaluate_event(event, tmp_path, exclude_out_of_bound=False)
    assert eval_excluded.df_raw == 2  # second 1 dropped
    assert eval_included.df_raw == 3
    assert eval_included.chi2_raw is not None
    assert eval_excluded.chi2_raw is not None
    assert eval_excluded.chi2_raw < eval_included.chi2_raw


def test_evaluate_event_unsupported_recipe_returns_kind_unsupported(tmp_path: Path) -> None:
    base = datetime(2010, 1, 1, tzinfo=timezone.utc)
    event = _make_event(
        99,
        recipe="Variance Sig Avg 10 min epochs",
        windows=[(base, base + pd.Timedelta(seconds=1))],
    )
    evaluation = evaluate_event(event, tmp_path)
    assert evaluation.kind is RecipeKind.UNSUPPORTED
    assert evaluation.chi2_raw is None
    assert evaluation.df_raw is None


def test_evaluate_event_no_data_records_excluded_reason(tmp_path: Path) -> None:
    """A supported recipe with no parquet rows returns an exclusion reason rather than chi²."""
    base = datetime(2010, 1, 1, tzinfo=timezone.utc)
    event = _make_event(
        1, recipe="Stouffer Z Meanshift", windows=[(base, base + pd.Timedelta(seconds=10))]
    )
    evaluation = evaluate_event(event, tmp_path)
    assert evaluation.kind is RecipeKind.RECIPE_1
    assert evaluation.chi2_raw is None
    assert evaluation.excluded_reason is not None
    assert "no parquet rows" in evaluation.excluded_reason


def test_evaluate_event_zero_df_recipe_is_excluded_not_scored_as_chi2_zero(
    tmp_path: Path,
) -> None:
    """A window with rows but no usable df is *excluded*, never composed as chi² = 0.

    ``_recipe_2_chi2`` returns ``(0.0, 0)`` for any window shorter than one
    900-second block, and that unit behaviour is pinned — but nothing pinned
    what ``evaluate_event`` does with it. The ``df == 0`` branch was reachable
    only through Recipe #2 (Recipe #1 cannot produce df = 0: ``pivot_table``
    drops all-NaN rows and columns, so every row the loader returns has at
    least one valid egg), and no test routed a short window through Recipe #2.
    Dropping the branch turns the event into a *supported* one contributing
    ``chi2_600 = 0.0``, i.e. p = 1 — an event with no data would pull the
    cumulative Z down instead of standing aside from it.
    """
    base = datetime(2010, 1, 1, tzinfo=timezone.utc)
    rows: list[dict[str, object]] = [
        {
            "timestamp": base + pd.Timedelta(seconds=second),
            "egg_id": 1,
            "trial_sum": 100.0 + second,
            "out_of_bound": False,
            "rotten": False,
        }
        for second in range(100)  # < RECIPE_2_BLOCK_SECONDS, so n_blocks == 0
    ]
    _write_synthetic_year_parquet(tmp_path, 2010, rows)
    event = _make_event(7, recipe="Sum Variance", windows=[(base, base + pd.Timedelta(seconds=99))])

    evaluation = evaluate_event(event, tmp_path)

    assert evaluation.kind is RecipeKind.RECIPE_2
    assert evaluation.chi2_raw is None
    assert evaluation.df_raw is None
    assert evaluation.chi2_600_equivalent is None
    assert evaluation.excluded_reason is not None
    # The reason must name the SHORTFALL, not claim the seconds were invalid: this
    # window has 100 valid egg-seconds. Until 2026-09-09 it read "no valid seconds in
    # event window(s)" — false, and asserted here against a fixture whose own docstring
    # names the real cause (review finding L5).
    assert "shorter than Recipe #2's 900-second block" in evaluation.excluded_reason
    assert "100 second(s)" in evaluation.excluded_reason
    assert "no valid seconds" not in evaluation.excluded_reason


# ---------------------------------------------------------------------------
# reproduce_stouffer_z end-to-end on a synthetic registry + parquet
# ---------------------------------------------------------------------------


def test_reproduce_stouffer_z_on_synthetic_registry_returns_consistent_report(
    tmp_path: Path,
) -> None:
    """One Recipe #1 event with hand-crafted data; the report's z and counters all line up."""
    base = datetime(2012, 5, 5, 12, 0, 0, tzinfo=timezone.utc)
    rows: list[dict[str, object]] = []
    for second in range(20):
        ts = base + pd.Timedelta(seconds=second)
        for egg in (1, 28, 37):
            rows.append(
                {
                    "timestamp": ts,
                    "egg_id": egg,
                    "trial_sum": 100.0 + 5.0 * math.sin(0.1 * second + egg),
                    "out_of_bound": False,
                    "rotten": False,
                }
            )
    _write_synthetic_year_parquet(tmp_path, 2012, rows)

    event = _make_event(
        7, recipe="Stouffer Z Meanshift", windows=[(base, base + pd.Timedelta(seconds=19))]
    )
    excluded_event = _make_event(
        99,
        recipe="Variance Sig Avg 10 min epochs",
        windows=[(base, base + pd.Timedelta(seconds=1))],
    )
    registry = EventRegistry(events=(event, excluded_event))

    report = reproduce_stouffer_z(processed_dir=tmp_path, registry=registry)

    assert isinstance(report, StoufferReport)
    assert report.n_events_total == 2
    assert report.n_events_supported == 1
    assert report.n_events_excluded == 1
    assert report.unsupported_recipe_events == [99]
    assert report.excluded_events == []
    assert report.per_event_recipe == {7: "RECIPE_1", 99: "UNSUPPORTED"}
    assert 7 in report.per_event_chi2
    assert math.isfinite(report.z_value)


class TestToleranceGateDecides:
    """The gate predicate ``abs(z − target) < tolerance`` must be able to say No.

    **Provenance, corrected 2026-09-09.** This class said "the §9 pass criterion" and
    called it "the pre-registered rule". Neither holds. The strict ``<`` appears in exactly
    one place — ``phase1_acquisition_spec.md`` **§2**, a non-binding document — while §9
    step 5 says only "Compare Z_cumulative to the target" and fixes no operator. And it is
    not pre-registered: ``pre_registration.md`` §11 says "within rounding tolerance" and
    fixes no number, and §39 says Phase 1 "is not pre-registered". The spec's own §14
    restates the criterion *non-strictly* ("within 0.05 of 7.31"), so the exclusive boundary
    pinned below is the §2 form specifically. See ``TestPhase1ToleranceIsPinned`` at the foot
    of this file, which states the same position and which this class contradicted.

    Why this class exists. The only tests that exercised the Phase-1 gate were
    ``test_reproduce_stouffer_z_full_archive_target_7_31`` (since 2026-11-11
    ``test_section_11_reproduction_on_the_full_archive``, on §11's own checks) and its 2004 sibling,
    both ``xfail(strict=False)`` against a ``data/processed`` that does not exist:
    they XFAIL in under two seconds having computed nothing. The archive being
    unavailable is disclosed and legitimate. The consequence was not — the
    ``tolerance_passed`` predicate in ``reproduce_stouffer_z`` was *executed* by the
    suite (coverage reports
    the line green) while **all five of its mutants survived**, including
    ``<`` → ``>``, which inverts the gate so it passes precisely when Z is far
    from target. See ``docs/test_provenance_audit.md`` §3.1.

    No archive is needed to fix that. The gate is a comparison, and a comparison
    can be pinned on any Z at all. These tests take the Z produced by the existing
    synthetic Recipe-#1 fixture and probe the predicate at four points around it.

    Note on provenance: the *observed* Z here comes from the implementation, which
    would make it a circular oracle for the Z computation. It is not used that way.
    ``test_reproduce_stouffer_z_on_synthetic_registry_returns_consistent_report``
    covers the composition; what these tests pin is the comparison applied to it,
    and each assertion is derived from the predicate ``abs(z − target) < tolerance``
    as stated in ``phase1_acquisition_spec.md`` §2, not from any recorded output.
    """

    @staticmethod
    def _observed(tmp_path: Path) -> tuple[float, EventRegistry]:
        """Build the synthetic Recipe-#1 scenario and return its Z and registry."""
        base = datetime(2012, 5, 5, 12, 0, 0, tzinfo=timezone.utc)
        rows: list[dict[str, object]] = []
        for second in range(20):
            ts = base + pd.Timedelta(seconds=second)
            for egg in (1, 28, 37):
                rows.append(
                    {
                        "timestamp": ts,
                        "egg_id": egg,
                        "trial_sum": 100.0 + 5.0 * math.sin(0.1 * second + egg),
                        "out_of_bound": False,
                        "rotten": False,
                    }
                )
        _write_synthetic_year_parquet(tmp_path, 2012, rows)
        event = _make_event(
            7, recipe="Stouffer Z Meanshift", windows=[(base, base + pd.Timedelta(seconds=19))]
        )
        registry = EventRegistry(events=(event,))
        # A tolerance wide enough that the gate cannot fail: this call reads Z, it
        # does not test the gate.
        probe = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=0.0, tolerance=1e9
        )
        assert math.isfinite(probe.z_value), "fixture must produce a finite Z to probe around"
        return probe.z_value, registry

    def test_passes_when_z_hits_the_target(self, tmp_path: Path) -> None:
        """Zero deviation is inside any positive tolerance.

        Kills ``<`` → ``>`` (0 is not > tol) and ``-`` → ``+`` (|2z| exceeds the
        tolerance for any Z the fixture produces).
        """
        z, registry = self._observed(tmp_path)
        report = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=z, tolerance=0.05
        )
        assert report.tolerance_passed, f"z={z} against target={z} must pass"

    def test_rejects_a_target_far_from_z(self, tmp_path: Path) -> None:
        """A deviation of 100σ-worth of tolerance is outside it.

        This is the assertion whose absence let the gate be inverted. Kills
        ``<`` → ``>`` and ``and`` → ``or`` — under ``or`` the finite-Z branch
        short-circuits to True regardless of the deviation.
        """
        z, registry = self._observed(tmp_path)
        report = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=z + 5.0, tolerance=0.05
        )
        assert not report.tolerance_passed, f"z={z} against target={z + 5.0} must fail"

    def test_rejects_a_target_far_below_z(self, tmp_path: Path) -> None:
        """Deviation is a magnitude, so the sign of the miss cannot rescue it.

        Kills ``drop-abs``: without ``abs`` a large *negative* deviation compares
        as less than the tolerance and the gate wrongly passes.
        """
        z, registry = self._observed(tmp_path)
        report = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=z + 5.0, tolerance=0.05
        )
        assert not report.tolerance_passed
        below = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=z - 5.0, tolerance=0.05
        )
        assert not below.tolerance_passed, "a Z far BELOW target must fail exactly as one above"

    def test_the_boundary_is_exclusive(self, tmp_path: Path) -> None:
        """``phase1_acquisition_spec.md`` §2 says ``< tolerance``, not ``<=``; a deviation exactly at it fails.

        Kills ``<`` → ``<=``.
        """
        z, registry = self._observed(tmp_path)
        target = z - 0.05
        # Take the tolerance from the realised deviation rather than the nominal
        # 0.05: `z - (z - 0.05)` need not be exactly 0.05 in binary floating point,
        # and a boundary test that lands a few ULPs off the boundary tests nothing.
        exact_deviation = abs(z - target)
        report = reproduce_stouffer_z(
            processed_dir=tmp_path,
            registry=registry,
            target_z=target,
            tolerance=exact_deviation,
        )
        assert not report.tolerance_passed, "a deviation equal to the tolerance is not inside it"

    def test_a_nan_z_never_passes(self, tmp_path: Path) -> None:
        """No supported event means no Z, and no Z is not a pass.

        The registry holds only an unsupported recipe, so ``composite_z`` sees an
        empty list. Without the ``not isnan`` guard the comparison against NaN is
        False anyway, but the guard is what makes that a *decision* rather than an
        accident of IEEE semantics.
        """
        base = datetime(2012, 5, 5, 12, 0, 0, tzinfo=timezone.utc)
        # Real rows, so the parquet has a schema; the registry then holds only an
        # unsupported recipe, leaving `composite_z` an empty list to compose.
        rows: list[dict[str, object]] = [
            {
                "timestamp": base,
                "egg_id": egg,
                "trial_sum": 100.0,
                "out_of_bound": False,
                "rotten": False,
            }
            for egg in (1, 28, 37)
        ]
        _write_synthetic_year_parquet(tmp_path, 2012, rows)
        registry = EventRegistry(
            events=(
                _make_event(
                    99,
                    recipe="Variance Sig Avg 10 min epochs",
                    windows=[(base, base + pd.Timedelta(seconds=1))],
                ),
            )
        )
        report = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=7.31, tolerance=1e9
        )
        assert math.isnan(report.z_value)
        assert not report.tolerance_passed, "NaN must never satisfy the gate, at any tolerance"


def test_reproduce_stouffer_z_through_date_filters_late_events(tmp_path: Path) -> None:
    """``through_date`` excludes events whose last window ends after the cutoff."""
    rows: list[dict[str, object]] = []
    for year, month in [(2003, 6), (2008, 9)]:
        base = datetime(year, month, 1, 12, 0, 0, tzinfo=timezone.utc)
        for second in range(5):
            ts = base + pd.Timedelta(seconds=second)
            for egg in (1, 28):
                rows.append(
                    {
                        "timestamp": ts,
                        "egg_id": egg,
                        "trial_sum": 100.0 + (egg % 5),
                        "out_of_bound": False,
                        "rotten": False,
                    }
                )
    # Split rows by year for the parquet writer.
    df_all = pd.DataFrame(rows)
    df_all["timestamp"] = pd.to_datetime(df_all["timestamp"], utc=True)
    for year, group in df_all.groupby(df_all["timestamp"].dt.year):
        # `to_dict("records")` is typed `list[dict[Hashable, Any]]` — a DataFrame's columns
        # may be any hashable, and pandas-stubs cannot know ours are strings. The cast
        # states what the construction three lines up already guarantees.
        records = cast("list[dict[str, object]]", group.to_dict("records"))
        _write_synthetic_year_parquet(tmp_path, int(year), records)

    pre = _make_event(
        1,
        recipe="Stouffer Z Meanshift",
        windows=[
            (
                datetime(2003, 6, 1, 12, 0, 0, tzinfo=timezone.utc),
                datetime(2003, 6, 1, 12, 0, 4, tzinfo=timezone.utc),
            )
        ],
    )
    post = _make_event(
        2,
        recipe="Stouffer Z Meanshift",
        windows=[
            (
                datetime(2008, 9, 1, 12, 0, 0, tzinfo=timezone.utc),
                datetime(2008, 9, 1, 12, 0, 4, tzinfo=timezone.utc),
            )
        ],
    )
    registry = EventRegistry(events=(pre, post))

    report = reproduce_stouffer_z(
        processed_dir=tmp_path,
        registry=registry,
        through_date=date(2004, 9, 8),
    )
    assert report.through_date == date(2004, 9, 8)
    assert 1 in report.per_event_recipe
    assert 2 not in report.per_event_recipe  # filtered out by through_date


def test_reproduce_stouffer_z_skips_registry_excluded_events(tmp_path: Path) -> None:
    """Events flagged ``is_excluded=True`` (rejected) are not even considered."""
    base = datetime(2010, 1, 1, tzinfo=timezone.utc)
    excluded_event = EventRecord(
        id=42,
        asterisk=False,
        description="rejected",
        windows=((base, base + pd.Timedelta(seconds=10)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="rejected",
        include_note="Bad data period",
        include_hedged=False,
        is_excluded=True,
    )
    registry = EventRegistry(events=(excluded_event,))
    report = reproduce_stouffer_z(processed_dir=tmp_path, registry=registry)
    assert report.n_events_total == 0
    assert math.isnan(report.z_value)
    assert report.tolerance_passed is False


# ---------------------------------------------------------------------------
# Live integration tests — currently xfailed (archive under repair)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.xfail(
    reason="No cleaned archive yet. GCP's results table was read at the owner's go-ahead on "
    "2026-11-13 and check 1 passes on it (docs/phase1_diagnostics.md 2026-11-13).",
    strict=False,
)
def test_section_11_reproduction_on_the_full_archive() -> None:
    """§11's two checks on the real registry, results snapshot and cleaned archive.

    Until 2026-11-11 this was `test_reproduce_stouffer_z_full_archive_target_7_31` and ran
    `reproduce_stouffer_z` against the published total at the spec's band, the comparison
    amendment 2026-11-10 (seventh entry) replaced: the total covers 500 events and the pipeline
    computes about 475, so a pipeline with no error fails it about six times in seven. Review
    finding R1 (2026-09-09) had warned that on the day the tolerance was settled this test would
    check the superseded band. The call below passes no cut: `reproduction` takes none.

    The snapshot is the one the committed correspondence was built against, pinned by its digest
    (amendment 2026-11-13, fourth entry); the correspondence names how the two pages differ.
    """
    registry = load_event_registry(Path("data/raw/registry.json"))
    correspondence = load_published_correspondence(DEFAULT_CORRESPONDENCE_PATH)
    published = load_published_results(
        Path("data/references/gcp_results_2026-11-13/results.html"),
        expected_sha256=correspondence.snapshot_sha256,
    )
    result = reproduce_published_result(
        Path("data/processed"),
        registry,
        published,
        correspondence,
        days_not_held=load_days_not_held(),
    )
    assert result.reproduced, reproduction_report(result)


@pytest.mark.integration
@pytest.mark.xfail(
    reason="GCP archive under repair as of 2026-05-05; pending bulk download.",
    strict=False,
)
def test_reproduce_stouffer_z_2004_cutoff_target_4_02() -> None:
    """2004-09-08 intermediate waypoint, from the spec — NOT from §11.

    Named for the same reason as §11's pair, and kept separate from them because their
    authorities differ: §11 fixes 7.31, while 4.02/0.10 come from
    `phase1_acquisition_spec.md` §9, a non-binding design record. Two constants rather
    than one pair keeps that asymmetry visible instead of implying the waypoint is
    pre-registered.
    """
    report = reproduce_stouffer_z(
        through_date=date(2004, 9, 8),
        target_z=SPEC_CUTOFF_WAYPOINT_Z,
        tolerance=SPEC_CUTOFF_WAYPOINT_TOLERANCE,
    )
    assert report.tolerance_passed, report


# ---------------------------------------------------------------------------
# Locked recipe constants — literal pins
# ---------------------------------------------------------------------------


class TestRecipeConstantsAreLiterallyTheRecipePages:
    """The two locked constants every chi² in Phase 1 is built from.

    Why this class exists. Every test in this file reaches these two constants
    *through the module*: ``_z()`` divides by ``THEORETICAL_STD``, the Recipe-#2
    fixtures size themselves in units of ``RECIPE_2_BLOCK_SECONDS``. A symbolic
    reference moves with the constant, so ``900 → 899`` and
    ``sqrt(50) → sqrt(55)`` both survived the whole suite: expected and actual
    were computed from the same corrupted number. There is no arithmetic
    identity that can catch that — only an external value can, and both values
    are external, published, and locked.
    """

    def test_block_length_is_the_recipe_pages_fifteen_minutes(self) -> None:
        """Recipe #2 is defined at "15-minute resolution"; that is 900 seconds.

        Asserting the *reason* (15 × 60) as well as the value, so a legitimate
        change of block length has to change the stated minutes too.
        """
        assert RECIPE_2_BLOCK_SECONDS == 900
        assert RECIPE_2_BLOCK_SECONDS == 15 * 60

    def test_theoretical_moments_are_the_200_bit_fold(self) -> None:
        """mean = 100, var = 50 — recipe page step 3, and Binomial(200, ½).

        The independent oracle is the trial physics rather than the recipe
        page's prose: a trial sum is 200 XOR-folded fair bits, so its mean is
        ``n p`` and its variance ``n p (1 − p)`` with ``n = TRIAL_SIZE`` and
        ``p = ½``. ``TRIAL_SIZE`` is validated against every real file by the
        type-10 check in ``parse._check_format_meta``, which makes this a chain
        from the archive's own bytes to the z-score's denominator.
        """
        assert THEORETICAL_MEAN == 100.0
        assert THEORETICAL_MEAN == TRIAL_SIZE * 0.5
        assert THEORETICAL_STD == math.sqrt(50.0)
        assert THEORETICAL_STD**2 == pytest.approx(TRIAL_SIZE * 0.5 * 0.5, rel=1e-15)

    def test_the_gcp_format_twins_have_the_same_chain(self) -> None:
        """R4 — the anchor above was on the wrong copy, and only on one of them.

        `_gcp_format.TRIAL_THEORETICAL_MEAN` / `TRIAL_THEORETICAL_VARIANCE` are the
        constants that feed the **pre-registered** §5.1 z-score (`paths.transforms`), the
        pseudo-archive generator, and two `scripts/`. They had no test binding them to
        `TRIAL_SIZE` at all — so the chain from the archive's own bytes reached this
        module's private copy and not the protocol's.

        Measured (review finding R4): moving `TRIAL_THEORETICAL_VARIANCE` 50 → 45 leaves
        `tests/acquisition` entirely green while the two z-scorings of the same archive
        drift 5.4% apart. The suite does go red — but only in `tests/paths/
        test_transforms.py`, against that file's own re-typed `SQRT_50`, which points a
        maintainer at `transforms` and never at the format constants.

        The two copies are deliberately NOT consolidated: `validate` is bound by
        `global-mind.org/recipe.html` step 3 and `paths.transforms` by `pre_registration.md`
        §5.1, and collapsing them would destroy an independence the protocol has — the same
        argument that keeps `test_cross_library.py` secondary. What was wrong is that only
        one of them was anchored.
        """
        assert TRIAL_THEORETICAL_MEAN == TRIAL_SIZE * 0.5
        assert TRIAL_THEORETICAL_VARIANCE == pytest.approx(TRIAL_SIZE * 0.5 * 0.5, rel=1e-15)
        # ...and the two independently-authored copies must agree on the same archive.
        assert THEORETICAL_MEAN == TRIAL_THEORETICAL_MEAN
        assert THEORETICAL_STD**2 == pytest.approx(TRIAL_THEORETICAL_VARIANCE, rel=1e-15)


# ---------------------------------------------------------------------------
# chi² → 600-df conversion at the underflow tail
# ---------------------------------------------------------------------------


def test_chi2_to_equivalent_chi2_600_saturates_rather_than_returning_inf() -> None:
    """Past the double-precision tail the conversion must stay finite.

    ``chi2_to_equivalent_chi2_600`` documents a log-survival fallback "so the
    conversion does not collapse to infinity", but every existing fixture sat
    at a p-value scipy can represent (the smallest was ``sf(20, 1) ≈ 8e-6``),
    so the fallback was never entered and ``if p > 0`` could be widened to
    ``p >= 0`` — or to ``p > -1`` — with nothing to notice. Widened, an event
    whose chi² underflows the tail converts to ``+inf``, and one ``inf`` in
    ``chi2_600_values`` makes the cumulative Z ``inf`` for the whole archive.

    The fixture asserts it actually reaches the branch before testing it.
    """
    chi2_raw, df_raw = 5000.0, 600
    assert float(stats.chi2.sf(chi2_raw, df_raw)) == 0.0, "fixture must underflow the tail"

    saturated = chi2_to_equivalent_chi2_600(chi2_raw, df_raw)

    assert math.isfinite(saturated)
    # Monotone against the largest input that does *not* underflow: saturation
    # is a ceiling, not a reset.
    representable = chi2_to_equivalent_chi2_600(2000.0, 600)
    assert float(stats.chi2.sf(2000.0, 600)) > 0.0
    assert saturated > representable


# ---------------------------------------------------------------------------
# Event-window loading — paths no existing fixture composes
# ---------------------------------------------------------------------------


def test_evaluate_event_scores_a_one_second_one_egg_window(tmp_path: Path) -> None:
    """The smallest window that carries data is measured, not discarded.

    ``evaluate_event`` stands an event aside when ``arr.size == 0``. The only
    fixtures on either side of that guard were an empty directory (size 0) and
    a 5 × 2 window (size 10), so the guard could tighten to ``arr.size == 1``
    — and ``_load_event_arrays``'s companion filter to ``arr.size > 1`` —
    while every test passed. Both corruptions silently *exclude* an event that
    has data, which is the same failure the ``chi2_600 = 0.0`` bug had in the
    other direction: the cumulative Z is composed over the wrong set of events.

    Oracle: one second, one egg, chi² = z² by hand.
    """
    base = datetime(2010, 3, 1, tzinfo=timezone.utc)
    trial = 110.0
    _write_synthetic_year_parquet(
        tmp_path,
        2010,
        [
            {
                "timestamp": base,
                "egg_id": 28,
                "trial_sum": trial,
                "out_of_bound": False,
                "rotten": False,
            }
        ],
    )
    event = _make_event(3, recipe="Stouffer Z Meanshift", windows=[(base, base)])

    evaluation = evaluate_event(event, tmp_path)

    assert evaluation.excluded_reason is None
    assert evaluation.df_raw == 1
    assert evaluation.chi2_raw == pytest.approx(_z(trial) ** 2, rel=1e-6)
    assert evaluation.chi2_600_equivalent is not None


def test_evaluate_event_concatenates_windows_along_time_not_along_eggs(
    tmp_path: Path,
) -> None:
    """Recipe step 2 concatenates the *seconds* of each window, per reg.

    Every ``EventRecord`` built anywhere in this file has exactly one window,
    and with one block ``np.concatenate(aligned, axis=0)`` and ``axis=1`` are
    the same operation — so the axis was free to flip. On a two-window event
    they are not the same at all: ``axis=1`` lays the second window's eggs
    beside the first window's, so seconds drawn from two different times get
    Stouffer-combined into one per-second Z, and the df halves. 34 of the
    registry's events carry more than one window (the "concatenate for each
    reg" clause exists for them), so this is not a corner.

    Oracle: the algebraic identity ``chi²(W₁ ⧺ W₂) = chi²(W₁) + chi²(W₂)``
    that ``test_recipe_1_concatenation_matches_per_window_then_concat``
    already establishes at the array level — asserted here through the loader.
    """
    eggs = (1, 28, 37)
    starts = [
        datetime(2010, 7, 1, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2010, 7, 2, 0, 0, 0, tzinfo=timezone.utc),
    ]
    rows: list[dict[str, object]] = []
    per_window: list[list[list[float]]] = []
    for w_idx, start in enumerate(starts):
        block: list[list[float]] = []
        for second in range(5):
            ts = start + pd.Timedelta(seconds=second)
            values = [100.0 + (w_idx + 1) * (e_idx + 1) + second for e_idx in range(len(eggs))]
            for egg, value in zip(eggs, values, strict=True):
                rows.append(
                    {
                        "timestamp": ts,
                        "egg_id": egg,
                        "trial_sum": value,
                        "out_of_bound": False,
                        "rotten": False,
                    }
                )
            block.append(values)
        per_window.append(block)
    _write_synthetic_year_parquet(tmp_path, 2010, rows)

    event = _make_event(
        11,
        recipe="Stouffer Z Meanshift",
        windows=[(start, start + pd.Timedelta(seconds=4)) for start in starts],
    )

    evaluation = evaluate_event(event, tmp_path)

    chi2_a, df_a = _recipe_1_chi2(np.array(per_window[0]))
    chi2_b, df_b = _recipe_1_chi2(np.array(per_window[1]))
    assert df_a == df_b == 5
    assert evaluation.df_raw == 10, "two 5-second windows concatenate to 10 seconds of df"
    assert evaluation.chi2_raw is not None
    assert evaluation.chi2_raw == pytest.approx(chi2_a + chi2_b, rel=1e-6)


def test_evaluate_event_window_spanning_a_year_boundary_reads_both_years(
    tmp_path: Path,
) -> None:
    """A New Year's Eve window must not lose the half that falls in January.

    ``_load_window_array`` collects one frame per year the window touches and
    then joins them — but the join is a conditional expression, and no fixture
    ever gave it more than one frame, so ``len(frames) > 1`` could become
    ``< 1`` (or ``> 2``) and the function would silently return only
    ``frames[0]``: the first year, the second discarded. New Year events are
    among the registry's most-cited, and every one of them straddles the
    boundary this guard governs.

    Oracle: four consecutive seconds are written, two either side of midnight;
    Recipe #1 counts one df per second with a valid egg, so df must be 4.
    """
    boundary = datetime(2011, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    seconds = [boundary + pd.Timedelta(seconds=offset) for offset in (-2, -1, 0, 1)]
    for ts in seconds:
        _write_synthetic_year_parquet(
            tmp_path,
            ts.year,
            [
                {
                    "timestamp": other,
                    "egg_id": 1,
                    "trial_sum": 100.0 + other.second + 1,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for other in seconds
                if other.year == ts.year
            ],
        )
    assert (tmp_path / "2010.parquet").exists() and (tmp_path / "2011.parquet").exists()

    event = _make_event(13, recipe="Stouffer Z Meanshift", windows=[(seconds[0], seconds[-1])])

    evaluation = evaluate_event(event, tmp_path)

    assert evaluation.df_raw == 4, "two seconds in 2010 and two in 2011 both count"
    expected_chi2, _ = _recipe_1_chi2(
        np.array([[100.0 + ts.second + 1] for ts in seconds], dtype=np.float64)
    )
    assert evaluation.chi2_raw is not None
    assert evaluation.chi2_raw == pytest.approx(expected_chi2, rel=1e-6)


class TestPhase1ToleranceIsPinned:
    """§11's decision cut must not be movable at a call site.

    When this class was written §11 said "within rounding tolerance" and fixed no number, and
    0.05 came from ``phase1_acquisition_spec.md`` §8, a non-binding document. Amendment
    2026-11-10 (seventh entry) fixes it: 0.05 is the band of §11's second check, the pipeline
    against GCP's published values for the same events, and
    ``gcpsig.acquisition.reproduction`` reads it from this constant. The rounding has its own
    band there, 0.002. The cut stays named, so widening it is a diff rather than a keyword.
    """

    def test_the_gate_signature_names_the_constant(self) -> None:
        """Asserted on the SOURCE, because identity cannot see this.

        CPython deduplicates equal float constants within a module, so
        ``inspect.signature(...).default is PHASE1_REPRODUCTION_TOLERANCE`` is ``True``
        even when the signature carries a bare ``0.05`` literal — the first version of
        this test asserted exactly that and survived reverting the fix. What is being
        pinned is not a value but a binding: that widening §11's cut is a diff against a
        named constant rather than an edit at one call site.
        """

        signature_source = inspect.getsource(reproduce_stouffer_z).split(") ->")[0]
        assert "tolerance: float = PHASE1_REPRODUCTION_TOLERANCE" in signature_source
        assert (
            inspect.signature(reproduce_stouffer_z).parameters["tolerance"].default
            == PHASE1_REPRODUCTION_TOLERANCE
        )

    def test_the_constant_still_records_the_value_the_spec_supplied(self) -> None:
        # The value §11 fixes for its second check (amendment 2026-11-10, seventh entry).
        assert PHASE1_REPRODUCTION_TOLERANCE == 0.05

    def test_the_stated_band_is_wider_than_rounding_tolerance_on_three_sig_figs(self) -> None:
        """It is not the rounding, and §11 no longer says it is: the rounding is the first
        check's 0.002. This pinned the discrepancy until the amendment's entry closed it."""
        rounding_tolerance_on_7_31 = 0.005
        assert PHASE1_REPRODUCTION_TOLERANCE > rounding_tolerance_on_7_31


class TestTheGateCallSiteUsesTheConstants:
    """R1 — the pins above assert the SIGNATURE DEFAULT, which an override does not reach.

    The two §11 integration tests re-typed `7.31` and `0.05` as literals, so the one call
    site that will actually run the gate bypassed both `Final` constants whose stated
    purpose is that the cut "cannot be widened at a call site without an amendment". And
    both are `xfail(strict=False)` while the archive is down, so they could not fail either.
    On the day `s1-phase1-reproduction-tolerance` is settled and the archive returns, they
    would have checked the superseded band.
    """

    def test_the_gate_tests_read_their_cuts_from_the_module(self) -> None:
        """BOTH gate call sites, not just the first.

        The slice used to end AT the second test's `def`, so re-typing `4.02` / `0.10`
        there re-introduced the very defect this class closes on the first — measured, the
        whole suite stayed green (review finding V4, 2026-09-09). These are the only two
        non-unit call sites of `reproduce_stouffer_z` in the repository, and both are
        `xfail(strict=False)`, so nothing else can notice.
        """
        source = Path(__file__).read_text()
        cases = [
            (
                # §11's checks since 2026-11-11. They take no cut, so the call can name none.
                "def test_section_11_reproduction_on_the_full_archive",
                "def test_reproduce_stouffer_z_2004_cutoff",
                ("reproduce_published_result(",),
                ("7.31", "0.05", "0.002", "500", "target_z", "tolerance"),
            ),
            (
                "def test_reproduce_stouffer_z_2004_cutoff_target_4_02",
                "\nclass ",
                ("target_z=SPEC_CUTOFF_WAYPOINT_Z", "tolerance=SPEC_CUTOFF_WAYPOINT_TOLERANCE"),
                ("4.02", "0.10"),
            ),
        ]
        for start_marker, end_marker, wanted, forbidden in cases:
            body = source[source.index(start_marker) :]
            body = body[: body.index(end_marker)]
            executable = body.split('"""')[-1]
            for token in wanted:
                assert token in body, f"{start_marker}: missing {token}"
            for token in forbidden:
                assert token not in executable, f"{start_marker}: re-typed literal {token}"

    def test_the_spec_waypoint_is_named_separately_from_the_protocol_cut(self) -> None:
        """Two constants, not one pair — the authorities differ and that must stay visible."""
        assert SPEC_CUTOFF_WAYPOINT_Z == 4.02
        assert SPEC_CUTOFF_WAYPOINT_TOLERANCE == 0.10
        assert SPEC_CUTOFF_WAYPOINT_Z != PHASE1_TARGET_Z


class TestPhase1TargetIsPinned:
    """The gate's cut has TWO endpoints; pinning one left the other a keyword.

    ``tolerance_passed`` is ``abs(z_value - target_z) < tolerance``. The sibling class above
    pins the endpoint §11 leaves open, and until 2026-09-09 nothing pinned the one §11 fixes
    verbatim ("the published Stouffer **Z = 7.31** must be reproduced"). Measured (review
    finding S3): one keyword at a call site turns a failing null archive into a pass, with
    the moved value recorded only in the report's own ``target_z`` field.
    """

    def test_the_gate_signature_names_the_constant(self) -> None:
        """Asserted on the SOURCE, for the reason the tolerance test states.

        CPython deduplicates equal float constants within a module, so an identity check
        against a bare ``7.31`` literal would pass. The claim is a binding, not a value.
        """

        signature_source = inspect.getsource(reproduce_stouffer_z).split(") ->")[0]
        assert "target_z: float = PHASE1_TARGET_Z" in signature_source

    def test_the_constant_carries_the_pre_registered_value(self) -> None:
        """Unlike the tolerance, this number IS fixed by §11 — so it is pinned to §11."""
        assert PHASE1_TARGET_Z == 7.31

    def test_moving_the_target_at_a_call_site_still_moves_the_verdict(self, tmp_path: Path) -> None:
        """The hazard the constant makes visible, EXERCISED — it now calls the gate.

        Naming the endpoint does not (and should not) make it un-overridable: tests sweep
        it and the spec's 4.02 waypoint needs it. What changes is that a production move is
        a diff against a constant rather than a keyword. This pins that the override still
        WORKS, so the pin above reads as a provenance claim and not a false immutability
        claim.

        Until 2026-09-09 the body asserted only that the signature default `==` the module
        constant — a strictly weaker restatement of its own sibling, and no call at all.
        Measured (review finding V6): making the override inert at the gate
        (`abs(z_value - PHASE1_TARGET_Z) < tolerance`) left all three tests in this class
        passing, so the test named for the behaviour could not see it.
        """
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, 1, 0, 0, sec, tzinfo=timezone.utc),
                    "egg_id": 1,
                    # A realistic spread, NOT a constant: all-at-the-mean data has zero
                    # variance, drives chi2 to 0 and the composite to -inf via the
                    # documented deflation floor, which would make this test about
                    # saturation rather than about the override. +-7 gives Var ~ 50, the
                    # trial's own theoretical variance, so chi2/df ~ 1.
                    "trial_sum": 107.0 if sec % 2 else 93.0,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for sec in range(60)
            ],
        )
        window = (
            datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2000, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
        )
        registry = EventRegistry(
            events=(_make_event(1, recipe="Stouffer Z Meanshift", windows=[window]),)
        )
        observed = reproduce_stouffer_z(processed_dir=tmp_path, registry=registry).z_value

        near = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, target_z=observed, tolerance=0.05
        )
        far = reproduce_stouffer_z(
            processed_dir=tmp_path,
            registry=registry,
            target_z=observed + 5.0,
            tolerance=0.05,
        )
        assert near.tolerance_passed and not far.tolerance_passed
        # ...and the moved endpoint is recorded, which is the ONLY trace of it (S3).
        assert far.target_z == pytest.approx(observed + 5.0)


class TestRecipe2CountsDataNotShape:
    """A data-free Recipe-#2 window must not score as the healthiest possible value.

    ``df = n_blocks * n_eggs`` counted the array SHAPE, so an all-NaN window returned
    ``(0.0, n_blocks * n_eggs)`` — byte-identical to perfect data sitting exactly at the
    mean — and ``evaluate_event``'s ``if df == 0`` guard, which exists to stand such an
    event aside from the composite, could not fire. Recipe #1 already counted validity.
    """

    def test_an_all_nan_window_has_no_degrees_of_freedom(self) -> None:
        assert _recipe_2_chi2(np.full((1800, 2), np.nan)) == (0.0, 0)

    def test_perfect_data_at_the_mean_is_now_distinguishable_from_no_data(self) -> None:
        no_data = _recipe_2_chi2(np.full((1800, 2), np.nan))
        at_mean = _recipe_2_chi2(np.full((1800, 2), THEORETICAL_MEAN))
        assert no_data[0] == at_mean[0] == 0.0  # same chi2 ...
        assert no_data[1] != at_mean[1]  # ... different df, which is the whole point

    def test_the_coverage_bias_is_still_present_and_pinned(self) -> None:
        """The recipe's own formula tracks coverage, and §11 still computes it.

        ``W = Sum z / sqrt(900)`` divides by the nominal 900 while the sum spans only the
        measured seconds, so ``E[W^2] = k/900``. Amendment 2026-12-04 (second entry) keeps this
        formula beside the corrected ``W = Σz/√k`` and lets GCP's published values choose, so
        ``_recipe_2_chi2`` (the recipe's) must still carry the bias: this test fails if it is
        quietly corrected, which would leave check 2 with one formula under two names.
        """
        rng = np.random.default_rng(11)
        ratios = []
        for coverage in (1.0, 0.5):
            vals = []
            for _ in range(300):
                z = rng.normal(size=(900, 1)) * THEORETICAL_STD + THEORETICAL_MEAN
                if coverage < 1.0:
                    z[rng.random(900) > coverage, :] = np.nan
                chi2, df = _recipe_2_chi2(z)
                if df:
                    vals.append(chi2 / df)
            ratios.append(float(np.mean(vals)))
        full, half = ratios
        assert full == pytest.approx(1.0, abs=0.15)
        # Tracks coverage, not deviation. Recipe #1 is flat at 1.0 on the same arrays.
        assert half == pytest.approx(0.5, abs=0.15)


class TestCompositionDoesNotSaturate:
    """Both tails carry precision in log space; ``-inf`` was a reachable verdict.

    At N = 388 events only ten zero-scoring events (2.6%) drove the composite to
    ``-inf``, and ``chi2_600 = 0.0`` was exactly what the deflation tail returned.
    """

    def test_a_single_zero_scoring_event_does_not_produce_negative_infinity(self) -> None:
        value = composite_z([600.0, 0.0])
        assert math.isfinite(value)
        assert value == pytest.approx(-15.2099, abs=1e-3)

    def test_a_uniformly_deflated_event_set_stays_finite(self) -> None:
        value = composite_z([227186.0 / 388] * 388)
        assert math.isfinite(value)
        assert value == pytest.approx(-8.2936, abs=1e-3)

    def test_the_deflation_tail_is_monotone_rather_than_collapsed(self) -> None:
        """It fell 369.05 -> 0.0 between -7.5 and -8.0 sd, and stayed 0.0 at -20 sd."""
        df = 10800
        values = [
            chi2_to_equivalent_chi2_600(df + sd * math.sqrt(2 * df), df)
            # Extended to -31.0 sd (review finding L2): the collapse onset at df = 10800
            # is -31.6 sd, so a sweep ending at -20.0 sat entirely inside the working
            # range and the strictness added by V5 could not reach the boundary it was
            # written to defend.
            for sd in (-7.0, -7.5, -8.0, -20.0, -25.0, -31.0)
        ]
        assert all(v > 0.0 for v in values)
        # STRICT: `sorted(..., reverse=True)` is non-increasing, so a collapse to any
        # positive constant satisfied it — and a collapse to one value is exactly the
        # defect this test is named for. Measured: the lower-tail branch returning a
        # constant 1.0 passed this test (review finding V5, 2026-09-09). The sibling
        # `test_the_lower_tail_is_monotone_over_that_regime` already used the strict form.
        assert all(a > b for a, b in itertools.pairwise(values)), values

    def test_an_empty_event_set_is_still_nan(self) -> None:
        assert math.isnan(composite_z([]))


class TestRecipeRoutingIsCaseInsensitive:
    """The exact table matched case-sensitively while the regex table did not.

    An ``UNSUPPORTED`` route DROPS the event from ``chi2_600_values``, so one capital
    letter changed the event set the composite is computed over.
    """

    @pytest.mark.parametrize(
        "recipe",
        [
            "Stouffer Z Meanshift",
            "stouffer z meanshift",
            "STOUFFER Z MEANSHIFT",
            "Stouffer Z meanshift",
        ],
    )
    def test_recipe_1_routes_regardless_of_case(self, recipe: str) -> None:
        assert route_recipe(recipe) is RecipeKind.RECIPE_1

    @pytest.mark.parametrize(
        "recipe", ["Sum Variance (Sum block Z²)", "Sum Variance (Sum Block Z²)"]
    )
    def test_recipe_2_routes_regardless_of_case(self, recipe: str) -> None:
        assert route_recipe(recipe) is RecipeKind.RECIPE_2

    @pytest.mark.parametrize("recipe", ["", "   ", "Stouffer Z Meanshift.", "not a recipe"])
    def test_genuinely_unknown_strings_still_route_to_unsupported(self, recipe: str) -> None:
        assert route_recipe(recipe) is RecipeKind.UNSUPPORTED


# ---------------------------------------------------------------------------
# Seams round (2026-09-09) — S2, S4, S6, S8
# ---------------------------------------------------------------------------


class TestOutOfBoundColumnIsRequired:
    """S6 — a missing schema column silently swapped the two §8 arms.

    ``PARQUET_SCHEMA`` declares ``out_of_bound`` unconditionally and every producer writes
    it. The membership test this replaces read as "optional" and, on an archive lacking the
    column, made ``exclude_out_of_bound=True`` behave exactly like the retention arm — the
    §8 sensitivity pair collapsing to one arm with no error.
    """

    @staticmethod
    def _rows(n_oob: int, n_total: int) -> list[dict[str, object]]:
        return [
            {
                "timestamp": datetime(2000, 1, 1, 0, 0, s, tzinfo=timezone.utc),
                "egg_id": 1,
                "trial_sum": 150.0 if s < n_oob else 100.0,
                "out_of_bound": s < n_oob,
                "rotten": False,
            }
            for s in range(n_total)
        ]

    def test_the_two_arms_differ_when_the_column_is_present(self, tmp_path: Path) -> None:
        """The oracle: the arms MUST differ, or the test below proves nothing."""
        _write_synthetic_year_parquet(tmp_path, 2000, self._rows(5, 20))
        start = pd.Timestamp("2000-01-01T00:00:00Z")
        end = pd.Timestamp("2000-01-01T00:00:19Z")
        excluded, _ = _load_window_array(tmp_path, start, end, exclude_out_of_bound=True)
        retained, _ = _load_window_array(tmp_path, start, end, exclude_out_of_bound=False)
        assert int(np.isfinite(excluded).sum()) == 15
        assert int(np.isfinite(retained).sum()) == 20

    def test_an_archive_missing_the_column_raises_rather_than_silently_retaining(
        self, tmp_path: Path
    ) -> None:
        df = pd.DataFrame(self._rows(5, 20)).drop(columns=["out_of_bound"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        df["egg_id"] = df["egg_id"].astype("int32")
        df["trial_sum"] = df["trial_sum"].astype("float32")
        df["rotten"] = df["rotten"].astype("bool")
        schema = PARQUET_SCHEMA.remove(PARQUET_SCHEMA.get_field_index("out_of_bound"))
        pq.write_table(
            pa.Table.from_pandas(df, schema=schema, preserve_index=False),
            tmp_path / "2000.parquet",
        )
        with pytest.raises(ValueError, match="out_of_bound"):
            _load_window_array(
                tmp_path,
                pd.Timestamp("2000-01-01T00:00:00Z"),
                pd.Timestamp("2000-01-01T00:00:19Z"),
                exclude_out_of_bound=True,
            )


class TestRegistryConsistencyIsChecked:
    """S4 — the composite filtered on a convenience copy, not the authoritative field.

    ``EventRecord`` documents ``is_excluded`` as equal to ``include_status == "rejected"``,
    and three of its four constructors derive it. ``registry._event_from_json`` reads it
    from the file, so a hand-curated snapshot — which ``reproduce_stouffer_z`` itself calls
    "the live path" — could present an event as ``accepted`` and still drop it from the
    composite, with the authoritative field never consulted.
    """

    def test_an_inconsistent_row_is_refused_rather_than_silently_dropped(
        self, tmp_path: Path
    ) -> None:
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, 1, 0, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": 100.0,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for s in range(60)
            ],
        )
        window = (
            datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2000, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
        )
        good = _make_event(1, recipe="Stouffer Z Meanshift", windows=[window])
        # accepted by the authoritative field, excluded by the convenience copy
        inconsistent = replace(
            _make_event(2, recipe="Stouffer Z Meanshift", windows=[window]), is_excluded=True
        )
        registry = EventRegistry(events=(good, inconsistent))

        with pytest.raises(ValueError, match="include_status disagreeing with is_excluded"):
            reproduce_stouffer_z(processed_dir=tmp_path, registry=registry)

    def test_a_consistent_rejected_row_is_still_excluded_normally(self, tmp_path: Path) -> None:
        """The guard must not turn ordinary exclusion into an error."""
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, 1, 0, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": 100.0,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for s in range(60)
            ],
        )
        window = (
            datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2000, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
        )
        rejected = replace(
            _make_event(2, recipe="Stouffer Z Meanshift", windows=[window]),
            include_status="rejected",
            is_excluded=True,
        )
        registry = EventRegistry(
            events=(_make_event(1, recipe="Stouffer Z Meanshift", windows=[window]), rejected)
        )
        report = reproduce_stouffer_z(processed_dir=tmp_path, registry=registry)
        assert report.n_events_total == 1


class TestParseErrorsReachTheReport:
    """S2 — an unparsed registry row left no trace in any report field.

    ``n_events_total`` counts parsed rows; ``unsupported_recipe_events`` and
    ``excluded_events`` are built from parsed rows. So a row the parser could not read was
    invisible — contradicting the rule ``route_recipe`` quotes from spec §13 ("Do not
    silently drop events... Report all events; failures are diagnostic").
    """

    def test_the_report_carries_the_registrys_parse_errors(self, tmp_path: Path) -> None:
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, 1, 0, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": 100.0,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for s in range(60)
            ],
        )
        window = (
            datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2000, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
        )
        registry = EventRegistry(
            events=(_make_event(1, recipe="Stouffer Z Meanshift", windows=[window]),),
            parse_errors=(ParseError(row_index=7, raw_num="42", message="bespoke Begin cell"),),
        )
        report = reproduce_stouffer_z(processed_dir=tmp_path, registry=registry)
        assert report.parse_errors == ((7, "42", "bespoke Begin cell"),)
        # ...and it is genuinely invisible elsewhere, which is why the field was needed.
        assert report.n_events_total == 1
        assert report.excluded_events == [] and report.unsupported_recipe_events == []


class TestNoStatisticReasonsAreDistinct:
    """S8 — one string for three producer states, one of which HAS rows.

    A window whose every trial is §4.2 rotten-masked arrives as ``(0, 0)`` because
    ``pivot_table`` drops all-NaN columns, and was reported as "no parquet rows" — a
    pre-registered exclusion recorded as absent data.
    """

    @staticmethod
    def _window() -> tuple[datetime, datetime]:
        return (
            datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2000, 1, 1, 0, 0, 29, tzinfo=timezone.utc),
        )

    def test_a_fully_masked_window_is_not_reported_as_missing_data(self, tmp_path: Path) -> None:
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, 1, 0, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": float("nan"),  # rotten-masked by clean.py
                    "out_of_bound": False,
                    "rotten": True,
                }
                for s in range(30)
            ],
        )
        result = evaluate_event(
            _make_event(1, recipe="Stouffer Z Meanshift", windows=[self._window()]), tmp_path
        )
        assert result.excluded_reason is not None
        assert "no usable trial value" in result.excluded_reason
        assert "30 archived row(s)" in result.excluded_reason

    def test_a_window_outside_the_archive_still_reports_missing_rows(self, tmp_path: Path) -> None:
        """The archive must EXIST and simply not cover the window.

        This test used an empty `tmp_path`, so `_no_statistic_reason` short-circuited at
        `if not path.exists(): continue` and never reached the row filter that makes the
        distinction. Measured (review finding V2, 2026-09-09): replacing that filter with
        `rows += len(df)` left all 300 tests green, so the discriminating line was
        deletable — and with it gone, absent data is relabelled as a §4.2 exclusion, which
        is the S8 defect this class exists to close, running backwards.
        """
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    # Present, well-formed, and an HOUR after the event window.
                    "timestamp": datetime(2000, 1, 1, 1, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": 100.0,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for s in range(30)
            ],
        )
        result = evaluate_event(
            _make_event(1, recipe="Stouffer Z Meanshift", windows=[self._window()]), tmp_path
        )
        assert result.excluded_reason == "no parquet rows in event window(s)"

    def test_an_absent_archive_also_reports_missing_rows(self, tmp_path: Path) -> None:
        """The short-circuit path, kept now that the sibling covers the filter."""
        result = evaluate_event(
            _make_event(1, recipe="Stouffer Z Meanshift", windows=[self._window()]), tmp_path
        )
        assert result.excluded_reason == "no parquet rows in event window(s)"

    def test_an_event_with_no_windows_says_so(self, tmp_path: Path) -> None:
        result = evaluate_event(_make_event(1, recipe="Stouffer Z Meanshift", windows=[]), tmp_path)
        assert result.excluded_reason == "event has no time windows"


class TestRecipeStep6PreservesPValues:
    """Conformance round (2026-09-09) — recipe.html step 6, audited for the first time.

    `recipe.html` had never appeared in `test_provenance_audit.md` §12.1, so the authority
    every Phase-1 statistic answers to was outside the conformance audit entirely. Step 6
    claims the 600-df conversion gives "equivalent chi² on 600df (**p-values are
    identical**)". This checks that claim directly rather than trusting it.

    The end-to-end null calibration behind it (composite Z ~ N(0,1) across heterogeneous
    window lengths and egg rosters, 4,000 replicates in the tightest cell) is recorded in
    `docs/phase1_diagnostics.md` 2026-09-09 (second entry); it is a simulation and too slow
    to run per-commit. This test pins the exact algebraic claim that simulation rests on.
    """

    @pytest.mark.parametrize("df", [10, 60, 600, 3600, 10800])
    @pytest.mark.parametrize("ratio", [0.2, 0.5, 1.0, 1.5, 2.0, 3.0])
    def test_the_conversion_preserves_the_upper_tail_p_value(self, df: int, ratio: float) -> None:
        chi2 = ratio * df
        p_in = float(stats.chi2.sf(chi2, df))
        converted = chi2_to_equivalent_chi2_600(chi2, df)
        p_out = float(stats.chi2.sf(converted, COMPOSITE_DF_PER_EVENT))
        if p_in <= 0.0:
            pytest.skip("input past the float floor; saturation is documented, not p-preserving")
        if p_in >= 1.0:
            # LOWER tail: `sf` has saturated to exactly 1.0, so there is no p left to
            # preserve and `p_out == approx(p_in)` accepts any value in roughly [0, 400].
            # SIX of these thirty cells are in that state and asserted nothing — a
            # hardcoded `converted = 0.0` passed them (review finding V1, 2026-09-09;
            # the count read "seven" until L6 recounted it). What the branch actually
            # delivers is CDF preservation, asserted in log space.
            log_in = float(stats.chi2.logcdf(chi2, df))
            log_out = float(stats.chi2.logcdf(converted, COMPOSITE_DF_PER_EVENT))
            if log_in == float("-inf"):
                # ...and in 3 of those 6, `logcdf` underflows on BOTH sides, so
                # `approx(-inf) == -inf` accepted the very `converted = 0.0` the fix was
                # written to reject (review finding L4). There is genuinely nothing to
                # assert at float precision here: skip explicitly rather than pass
                # vacuously, which is what the upper-tail branch already does.
                pytest.skip("logcdf underflows on both sides; no representable claim")
            assert log_out == pytest.approx(log_in, rel=1e-6)
            return
        assert p_out == pytest.approx(p_in, rel=1e-9)

    def test_the_conversion_is_strictly_monotone_where_it_is_not_saturated(self) -> None:
        """The property that makes it a re-expression rather than a re-ranking.

        More evidence must not convert to less. Stops below the documented saturation
        onset (chi²/df ≈ 4.977 at df = 600), past which the transform is deliberately
        many-to-one.
        """
        previous = -1.0
        for ratio in [0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0, 4.9]:
            current = chi2_to_equivalent_chi2_600(ratio * 600, 600)
            assert current > previous, f"not monotone at chi2/df={ratio}"
            previous = current

    def test_the_upper_tail_saturation_is_where_the_record_says_it_is(self) -> None:
        """Pins the disclosed limit, so it cannot move silently in either direction.

        `E5 · record · latent`: past `p < 5e-324` distinguishable inputs collapse to one
        value. Unreachable for real data — onset is ~69 sd above the null mean at df = 600
        — but the claim is now checked rather than asserted.
        """
        cap = float(stats.chi2.isf(5e-324, COMPOSITE_DF_PER_EVENT))
        assert chi2_to_equivalent_chi2_600(4.0 * 600, 600) < cap
        for ratio in (5.0, 6.0, 8.0, 12.0):
            assert chi2_to_equivalent_chi2_600(ratio * 600, 600) == pytest.approx(cap)


class TestCompositeZTailsDoNotSaturate:
    """Mutation campaign (2026-09-09) — the fallbacks had no test, and adjudicating why
    corrected a claim I had just written.

    `composite_z` gained two log-space branches on 2026-09-09 so it would stop returning
    ±inf. The campaign killed neither `p <= 0.0` -> `p < 0.0` nor `-> p >= 0.0`. My first
    reading was that the second was a real gap; it is **not**, and the measurement says so:

    * `-ndtri_exp(logsf(x))` is algebraically `norm.isf(sf(x))`, which is `norm.ppf(cdf(x))`
      — **one formula under three names**. And `logsf` keeps full precision exactly where
      `sf` saturates to 1.0 (measured: `logsf = -4.26e-17` at total 2400, df 3000). So the
      "upper" branch computes the LOWER tail just as accurately as the dedicated branch:
      the two routes agree to 1e-6 at totals 2400, 2000 and 1000.
    * Therefore both mutants at that line are **provably equivalent**, and the `p >= 1.0`
      branch is *redundant* rather than load-bearing. Left in place — it is correct, and it
      documents the intent — but it is recorded here as redundant so nobody later mistakes
      its survival for a test gap.
    * The upper tail cannot be rescued at all: `sf` and `logsf` underflow **together** at
      total ~7000 on df 3000, so when `p <= 0.0` fires, `logsf` is already `-inf`. That is
      the precise reason behind the docstring's "the UPPER tail is not [fixed]" — there is
      no headroom to rescue it in.

    What IS load-bearing, and what these tests pin, is that the lower tail returns real
    numbers at all: Z from **-8.32 at total 2400 to -35.99 at total 1000**, where the
    pre-fix `norm.isf(p)` path returned `-inf` for every one of them.
    """

    DF_PER = COMPOSITE_DF_PER_EVENT

    def test_the_lower_tail_returns_finite_z_where_plain_sf_saturates_to_one(self) -> None:
        """The pre-fix path is `norm.isf(sf)`; at these inputs `sf` is exactly 1.0."""
        n = 5
        for total, expected in ((2400.0, -8.32), (2000.0, -14.70), (1000.0, -35.99)):
            assert float(stats.chi2.sf(total, self.DF_PER * n)) == 1.0, "not the lower tail"
            assert float(stats.norm.isf(1.0)) == float("-inf"), "pre-fix path did not saturate"
            z = composite_z([total / n] * n)
            assert math.isfinite(z), f"composite_z saturated at total={total}"
            assert z == pytest.approx(expected, abs=0.01)

    def test_the_lower_tail_is_monotone_over_that_regime(self) -> None:
        """More deflation must read as more negative, not as one saturated value.

        This is the property the pre-fix code lost: every input past the floor returned the
        same `-inf`, so a mildly deflated archive and a catastrophically deflated one were
        indistinguishable.
        """
        n = 5
        previous = 0.0
        for total in (2600.0, 2400.0, 2200.0, 2000.0, 1500.0, 1000.0):
            z = composite_z([total / n] * n)
            assert z < previous, f"not monotone at total={total}"
            previous = z

    def test_the_two_tail_routes_agree_where_both_are_defined(self) -> None:
        """Pins the equivalence argument above, so it cannot silently stop being true."""
        df = self.DF_PER * 5
        for total in (2400.0, 2000.0, 1000.0):
            upper_route = -float(ndtri_exp(float(stats.chi2.logsf(total, df))))
            lower_route = float(ndtri_exp(float(stats.chi2.logcdf(total, df))))
            assert upper_route == pytest.approx(lower_route, rel=1e-6)

    def test_the_upper_tail_saturation_point_is_where_both_representations_die(
        self,
    ) -> None:
        """Pins the equivalence argument, so it cannot silently stop being true.

        If a future scipy extends `logsf` past the point `sf` underflows, this fails — and
        at that moment the upper tail becomes rescuable and the equivalence above lapses.
        """
        n, df = 5, self.DF_PER * 5
        # Just inside: both finite, and composite_z is finite.
        assert float(stats.chi2.sf(6800.0, df)) > 0.0
        assert math.isfinite(composite_z([6800.0 / n] * n))
        # Just past: sf and logsf die together, so the branch cannot rescue anything.
        assert float(stats.chi2.sf(7000.0, df)) == 0.0
        assert not math.isfinite(float(stats.chi2.logsf(7000.0, df)))


class TestPhase1DefaultsAndEventSet:
    """Mutation campaign (2026-09-09) — four survivors that move a reported number.

    All four are in `reproduce_stouffer_z`/`evaluate_event`, the §11 gate's own path, and
    none was covered: the suite exercises both §8 arms by passing the flag explicitly, and
    the cutoff filter by passing dates that make `max` and `min` agree.
    """

    @staticmethod
    def _archive(tmp_path: Path, n_oob: int = 5, n: int = 60) -> None:
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, 1, 0, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": 150.0 if s < n_oob else 100.0,
                    "out_of_bound": s < n_oob,
                    "rotten": False,
                }
                for s in range(n)
            ],
        )

    @staticmethod
    def _window() -> tuple[datetime, datetime]:
        return (
            datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
            datetime(2000, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
        )

    def test_the_phase1_default_is_the_exclusion_arm(self, tmp_path: Path) -> None:
        """`exclude_out_of_bound=True` is the DEFAULT, not merely an available option.

        Round 4 (S6) established the two §8 arms give different numbers; nothing pinned
        which one runs when the caller says nothing. Flipping the default silently moves
        the §11 reproduction onto the retention arm — and `validate.py` states why it must
        not: "the reproduction must match GCP's published removal".
        """
        self._archive(tmp_path)
        event = _make_event(1, recipe="Stouffer Z Meanshift", windows=[self._window()])

        default = evaluate_event(event, tmp_path)
        excluded = evaluate_event(event, tmp_path, exclude_out_of_bound=True)
        retained = evaluate_event(event, tmp_path, exclude_out_of_bound=False)

        # The oracle: the arms must actually differ, or this pins nothing.
        assert excluded.chi2_raw != pytest.approx(retained.chi2_raw)
        assert default.chi2_raw == pytest.approx(excluded.chi2_raw)
        assert default.df_raw == excluded.df_raw

    def test_the_gate_default_is_the_exclusion_arm_too(self, tmp_path: Path) -> None:
        """Same claim one level up, where the §11 number is actually produced."""
        self._archive(tmp_path)
        registry = EventRegistry(
            events=(_make_event(1, recipe="Stouffer Z Meanshift", windows=[self._window()]),)
        )
        default = reproduce_stouffer_z(processed_dir=tmp_path, registry=registry)
        excluded = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, exclude_out_of_bound=True
        )
        retained = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, exclude_out_of_bound=False
        )
        assert default.z_value != pytest.approx(retained.z_value)
        assert default.z_value == pytest.approx(excluded.z_value)

    def test_the_cutoff_filter_uses_the_last_window_not_the_first(self, tmp_path: Path) -> None:
        """Kills `max` -> `min` on the `through_date` filter.

        An event straddling the cutoff — first window before it, last window after — must
        be EXCLUDED. With `min` it is admitted, which changes the event set of the
        2004-09-08 waypoint reproduction and therefore its Z.
        """
        _write_synthetic_year_parquet(
            tmp_path,
            2000,
            [
                {
                    "timestamp": datetime(2000, 1, d, 0, 0, s, tzinfo=timezone.utc),
                    "egg_id": 1,
                    "trial_sum": 100.0,
                    "out_of_bound": False,
                    "rotten": False,
                }
                for d in (1, 20)
                for s in range(60)
            ],
        )
        straddling = _make_event(
            1,
            recipe="Stouffer Z Meanshift",
            windows=[
                (
                    datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                    datetime(2000, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
                ),
                (
                    datetime(2000, 1, 20, 0, 0, 0, tzinfo=timezone.utc),
                    datetime(2000, 1, 20, 0, 0, 59, tzinfo=timezone.utc),
                ),
            ],
        )
        registry = EventRegistry(events=(straddling,))
        report = reproduce_stouffer_z(
            processed_dir=tmp_path, registry=registry, through_date=date(2000, 1, 10)
        )
        assert report.n_events_total == 0, "an event ending after the cutoff was admitted"

    def test_excluded_events_are_recorded_and_counted(self, tmp_path: Path) -> None:
        """Kills the dropped `excluded.append(...)` and `len(unsupported) + len(excluded)`.

        Spec §13, quoted in `route_recipe`: "Do not silently drop events... Report all
        events; failures are diagnostic." The list and the count are that report.
        """
        # No archive at all, so the event routes but yields no statistic.
        (tmp_path / "empty").mkdir()
        registry = EventRegistry(
            events=(_make_event(7, recipe="Stouffer Z Meanshift", windows=[self._window()]),)
        )
        report = reproduce_stouffer_z(processed_dir=tmp_path / "empty", registry=registry)
        assert report.excluded_events == [(7, "no parquet rows in event window(s)")]
        assert report.n_events_excluded == 1
        assert report.n_events_supported == 0


class TestRecipe15SignInvarianceIsExhaustive:
    """L8 — the module docstring cited a 2^6 sweep that did not exist.

    `validate.py`'s Recipe #1.5 bullet said the flip "provably changes nothing (verified
    exhaustively over all 2^6 sign patterns on a fixture with missing seconds)". The claim
    is TRUE — measured, max |chi2 - chi2_unsigned| = 0.0 over all 64 patterns — but the
    verification existed in neither the tests nor `phase1_diagnostics.md`, which described
    only "two unit tests ... one uniform, one mixed-sign", neither with a missing second.

    Under `measurement-record-discipline` a measured run that steered a claim belongs in
    the record. This is that run, made re-runnable, so the docstring now points at
    something.
    """

    def test_all_64_sign_patterns_give_the_identical_chi2_with_missing_seconds(
        self,
    ) -> None:
        n_seconds, n_eggs = 6, 4
        rng = np.random.default_rng(20260909)
        trial = 100.0 + rng.normal(0.0, math.sqrt(50.0), size=(n_seconds, n_eggs))
        # Missing seconds are the case the docstring specifically claimed to cover, and
        # the case the two pre-existing tests did not have: a NaN changes the per-second
        # valid count, so the Stouffer denominator differs row to row.
        trial[1, 2] = np.nan
        trial[4, :] = np.nan  # a wholly absent second — contributes to neither chi2 nor df

        unsigned_chi2, unsigned_df = _recipe_1_chi2(trial)
        assert unsigned_df == n_seconds - 1, "the all-NaN second must not count toward df"

        seen = set()
        for bits in itertools.product((-1.0, 1.0), repeat=n_seconds):
            signs = np.array(bits, dtype=np.float64)
            chi2, df = _recipe_1_chi2(trial, sign_per_second=signs)
            assert df == unsigned_df
            assert chi2 == pytest.approx(unsigned_chi2, rel=1e-15, abs=0.0)
            seen.add(bits)
        assert len(seen) == 2**n_seconds == 64


class TestCompositeZIsNeverInfinite:
    """L1 — `composite_z` propagated a bare ±inf; its sibling's clamp was never copied.

    `chi2_to_equivalent_chi2_600` clamps both of its log-space routes at `5e-324`.
    `composite_z` clamped neither, so `ndtri_exp(-inf)` propagated — while the docstring
    written the same morning claimed the ceiling "stays at Z ~ 38.44".

    What made it reachable rather than theoretical is that the sibling MANUFACTURES the
    input: every event deflated past its own floor returns exactly 19.29972239093449, so
    identical values accumulate. Measured at N = 388 events: 10 floor-scoring events give
    -8.58 and 20 give -17.31 — but 50 (12.9%) gave `-inf`. The docstring's own "only 10
    events" scenario was not fixed by the round-3 log-space work, it was relocated.
    """

    FLOOR = 19.29972239093449  # chi2_to_equivalent_chi2_600(0.0, df) for any df

    def test_the_conversion_floor_is_what_this_class_claims(self) -> None:
        """The oracle: if the sibling's floor moved, the scenario below would be fiction."""
        assert chi2_to_equivalent_chi2_600(0.0, 55) == pytest.approx(self.FLOOR)
        assert chi2_to_equivalent_chi2_600(0.0, 10800) == pytest.approx(self.FLOOR)

    @pytest.mark.parametrize("k", [10, 20, 50, 100, 388])
    def test_floor_scoring_events_never_drive_the_composite_to_minus_infinity(self, k: int) -> None:
        values = [self.FLOOR] * k + [600.0] * (388 - k)
        z = composite_z(values)
        assert math.isfinite(z), f"{k} floor-scoring events of 388 gave {z}"
        assert z >= -38.47

    def test_an_extreme_upper_tail_is_clamped_not_infinite(self) -> None:
        z = composite_z([4000.0] * 5)
        assert math.isfinite(z)
        assert z <= 38.47

    def test_the_clamp_is_the_documented_ceiling(self) -> None:
        """`ndtri_exp(LOG_P_FLOOR)` is the +-38.44 the docstring had been claiming."""
        assert float(ndtri_exp(LOG_P_FLOOR)) == pytest.approx(-38.4674, abs=1e-3)
        assert composite_z([1e9] * 5) == pytest.approx(-float(ndtri_exp(LOG_P_FLOOR)))

    def test_ordinary_composites_are_untouched_by_the_clamp(self) -> None:
        """The clamp must bind only at saturation, or it would move reported numbers."""
        assert composite_z([600.0] * 10) == pytest.approx(0.006086, abs=1e-5)
        assert composite_z([700.0] * 10) == pytest.approx(
            float(stats.norm.isf(float(stats.chi2.sf(7000.0, 6000))))
        )


def _z_of(chi2: float, df: int) -> float:
    """One event's Z from a raw χ² on ``df``, the route check 2 reads (recipe steps 6 and 7)."""
    return composite_z([chi2_to_equivalent_chi2_600(chi2, df)])


class TestRecipe2BothFormulas:
    """§11's two Recipe #2 formulas, each on its own source's df (amendments 2026-12-04, second
    entry, and 2026-12-08, fourth entry).

    Oracles: the closed forms of each formula on constant trial values; ``E[W²] = 1`` for
    ``Σz/√k`` over ``k`` independent standard normal scores; the dfs counted by hand from the
    amendment's rule (the recipe's ``blocks × regs``, Eq. 4.1's cells with ``k ≥ 1``); and the
    amendment's own figures on round 11's synthetic array.
    """

    def test_the_formulas_agree_to_the_bit_on_complete_blocks(self) -> None:
        """On a complete block ``k = 900``, so the two are the same arithmetic and both dfs are
        the 3 × 4 cells."""
        rng = np.random.default_rng(3)
        trial_sums = rng.binomial(200, 0.5, size=(2700, 4)).astype(np.float64)
        both = _recipe_2_chi2_both(trial_sums)
        assert both.recipe == both.corrected
        assert both.recipe_df == both.corrected_df == 3 * 4
        assert (both.recipe, both.recipe_df) == _recipe_2_chi2(trial_sums)

    def test_each_formula_matches_its_closed_form_on_a_partial_block(self) -> None:
        """450 measured seconds of z = √2 in one block: Σz = 450√2.

        The recipe's W² = (450√2)²/900 = 450; Eq. 4.1's W² = (450√2)²/450 = 900. One cell with
        a measured second: one df under each.
        """
        trial_sums = np.full((900, 1), np.nan)
        trial_sums[:450, 0] = THEORETICAL_MEAN + 10.0  # z = 10/√50 = √2
        both = _recipe_2_chi2_both(trial_sums)
        assert both.recipe == pytest.approx(450.0, rel=1e-12)
        assert both.corrected == pytest.approx(900.0, rel=1e-12)
        assert (both.recipe_df, both.corrected_df) == (1, 1)

    def test_an_empty_cell_counts_in_the_recipes_df_and_not_in_eq_41s(self) -> None:
        """Two blocks, two eggs; egg 2 measures nothing in block 2 and z = √2 in block 1.

        By hand: egg 1 is 900 seconds at the mean in each block (W = 0); egg 2's block 1 has
        W² = (900√2)²/900 = 1,800 under both. Its block 2 is the recipe's empty cell, W = 0 and
        one df: the recipe's df is 2 blocks × 2 regs = 4, Eq. 4.1's the 3 cells holding a second.
        """
        trial_sums = np.full((1800, 2), THEORETICAL_MEAN)
        trial_sums[:900, 1] = THEORETICAL_MEAN + 10.0
        trial_sums[900:, 1] = np.nan
        both = _recipe_2_chi2_both(trial_sums)
        assert both.recipe == both.corrected == pytest.approx(1800.0, rel=1e-12)
        assert (both.recipe_df, both.corrected_df) == (4, 3)

    def test_an_egg_with_no_measured_second_is_not_a_reg(self) -> None:
        """``recipe.html``'s regs are the eggs that measured a second: an all-NaN column adds no
        df to either formula, so an all-NaN window still has none (``TestRecipe2CountsData
        NotShape``)."""
        trial_sums = np.full((1800, 3), THEORETICAL_MEAN)
        trial_sums[:, 2] = np.nan
        both = _recipe_2_chi2_both(trial_sums)
        assert (both.recipe_df, both.corrected_df) == (4, 4)

    def test_round_11s_dark_hour_reads_as_the_amendment_records(self) -> None:
        """Amendment 2026-12-08 (fourth entry): on "the finder's synthetic array (three hours,
        four eggs, seed 7 ...), one egg dark for the last hour gives χ² 40.7491 under both
        formulas. The recipe's formula reads Z −0.712 at df 48, and Eq. 4.1's reads −0.284 at
        df 44." The array is the finder's (``.review-wip/R11/review_conformance.md``, F1)."""
        x = np.random.default_rng(7).binomial(200, 0.5, size=(10800, 4)).astype(float)
        x[7200:10800, 3] = np.nan
        both = _recipe_2_chi2_both(x)
        assert both.recipe == both.corrected
        assert round(both.recipe, 4) == 40.7491
        assert (both.recipe_df, both.corrected_df) == (48, 44)
        assert round(_z_of(both.recipe, both.recipe_df), 3) == -0.712
        assert round(_z_of(both.corrected, both.corrected_df), 3) == -0.284

    def test_round_11s_one_dark_egg_block_reads_as_the_amendment_records(self) -> None:
        """The same entry: "One egg-block at k = 0 gives −0.201 at df 48 and −0.097 at df 47",
        and under the recipe "an egg-block going from 1 measured second to 0 moves Z by about
        1e-4 (−0.2005 to −0.2006)"."""
        base = np.random.default_rng(7).binomial(200, 0.5, size=(10800, 4)).astype(float)
        k0 = base.copy()
        k0[9900:10800, 3] = np.nan
        k1 = k0.copy()
        k1[10799, 3] = base[10799, 3]
        zero, one = _recipe_2_chi2_both(k0), _recipe_2_chi2_both(k1)
        assert (zero.recipe_df, zero.corrected_df) == (48, 47)
        assert round(_z_of(zero.recipe, zero.recipe_df), 3) == -0.201
        assert round(_z_of(zero.corrected, zero.corrected_df), 3) == -0.097
        assert round(_z_of(one.recipe, one.recipe_df), 4) == -0.2005
        assert round(_z_of(zero.recipe, zero.recipe_df), 4) == -0.2006

    def test_the_corrected_formula_is_flat_in_coverage(self) -> None:
        """The recipe's tracks coverage (χ²/df ≈ k/900); Eq. 4.1's stays at 1."""
        rng = np.random.default_rng(12)
        for coverage in (0.5, 0.1):
            recipe_ratio, corrected_ratio = [], []
            for _ in range(300):
                z = rng.normal(size=(900, 1)) * THEORETICAL_STD + THEORETICAL_MEAN
                z[rng.random(900) > coverage, :] = np.nan
                both = _recipe_2_chi2_both(z)
                if both.recipe_df:
                    recipe_ratio.append(both.recipe / both.recipe_df)
                    corrected_ratio.append(both.corrected / both.corrected_df)
            assert float(np.mean(corrected_ratio)) == pytest.approx(1.0, abs=0.15)
            assert float(np.mean(recipe_ratio)) == pytest.approx(coverage, abs=0.1)


class TestRecipe2ClockTimeBlocks:
    """Recipe #2's blocks are 900-second intervals of clock time, through ``evaluate_event``.

    Until amendment 2026-12-04 (second entry) the blocks were cut from the rows the archive
    held, so a gap joined the seconds on either side of it into one block.
    """

    base = datetime(2010, 3, 1, tzinfo=timezone.utc)

    def _rows(self, seconds: Iterable[int], trial: float = 110.0) -> list[dict[str, object]]:
        return [
            {
                "timestamp": self.base + pd.Timedelta(seconds=second),
                "egg_id": 1,
                "trial_sum": trial,
                "out_of_bound": False,
                "rotten": False,
            }
            for second in seconds
        ]

    def _event(self, seconds: int) -> EventRecord:
        end = self.base + pd.Timedelta(seconds=seconds - 1)
        return _make_event(31, recipe="Sum Variance", windows=[(self.base, end)])

    def test_a_gap_is_not_joined_into_one_block(self, tmp_path: Path) -> None:
        """An 1,800-second window holding seconds 0–99 and 1,000–1,799, every z = √2.

        Clock time: block 1 has k = 100, block 2 has k = 800, so the recipe's χ² is
        2(100² + 800²)/900 on 2 df and the corrected one 2(100 + 800). Cut by rows, the 900
        held seconds made one complete block, χ² = 2·900²/900 = 1,800 on 1 df.
        """
        _write_synthetic_year_parquet(tmp_path, 2010, self._rows([*range(100), *range(1000, 1800)]))
        evaluation = evaluate_event(self._event(1800), tmp_path)
        assert evaluation.kind is RecipeKind.RECIPE_2
        assert evaluation.df_raw == 2
        assert evaluation.recipe_2_corrected_df == 2
        assert evaluation.chi2_raw == pytest.approx(2 * (100**2 + 800**2) / 900, rel=1e-12)
        assert evaluation.recipe_2_corrected_chi2_600 == pytest.approx(
            chi2_to_equivalent_chi2_600(2.0 * 900, 2), rel=1e-12
        )
        assert evaluation.dropped_seconds == 0

    def test_a_window_that_is_not_whole_blocks_drops_its_tail_and_says_so(
        self, tmp_path: Path
    ) -> None:
        """1,000 complete seconds: one block of 900, and 100 seconds dropped and counted."""
        _write_synthetic_year_parquet(tmp_path, 2010, self._rows(range(1000)))
        evaluation = evaluate_event(self._event(1000), tmp_path)
        assert evaluation.df_raw == 1
        assert evaluation.chi2_raw == pytest.approx(2 * 900**2 / 900, rel=1e-12)
        assert evaluation.dropped_seconds == 100

    def _egg_rows(
        self, egg: int, seconds: Iterable[int], trial: float = 110.0, *, oob: bool = False
    ) -> list[dict[str, object]]:
        return [{**row, "egg_id": egg, "out_of_bound": oob} for row in self._rows(seconds, trial)]

    def _windows_event(self, *windows: tuple[int, int]) -> EventRecord:
        """A Recipe #2 event over ``[first, last]`` seconds from :attr:`base`, each window."""
        return _make_event(
            33,
            recipe="Sum Variance",
            windows=[
                (self.base + pd.Timedelta(seconds=a), self.base + pd.Timedelta(seconds=b))
                for a, b in windows
            ],
        )

    def test_each_formula_takes_its_own_df_through_evaluate_event(self, tmp_path: Path) -> None:
        """Amendment 2026-12-08 (fourth entry), at the call site. Two eggs over 1,800 seconds,
        every trial 100.5, so z = 0.5/√50; egg 2 measures only block 1.

        By hand: three cells hold 900 seconds, each W² = 900 z² = 4.5, so χ² = 13.5 under both;
        egg 2's block 2 is the recipe's empty cell. The recipe's df is 2 blocks × 2 regs = 4,
        Eq. 4.1's the 3 cells holding a second, and each χ² goes to 600 df on its own. The value
        is near the mean so that neither p underflows: at z = √2 both χ² saturate the 600-df
        conversion and the two dfs give one value (``docs/testing_instructions.md``, saturated
        fixtures).
        """
        rows = self._egg_rows(1, range(1800), 100.5) + self._egg_rows(2, range(900), 100.5)
        _write_synthetic_year_parquet(tmp_path, 2010, rows)
        evaluation = evaluate_event(self._windows_event((0, 1799)), tmp_path)
        assert (evaluation.df_raw, evaluation.recipe_2_corrected_df) == (4, 3)
        assert evaluation.chi2_raw == pytest.approx(13.5, rel=1e-6)
        by_recipe, by_eq41 = (chi2_to_equivalent_chi2_600(13.5, df) for df in (4, 3))
        assert abs(by_recipe - by_eq41) > 1.0  # the two dfs are told apart at this χ²
        assert evaluation.chi2_600_equivalent == pytest.approx(by_recipe, rel=1e-6)
        assert evaluation.recipe_2_corrected_chi2_600 == pytest.approx(by_eq41, rel=1e-6)

    def test_an_egg_measured_only_in_a_dropped_part_block_is_a_reg(self, tmp_path: Path) -> None:
        """ "the eggs are those that measured at least one second in the event's windows": egg 2
        measures seconds 950–999 of a 1,000-second window, in the 100 seconds cut from its end.
        It is a reg, so the one whole block's recipe df is 1 × 2; Eq. 4.1 has one cell with a
        second."""
        rows = self._egg_rows(1, range(1000)) + self._egg_rows(2, range(950, 1000))
        _write_synthetic_year_parquet(tmp_path, 2010, rows)
        evaluation = evaluate_event(self._windows_event((0, 999)), tmp_path)
        assert (evaluation.df_raw, evaluation.recipe_2_corrected_df) == (2, 1)
        assert evaluation.dropped_seconds == 100

    @pytest.mark.parametrize("second_window", ["values_removed", "no_row"])
    def test_a_window_no_egg_measured_keeps_its_blocks_in_the_recipes_df(
        self, tmp_path: Path, second_window: str
    ) -> None:
        """Two 900-second windows; egg 1 measures every second of the first, z = √2. In the
        second every value is removed (out of bound, which check 2 removes), or the archive holds
        no row. Either way its block is the recipe's empty cell: W = 0 and one df. By hand the
        recipe's df is 2 blocks × 1 reg = 2 and Eq. 4.1's is 1, and χ² is 1,800 under both. Until
        2026-12-08 the second window was left out, block and all."""
        rows = self._egg_rows(1, range(900))
        if second_window == "values_removed":
            rows += self._egg_rows(1, range(3600, 4500), 150.0, oob=True)
        _write_synthetic_year_parquet(tmp_path, 2010, rows)
        evaluation = evaluate_event(self._windows_event((0, 899), (3600, 4499)), tmp_path)
        assert (evaluation.df_raw, evaluation.recipe_2_corrected_df) == (2, 1)
        assert evaluation.chi2_raw == pytest.approx(1800.0, rel=1e-12)
        assert evaluation.recipe_2_corrected_chi2_600 == pytest.approx(
            chi2_to_equivalent_chi2_600(1800.0, 1), rel=1e-12
        )

    def test_measured_seconds_only_in_dropped_part_blocks_give_no_statistic(
        self, tmp_path: Path
    ) -> None:
        """Every measured second lies in the 100 seconds cut from the window's end: the recipe
        would read χ² = 0 on one df, and Eq. 4.1 has no Z_B. §11's reason (iii): the windows give
        the computation nothing to work on."""
        _write_synthetic_year_parquet(tmp_path, 2010, self._egg_rows(1, range(950, 1000)))
        evaluation = evaluate_event(self._windows_event((0, 999)), tmp_path)
        assert evaluation.chi2_600_equivalent is None
        assert evaluation.excluded_reason is not None

    def test_a_row_off_the_whole_second_grid_is_refused(self, tmp_path: Path) -> None:
        rows = self._rows(range(900))
        rows.append({**rows[0], "timestamp": self.base + pd.Timedelta(milliseconds=500)})
        _write_synthetic_year_parquet(tmp_path, 2010, rows)
        with pytest.raises(ValueError):
            evaluate_event(self._event(900), tmp_path)

    def test_recipe_1_is_not_put_on_the_clock_grid(self, tmp_path: Path) -> None:
        """Recipe #1 reads the seconds held, byte-identical to before: the same gap fixture."""
        _write_synthetic_year_parquet(tmp_path, 2010, self._rows([*range(100), *range(1000, 1800)]))
        event = _make_event(
            32,
            recipe="Stouffer Z Meanshift",
            windows=[(self.base, self.base + pd.Timedelta(seconds=1799))],
        )
        evaluation = evaluate_event(event, tmp_path)
        assert evaluation.chi2_raw == _recipe_1_chi2(np.full((900, 1), 110.0))[0]
        assert evaluation.df_raw == 900
        assert evaluation.recipe_2_corrected_chi2_600 is None
