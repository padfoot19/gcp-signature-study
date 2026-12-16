"""Tests for :mod:`gcpsig.controls.runners.phase4_enrichment_control` (§6.8.5, amended 2026-09-26).

Covered: the score-level Type-I blocks and their per-replicate streams; the arm, cross-check and
fidelity readers, each shown able to fail on the conjunct it owns; the (b) placements, pinned to
the aggregate's own overlap rule and shown to detect where aligned and stay null where not; the
composition's three-valued (a) and its stand-in flag; and the verdict read by the real lock-in
aggregator. Grids are 150 days (the smallest on which p < 0.01 is reachable is 101) and counts are
small; production counts are the module's constants, pinned against the amendment.
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    EventWindow,
    _event_grid_indices,
    box_pierce,
    build_aggregate_score_field,
    daily_means,
    empty_days,
)
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_fields import (
    STRUCTURED_MODELS,
    WINDOWS_PER_DAY,
    ControlGrid,
    StructureResponse,
    null_substrate_scores,
    production_keep_mask,
    score_frame,
    structure_covariates,
    structured_scores,
)
from gcpsig.controls.runners import phase4_enrichment_control as control
from gcpsig.controls.runners.aggregator import aggregate_verdicts
from gcpsig.controls.runners.phase4_enrichment_control import (
    CONTROL_ID,
    SCAN_ARCHIVE_STREAM,
    TYPE_I_ARM_SIZE,
    TYPE_I_ARMS,
    TYPE_I_FAMILY_SIZE,
    DiurnalityResult,
    KnnCrossCheck,
    PositiveControlResult,
    ScanFidelity,
    ScanRecall,
    TypeIArm,
    binomial_fail_at,
    central_position,
    compose_phase4_enrichment_control,
    diurnality_from_field,
    event_positions,
    events_digest,
    knn_crosscheck,
    part_streams,
    phase4_positive_block,
    phase4_type_i_block,
    positive_control,
    present_parts,
    recall_placements,
    run_phase4_enrichment_control,
    scan_fidelity,
    scan_recall,
    type_i_arm,
    write_phase4_enrichment_control_verdict,
)

# The gate is read on the pre-registration with no R recorded, whatever its header says today
# (``tests/conftest.py``, ``gate_before_r``): the verdicts here are made up, and tied to no commit.
pytestmark = pytest.mark.usefixtures("gate_before_r")

UTC = timezone.utc
GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 150)
RESPONSE = StructureResponse(
    variance=0.05, variance_sq=0.01, mean=0.05, mean_sq=0.01, lag=0.05, lag_sq=0.01
)
_FIXED = datetime(2026, 9, 26, tzinfo=UTC)


def _uniform_response(b: float) -> StructureResponse:
    return StructureResponse(variance=b, variance_sq=b, mean=b, mean_sq=b, lag=b, lag_sq=b)


def _ts(day: int, hour: int, minute: int = 0) -> pd.Timestamp:
    return pd.Timestamp(GRID.start) + pd.Timedelta(days=day, hours=hour, minutes=minute)


#: 35 one-hour events, one every four days at a varying hour; event 7 has two windows.
EVENTS: tuple[EventWindow, ...] = (
    *(
        EventWindow(i, _ts(3 + 4 * i, (5 * i) % 24), _ts(3 + 4 * i, (5 * i) % 24, 60))
        for i in range(35)
    ),
    EventWindow(7, _ts(32, 20), _ts(32, 21)),
)


def _field(scores: np.ndarray, keep: np.ndarray | None = None) -> Any:
    keep = np.ones(GRID.n_windows, dtype=bool) if keep is None else keep
    return build_aggregate_score_field(
        score_frame(GRID, scores, keep), start_date=GRID.start, end_date=GRID.end
    )


# ------------------------------------------------------------------------------------- constants


class TestRegisteredConstants:
    """Oracle: docs/amendments.md 2026-09-25 (eighth entry) and 2026-09-26."""

    def test_counts_and_cuts(self) -> None:
        assert control._ALPHA_TYPE_I == AGGREGATE_P_THRESHOLD == 0.01
        assert control.TYPE_I_REPLICATES == 9_900
        assert (control.KNN_CROSSCHECK_REPLICATES, control.KNN_CROSSCHECK_FAIL_AT) == (1_000, 22)
        assert (control.FIDELITY_REPLICATES, control.FIDELITY_MAX_LAG_DAYS) == (3, 7)
        assert (control.FIDELITY_BAND, control.FIDELITY_SINGLE_BAND) == (38.94, 18.42)
        assert control.POSITIVE_REPLICATES == 800

    def test_every_arm_and_placement_has_its_own_stream(self) -> None:
        streams = control._STREAMS
        assert set(streams) == {
            "null_substrate",
            *(m.label for m in STRUCTURED_MODELS),
            *control.PLACEMENTS,
            "recall",  # the recall replicate's one placement draw
        }
        assert len(set(streams.values())) == len(streams)

    def test_the_type_i_arms_draw_streams_no_design_measurement_read(self) -> None:
        """Oracle: amendment 2026-10-21. The design measurements' streams are a recorded fact,
        typed from the table the gate's arms drew until then (null 1, structured 10 + i); the
        arms' own are the ones that amendment fixed before any replicate was drawn."""
        assert control.DESIGN_MEASUREMENT_STREAMS == {
            "null_substrate": 1,
            "era_1": 10,
            "seasonal_december_1": 11,
            "seasonal_march_1": 12,
            "newyear_1": 13,
            "weekly_1": 14,
            "diurnal_1": 15,
            "all_1": 16,
        }
        assert control.TYPE_I_STREAMS == {
            "null_substrate": 101,
            "era_1": 110,
            "seasonal_december_1": 111,
            "seasonal_march_1": 112,
            "newyear_1": 113,
            "weekly_1": 114,
            "diurnal_1": 115,
            "all_1": 116,
        }
        assert set(control.TYPE_I_STREAMS) == set(control.DESIGN_MEASUREMENT_STREAMS)
        assert set(control._STREAMS.values()).isdisjoint(
            control.DESIGN_MEASUREMENT_STREAMS.values()
        )

    def test_imports_in_either_order(self) -> None:
        """The control reads the enrichment module at import; neither order may cycle."""
        for order in (
            "import gcpsig.anomaly.enrichment, gcpsig.controls.runners.phase4_enrichment_control",
            "import gcpsig.controls.runners.phase4_enrichment_control, gcpsig.anomaly.enrichment",
        ):
            done = subprocess.run(
                [sys.executable, "-c", order],
                capture_output=True,
                text=True,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            )
            assert done.returncode == 0, done.stderr


# ------------------------------------------------------------------------------- (a-i) / (a-ii)


class TestTypeIBlocks:
    def test_blocks_concatenate_to_the_arm(self) -> None:
        """Replicate r draws from its own stream, so the split of an arm into blocks is free."""
        whole = phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=0, count=6)
        parts = np.concatenate(
            [
                phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=0, count=2),
                phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=2, count=4),
            ]
        )
        np.testing.assert_array_equal(whole, parts)

    def test_a_replicate_reads_the_stated_field(self) -> None:
        """Oracle: the null field and production gaps rebuilt from replicate 3's stream, through the
        same functions, which pins their order and the stream and not their draws;
        ``test_phase4_fields.py``'s generator test pins those. *(This said "drawn by hand" until the
        ``controls/`` round, chunk 2, lens 8 pass B, L6.)*

        The stream is the one the verdict echoes (``TYPE_I_STREAMS``), so the echo is a statement
        about the draw; the design measurements' stream gives another field (amendment 2026-10-21).
        """
        rng = np.random.default_rng([RNG_SEED, control.TYPE_I_STREAMS["null_substrate"], 3])
        scores = null_substrate_scores(GRID.n_windows, rng)
        keep = production_keep_mask(GRID.n_windows, rng)
        from gcpsig.anomaly.enrichment import aggregate_enrichment, aggregate_event_arms

        expected = aggregate_enrichment(_field(scores, keep), aggregate_event_arms(EVENTS).headline)
        got = phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=3, count=1)
        assert got[0] == expected.p_value
        old = np.random.default_rng(
            [RNG_SEED, control.DESIGN_MEASUREMENT_STREAMS["null_substrate"], 3]
        )
        assert not np.array_equal(null_substrate_scores(GRID.n_windows, old), scores)

    @staticmethod
    def _capture(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
        """The block's scores and gaps, as handed to the headline read."""
        seen: list[Any] = []
        real = control._headline_p

        def capture(grid: Any, scores: Any, keep: Any, events: Any) -> float:
            seen.append((scores.copy(), keep.copy()))
            return real(grid, scores, keep, events)

        monkeypatch.setattr(control, "_headline_p", capture)
        return seen

    @pytest.mark.parametrize(
        ("arm", "stream"),
        [
            ("null_substrate", 101),
            ("era_1", 110),
            ("seasonal_december_1", 111),
            ("seasonal_march_1", 112),
            ("newyear_1", 113),
            ("weekly_1", 114),
            ("diurnal_1", 115),
            ("all_1", 116),
        ],
    )
    def test_an_arm_is_drawn_on_its_stream(
        self, monkeypatch: pytest.MonkeyPatch, arm: str, stream: int
    ) -> None:
        """Oracle: amendment 2026-10-21's numbers, as literals, on the draw: a record's stream is a
        table lookup at write time, so nothing else says the arm drew it."""
        seen = self._capture(monkeypatch)
        structured = arm != "null_substrate"
        phase4_type_i_block(
            GRID, EVENTS, arm=arm, first=3, count=1, response=RESPONSE if structured else None
        )
        rng = np.random.default_rng([RNG_SEED, stream, 3])
        scores = null_substrate_scores(GRID.n_windows, rng)
        keep = production_keep_mask(GRID.n_windows, rng)
        if structured:
            model = next(m for m in STRUCTURED_MODELS if m.label == arm)
            scores = structured_scores(scores, structure_covariates(GRID, model, rng), RESPONSE)
        np.testing.assert_array_equal(seen[0][0], scores)
        np.testing.assert_array_equal(seen[0][1], keep)

    @pytest.mark.parametrize(
        ("placement", "stream"),
        [
            ("aligned_run", 30),
            ("aligned_central", 31),
            ("independent_run", 32),
            ("tod_matched", 33),
        ],
    )
    def test_a_placement_is_drawn_on_its_stream(
        self, monkeypatch: pytest.MonkeyPatch, placement: str, stream: int
    ) -> None:
        """Oracle: §6.8 item 5's (b) keys, ``[seed, s, round(m·1e6), r]``, the numbers as literals."""
        from gcpsig.anomaly.enrichment import aggregate_event_arms

        seen = self._capture(monkeypatch)
        tod = placement == "tod_matched"
        phase4_positive_block(
            GRID,
            EVENTS,
            placement=placement,
            magnitude=0.5,
            first=3,
            count=1,
            diurnal_response=RESPONSE if tod else None,
        )
        rng = np.random.default_rng([RNG_SEED, stream, 500_000, 3])
        scores = null_substrate_scores(GRID.n_windows, rng)
        keep = production_keep_mask(GRID.n_windows, rng)
        if tod:
            model = next(m for m in STRUCTURED_MODELS if m.label == "diurnal_1")
            scores = structured_scores(scores, structure_covariates(GRID, model, rng), RESPONSE)
        occupied = np.zeros(GRID.n_windows, dtype=bool)
        occupied[event_positions(GRID, list(EVENTS))] = True
        headline = aggregate_event_arms(EVENTS).headline
        scores[control._placement_positions(GRID, headline, placement, occupied, rng)] += 0.5
        np.testing.assert_array_equal(seen[0][0], scores)
        np.testing.assert_array_equal(seen[0][1], keep)

    def test_the_recall_plant_is_drawn_on_stream_34(self) -> None:
        """Oracle: the echo's number, as a literal, on the draw: both placements from one generator
        at ``[seed, 34, 0]``, the aligned first."""
        from gcpsig.anomaly.enrichment import aggregate_event_arms

        headline = aggregate_event_arms(EVENTS).headline
        occupied = np.zeros(GRID.n_windows, dtype=bool)
        occupied[event_positions(GRID, list(EVENTS))] = True
        reach = WINDOW_SECONDS // STRIDE_SECONDS - 1
        buffered = occupied.copy()
        for k in range(1, reach + 1):
            buffered[k:] |= occupied[:-k]
            buffered[:-k] |= occupied[k:]
        rng = np.random.default_rng([RNG_SEED, 34, 0])
        aligned = control._placement_positions(GRID, headline, "aligned_run", occupied, rng)
        independent = control._placement_positions(GRID, headline, "independent_run", buffered, rng)
        got = control.recall_placements(GRID, EVENTS)
        np.testing.assert_array_equal(got[0], aligned)
        np.testing.assert_array_equal(got[1], independent)

    def test_a_structured_arm_reads_its_structure(self) -> None:
        """A large response moves the p-values against the zero response on the same stream.

        Weekly, not era: a 150-day grid inside one calendar year gives the era a single level, a
        constant shift that ranks cannot see.
        """
        zero = phase4_type_i_block(
            GRID,
            EVENTS,
            arm="weekly_1",
            first=0,
            count=4,
            response=_uniform_response(0.0),
        )
        strong = phase4_type_i_block(
            GRID,
            EVENTS,
            arm="weekly_1",
            first=0,
            count=4,
            response=_uniform_response(30.0),
        )
        assert not np.array_equal(zero, strong)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"arm": "no_such_arm"},
            {"arm": "era_1"},  # no response
            {"arm": "null_substrate", "first": -1},
            {"arm": "null_substrate", "count": -1},
            # The block's own guard, not numpy's: no replicate is drawn at count 0 (round 7, B1).
            {"arm": "null_substrate", "first": -1, "count": 0},
        ],
    )
    def test_guards(self, kwargs: dict[str, Any]) -> None:
        args: dict[str, Any] = {"first": 0, "count": 1, **kwargs}
        with pytest.raises(ValueError):
            phase4_type_i_block(GRID, EVENTS, **args)

    def test_an_empty_headline_raises(self) -> None:
        grid = ControlGrid(datetime(2001, 12, 1, tzinfo=UTC), 60)
        new_year = [
            EventWindow(
                1,
                pd.Timestamp("2002-01-01 10:00", tz="UTC"),
                pd.Timestamp("2002-01-01 11:00", tz="UTC"),
            )
        ]
        with pytest.raises(ValueError):
            phase4_type_i_block(grid, new_year, arm="null_substrate", first=0, count=1)


def _upper_tail(n: int, p: float, k: int) -> float:
    """P(X >= k) for X ~ Binomial(n, p), summed term by term in log space — no scipy."""
    log_q = math.log1p(-p)

    def term(j: int) -> float:
        return math.exp(
            math.lgamma(n + 1)
            - math.lgamma(j + 1)
            - math.lgamma(n - j + 1)
            + j * math.log(p)
            + (n - j) * log_q
        )

    return math.fsum(term(j) for j in range(k, n + 1))


class TestTypeIArmReader:
    def test_the_family_is_eight_arms_at_size_0_005(self) -> None:
        """Amendment 2026-10-02: (a-i) and seven (a-ii) models, family-wise size 0.005."""
        assert TYPE_I_ARMS == 8
        assert TYPE_I_FAMILY_SIZE == 0.005
        assert TYPE_I_ARM_SIZE * TYPE_I_ARMS == pytest.approx(0.005, rel=1e-12)

    def test_an_arm_of_9900_fails_at_133(self) -> None:
        """The exact boundary, from a binomial tail summed here rather than by scipy.

        P(X >= 133) = 6.1e-4 is at most 0.005 / 8 = 6.25e-4, and P(X >= 132) = 8.4e-4 is not. The
        retired rule, rate <= 0.01 + 3 SE, failed at 129.
        """
        assert _upper_tail(9_900, 0.01, 133) <= 0.005 / 8 < _upper_tail(9_900, 0.01, 132)
        assert binomial_fail_at(9_900, 0.01, 0.005 / 8) == 133
        at = type_i_arm("null_substrate", [0.001] * 132 + [0.5] * (9_900 - 132))
        over = type_i_arm("null_substrate", [0.001] * 133 + [0.5] * (9_900 - 133))
        assert (at.fail_at, at.passed, over.passed) == (133, True, False)
        assert over.binomial_p == pytest.approx(_upper_tail(9_900, 0.01, 133), rel=1e-9)

    def test_pass_is_binomial_p_above_the_size(self) -> None:
        for count in range(0, 12):
            arm = type_i_arm("x", [0.001] * count + [0.5] * (300 - count))
            assert arm.passed == (arm.binomial_p > TYPE_I_ARM_SIZE)
            assert arm.passed == (count < arm.fail_at)
        assert type_i_arm("x", [0.001] * 11 + [0.5] * 289).passed is False

    @pytest.mark.parametrize(("n", "fail_at"), [(2, 2), (3, 3)])
    def test_a_tail_exactly_at_the_size_is_significant(self, n: int, fail_at: int) -> None:
        """P(X >= c) <= size, not <: a fair coin's all-heads tail is exactly 2^-n."""
        assert binomial_fail_at(n, 0.5, 0.5**n) == fail_at
        assert binomial_fail_at(n, 0.5, 0.5**n * 0.999) == fail_at + 1

    @pytest.mark.parametrize(
        ("n_reps", "alpha", "size"),
        [
            (0, 0.01, TYPE_I_ARM_SIZE),
            (9_900, 0.0, TYPE_I_ARM_SIZE),
            (9_900, 1.0, TYPE_I_ARM_SIZE),
            (9_900, float("nan"), TYPE_I_ARM_SIZE),
            (9_900, 0.01, 0.0),
            (9_900, 0.01, 1.0),
            (9_900, 0.01, -1.0),
            (9_900, 0.01, float("nan")),
        ],
    )
    def test_a_count_off_the_domain_is_refused(
        self, n_reps: int, alpha: float, size: float
    ) -> None:
        """A NaN or negative size returned 1, the strictest count; size 0 returned 678 (I6)."""
        with pytest.raises(ValueError):
            binomial_fail_at(n_reps, alpha, size)

    def test_an_arm_too_small_for_significance_cannot_fail(self) -> None:
        """P(X >= 1) = 0.01 at one replicate exceeds the size, so no count is significant."""
        assert binomial_fail_at(1, 0.01, TYPE_I_ARM_SIZE) == 2
        assert type_i_arm("x", [0.0]).passed

    def test_rejections_count_p_strictly_below_alpha(self) -> None:
        arm = type_i_arm("null_substrate", [0.01] * 50 + [0.009] * 2 + [0.5] * 48)
        assert arm.n_rejected == 2

    def test_inflation_fails_and_calibration_passes(self) -> None:
        at = binomial_fail_at(100, 0.01, TYPE_I_ARM_SIZE) - 1
        assert _upper_tail(100, 0.01, at + 1) <= TYPE_I_ARM_SIZE < _upper_tail(100, 0.01, at)
        assert type_i_arm("x", [0.0] * at + [0.5] * (100 - at)).passed
        assert not type_i_arm("x", [0.0] * (at + 1) + [0.5] * (99 - at)).passed

    def test_no_replicates_raises(self) -> None:
        with pytest.raises(ValueError):
            type_i_arm("x", [])


# --------------------------------------------------------------------------------------- (a-iii)


class TestKnnCrossCheck:
    @pytest.mark.parametrize(
        "values",
        [
            [float("nan")] * 1_000,
            json.loads(json.dumps([None] * 1_000)),
            [2.0] * 1_000,
            [-1.0] * 1_000,
            [0.5] * 999 + [float("inf")],
        ],
        ids=["nan", "json_null", "above_one", "negative", "one_infinite"],
    )
    def test_a_value_no_p_value_can_be_is_refused(self, values: list[Any]) -> None:
        """A model of NaNs, or of JSON nulls, read as clean: 0 rejections (review, chunk 6, I6)."""
        with pytest.raises(ValueError):
            knn_crosscheck("era_1", values)

    def test_twenty_two_fail_twenty_one_pass(self) -> None:
        p = [0.001] * 21 + [0.5] * 979
        assert knn_crosscheck("era_1", p).passed
        p22 = [0.001] * 22 + [0.5] * 978
        result = knn_crosscheck("era_1", p22)
        assert (result.n_rejected, result.passed) == (22, False)

    def test_counts_strictly_below_alpha(self) -> None:
        assert knn_crosscheck("era_1", [0.01] * 30 + [0.5] * 970).n_rejected == 0

    @pytest.mark.parametrize(
        ("label", "n"), [("era_1", 999), ("era_1", 1_001), ("null_substrate", 1_000)]
    )
    def test_guards(self, label: str, n: int) -> None:
        with pytest.raises(ValueError):
            knn_crosscheck(label, [0.5] * n)


# ---------------------------------------------------------------------------------------- (a-iv)


class TestBoxPierce:
    def test_matches_the_definition(self) -> None:
        """Oracle: Q = D Σ r_l² with r_l = Σ x_t x_{t+l} / Σ x_t², x centred, written out."""
        x = np.random.default_rng(0).standard_normal(40)
        c = x - x.mean()
        q = len(x) * sum(
            (sum(c[t] * c[t + lag] for t in range(len(x) - lag)) / (c @ c)) ** 2
            for lag in range(1, 8)
        )
        assert box_pierce(x) == pytest.approx(q, rel=1e-12)

    def test_a_missing_day_leaves_its_pairs_and_scales_each_lag(self) -> None:
        """Oracle: amendment 2026-10-21 (fourth entry, as corrected 2026-10-22) written out in
        loops: each lag's sum runs over the pairs of valued days, and its squared correlation is
        scaled by (D − l) / pairs, with D = 39 valued days. Scaling the sum instead (the entry's
        words before the correction) differs by 2.9% here, so this kills that form too."""
        y = np.random.default_rng(1).standard_normal(40)
        y[10] = np.nan
        valued = [t for t in range(40) if t != 10]
        mean = sum(y[t] for t in valued) / len(valued)
        c = {t: y[t] - mean for t in valued}
        denom = sum(c[t] ** 2 for t in valued)
        q = 0.0
        for lag in range(1, 8):
            pairs = [(t, t + lag) for t in valued if t + lag in c]
            q += (39 - lag) / len(pairs) * (sum(c[a] * c[b] for a, b in pairs) / denom) ** 2
        assert box_pierce(y) == pytest.approx(39 * q, rel=1e-12)

    @pytest.mark.parametrize("seed", [0, 1, 2])
    def test_with_no_day_missing_q_is_the_sized_statistic_bit_for_bit(self, seed: int) -> None:
        """The bands were sized on gap-free fields by the estimator before the pair scaling,
        transcribed here; on a gap-free series the two agree exactly, so 18.42, 38.94 and every
        recorded Q stand (amendment 2026-10-21, fourth entry)."""
        rng = np.random.default_rng(seed)
        x = np.cumsum(rng.standard_normal(5_479)) * 0.01 + rng.standard_normal(5_479)
        c = x - x.mean()
        denom = float(np.nansum(c * c))
        sized = 0.0
        for lag in range(1, 8):
            sized += (float(np.nansum(c[lag:] * c[:-lag])) / denom) ** 2
        assert box_pierce(x) == 5_479 * sized

    def test_nine_consecutive_valued_days_are_read(self) -> None:
        """The no-pair test's twin, so that test's refusal is the no-pair guard's: the same nine
        values, consecutive, have pairs at every lag and are read. A count guard one day tighter
        refused both and passed it (the `scripts/` round, chunk 2, lens 7, V8)."""
        y = np.full(5_479, np.nan)
        y[100:109] = np.arange(9.0)
        assert np.isfinite(box_pierce(y))

    def test_a_lag_with_no_pair_of_valued_days_is_unread(self) -> None:
        """The `scripts/` round, chunk 2, lens 3, I1: nine valued days 600 apart, of a strong
        drift, read Q = 0, the healthiest value. No lag has a pair, so Q is unread."""
        y = np.full(5_479, np.nan)
        y[np.arange(0, 5_400, 600)] = np.arange(9.0)
        with pytest.raises(ValueError):
            box_pierce(y)

    def test_persistent_drift_is_large(self) -> None:
        rng = np.random.default_rng(2)
        drift = np.cumsum(rng.standard_normal(1_000)) * 0.1
        assert box_pierce(drift + rng.standard_normal(1_000)) > 100

    @pytest.mark.parametrize("series", [np.ones(30), np.arange(8.0)])
    def test_guards(self, series: np.ndarray) -> None:
        with pytest.raises(ValueError):
            box_pierce(series)


class TestRuleConstantsFollowTheirRules:
    """Each constant a rule reads is the one the rule names (review, chunk 6, R3-R5)."""

    def test_the_knn_fail_at_is_the_arms_binomial_rule_at_its_own_size(self) -> None:
        """22 is (a)'s exact-binomial rule at 1,000 archives and 0.005 over the seven models."""
        assert control.KNN_CROSSCHECK_FAIL_AT == 22
        assert control.KNN_CROSSCHECK_FAIL_AT == binomial_fail_at(
            1_000, AGGREGATE_P_THRESHOLD, 0.005 / len(STRUCTURED_MODELS)
        )

    def test_the_knn_fail_at_follows_an_amended_threshold(self) -> None:
        """Amend §6.6's threshold to 0.02 in a fresh interpreter: the rule then gives 36. The
        literal 22 stayed put while the arms moved, and failed a calibrated kNN check with
        probability 0.95 over the seven models (review, chunk 6, R3)."""
        code = (
            "import gcpsig.anomaly.enrichment as e; e.AGGREGATE_P_THRESHOLD = 0.02; "
            "from gcpsig.controls.runners import phase4_enrichment_control as c; "
            "print(c.KNN_CROSSCHECK_FAIL_AT)"
        )
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=1800
        )
        assert int(out.stdout.strip()) == 36

    def test_the_null_rate_reading_uses_its_named_multiple(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert control._null_rate_tolerance(0.01, 100) == pytest.approx(
            0.01 + 3.0 * math.sqrt(0.01 * 0.99 / 100)
        )
        monkeypatch.setattr(control, "NULL_RATE_SE_MULTIPLE", 0.0)
        assert control._null_rate_tolerance(0.01, 100) == 0.01

    def test_recall_equality_reads_its_named_multiple(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        runs_a = [[1.0, 1.2], [0.8, 1.0], [1.1, 0.9]]
        runs_b = [[v + 0.15 for v in r] for r in runs_a]
        assert scan_recall(runs_a, runs_b).equal
        monkeypatch.setattr(control, "RECALL_SE_MULTIPLE", 0.5)
        assert not scan_recall(runs_a, runs_b).equal


class TestScanFidelity:
    def _fields(self, drift_sd: float = 0.0) -> list[Any]:
        """Three null fields, optionally with a day-level AR(1) at 0.8.

        Not a random walk: on 150 days the annual and semiannual harmonic fit absorbs a smooth
        drift, which on the production grid's 5,478 days it cannot.
        """
        out = []
        for seed in range(3):
            rng = np.random.default_rng(seed)
            scores = null_substrate_scores(GRID.n_windows, rng)
            level = np.zeros(GRID.n_days)
            shocks = rng.standard_normal(GRID.n_days) * drift_sd
            for d in range(1, GRID.n_days):
                level[d] = 0.8 * level[d - 1] + shocks[d]
            out.append(
                _field(
                    scores + np.repeat(level, WINDOWS_PER_DAY),
                    production_keep_mask(GRID.n_windows, rng),
                )
            )
        return out

    def test_a_day_with_no_scored_window_is_counted_and_left_out(self) -> None:
        """Amendment 2026-10-21 (fourth entry): (a-iv) reports each replicate's days with no scored
        window. Oracle: the first field with every window of its 21st day unscored."""
        fields = self._fields()
        present = fields[0].present.copy()
        present[20 * WINDOWS_PER_DAY : 21 * WINDOWS_PER_DAY] = False
        hollow = dataclasses.replace(fields[0], present=present)
        assert (empty_days(fields[0]), empty_days(hollow)) == (0, 1)
        assert np.isnan(daily_means(hollow)[20])
        fidelity = scan_fidelity([hollow, *fields[1:]], EVENTS)
        assert fidelity.empty_days == (1, 0, 0)
        # The Q the band reads leaves the day out; the count alone passed a zero-filled day (V2).
        assert fidelity.q[0] == pytest.approx(
            box_pierce(daily_means(hollow), max_lag=control.FIDELITY_MAX_LAG_DAYS), rel=1e-12
        )

    def test_daily_means_are_over_scored_windows(self) -> None:
        scores = np.random.default_rng(0).standard_normal(GRID.n_windows)
        keep = production_keep_mask(GRID.n_windows, np.random.default_rng(1))
        field = _field(scores, keep)
        values = np.where(field.present, field.values, np.nan).reshape(GRID.n_days, WINDOWS_PER_DAY)
        np.testing.assert_allclose(daily_means(field), np.nanmean(values, axis=1), rtol=1e-12)

    def test_the_q_reads_the_named_day_lags(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """(a-iv)'s day lags are FIDELITY_MAX_LAG_DAYS; the check read box_pierce's default and the
        constant had no reader (review, chunk 6, R4)."""
        fields = self._fields()
        monkeypatch.setattr(control, "FIDELITY_MAX_LAG_DAYS", 3)
        q = scan_fidelity(fields, EVENTS).q
        assert q == tuple(box_pierce(daily_means(f), max_lag=3) for f in fields)
        assert q != tuple(box_pierce(daily_means(f)) for f in fields)

    def test_a_null_scan_passes_and_reports_its_overlap(self) -> None:
        result = scan_fidelity(self._fields(), EVENTS)
        assert result.pooled_q == pytest.approx(sum(result.q))
        assert result.passed
        assert all(abs(r - 2 / 3) < 0.03 for r in result.lag1)
        assert all(abs(r - 1 / 3) < 0.03 for r in result.lag2)
        assert all(0 < p <= 1 for p in result.headline_p)
        # Each replicate's own §6.6 p, read independently here (round 7, B4).
        from gcpsig.anomaly.enrichment import aggregate_enrichment, aggregate_event_arms

        headline = aggregate_event_arms(EVENTS).headline
        assert result.headline_p == tuple(
            aggregate_enrichment(f, headline).p_value for f in self._fields()
        )

    def test_a_drifting_scan_fails(self) -> None:
        """Purpose: persistent cross-day structure is what the check exists to refuse."""
        assert not scan_fidelity(self._fields(drift_sd=0.1), EVENTS).passed

    def test_the_band_is_for_exactly_three(self) -> None:
        with pytest.raises(ValueError):
            scan_fidelity(self._fields()[:2], EVENTS)


# ------------------------------------------------------------------------------------------- (b)


class TestPlacements:
    def test_event_positions_are_the_aggregates(self) -> None:
        """Oracle: the aggregate's own overlap rule, on a field over the same grid."""
        field = _field(np.zeros(GRID.n_windows))
        for eid in (0, 7, 34):
            windows = [e for e in EVENTS if e.event_id == eid]
            np.testing.assert_array_equal(
                event_positions(GRID, windows), _event_grid_indices(windows, field)
            )

    def test_central_position_is_the_measured_rule(self) -> None:
        """Oracle: round((midpoint − 450 s) / 300 s), the 2026-09-20 geometry, of §5.3's window."""
        for eid in (3, 7):
            # event 3 has one window; event 7 two of an hour each, so its median second (the
            # 3,600th of 7,200) is in the earlier one and §5.3's window is the first
            windows = sorted((e for e in EVENTS if e.event_id == eid), key=lambda e: e.start)
            s = (windows[0].start - pd.Timestamp(GRID.start)).total_seconds()
            t = (windows[0].end - pd.Timestamp(GRID.start)).total_seconds()
            assert central_position(GRID, windows) == round(((s + t) // 2 - 450) / 300)

    def test_central_position_reads_the_median_second_window(self) -> None:
        """Oracle: hand-computed. Windows of 600 s, 7,200 s and 300 s hold 8,100 seconds; the
        4,050th is in the second, which starts 3,600 s after the first and is centred 3,600 s into
        it. The first window's centre, the rule before amendment 2026-10-10, is a different grid
        window."""
        t0 = pd.Timestamp(GRID.start) + pd.Timedelta(days=40, hours=10)
        windows = [
            EventWindow(1, t0 + pd.Timedelta(seconds=a), t0 + pd.Timedelta(seconds=b))
            for a, b in ((0, 600), (3_600, 10_800), (20_000, 20_300))
        ]
        mid = int((t0 - pd.Timestamp(GRID.start)).total_seconds()) + 3_600 + 3_600
        assert central_position(GRID, windows) == round((mid - 450) / 300)
        first_mid = int((t0 - pd.Timestamp(GRID.start)).total_seconds()) + 300
        assert central_position(GRID, windows) != round((first_mid - 450) / 300)
        assert central_position(GRID, windows[::-1]) == central_position(GRID, windows)

    @pytest.mark.parametrize("placement", ["independent_run", "tod_matched"])
    def test_every_run_is_placed_clear_of_the_others_and_of_every_event(
        self, placement: str
    ) -> None:
        """Moved runs number the headline runs' sizes summed: none dropped, none overlapping
        another. It asserted the aligned placement's size, which counts an overlap once and is
        72,205 against 72,684 on the registered calendar (round 8, LB7; shape is V6's test)."""
        headline = EVENTS
        occupied = np.zeros(GRID.n_windows, dtype=bool)
        occupied[event_positions(GRID, list(EVENTS))] = True
        aligned = control._placement_positions(
            GRID, headline, "aligned_run", occupied, np.random.default_rng(0)
        )
        moved = control._placement_positions(
            GRID, headline, placement, occupied, np.random.default_rng(0)
        )
        assert moved.size == _headline_run_sizes(EVENTS)
        assert not occupied[moved].any()
        if placement == "tod_matched":
            aligned_tod = sorted(set((aligned % WINDOWS_PER_DAY).tolist()))
            assert sorted(set((moved % WINDOWS_PER_DAY).tolist())) == aligned_tod


#: The positive blocks' grid: 202 whole weeks. Under the whole-week-shift null the smallest p is
#: 1/n_weeks, and the min-p counts the other rule's top shift against the calendar, so p < 0.01 needs
#: about 200 weeks to be reachable by a calendar that tops one rule; ``GRID``'s 22 weeks give 1/22.
_POSITIVE_GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 1_414)


class TestPositiveBlocks:
    def test_aligned_detects_and_independent_does_not(self) -> None:
        """Purpose: the same effect enriches at the events and not away from them."""
        aligned = phase4_positive_block(
            _POSITIVE_GRID, EVENTS, placement="aligned_run", magnitude=0.5, first=0, count=8
        )
        away = phase4_positive_block(
            _POSITIVE_GRID, EVENTS, placement="independent_run", magnitude=0.5, first=0, count=8
        )
        assert (aligned < 0.01).mean() == 1.0
        assert (away < 0.01).mean() <= 0.125

    def test_a_saturated_central_window_detects(self) -> None:
        central = phase4_positive_block(
            _POSITIVE_GRID, EVENTS, placement="aligned_central", magnitude=4.0, first=0, count=8
        )
        assert (central < 0.05).mean() >= 0.75

    def test_curve_points_draw_independent_replicates(self) -> None:
        a = phase4_positive_block(
            GRID, EVENTS, placement="independent_run", magnitude=0.0, first=0, count=3
        )
        b = phase4_positive_block(
            GRID, EVENTS, placement="independent_run", magnitude=0.01, first=0, count=3
        )
        assert not np.array_equal(a, b)

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"placement": "nowhere"},
            {"placement": "tod_matched"},  # no diurnal response
            {"placement": "aligned_run", "magnitude": -0.1},
            {"placement": "aligned_run", "first": -1},
            # The block's own guards, not numpy's seeding: a magnitude that rounds to seed key 0,
            # and a negative start with nothing to draw (round 7, B1).
            {"placement": "aligned_run", "magnitude": -(2.0**-30)},
            {"placement": "aligned_run", "first": -1, "count": 0},
        ],
    )
    def test_guards(self, kwargs: dict[str, Any]) -> None:
        args: dict[str, Any] = {"magnitude": 0.1, "first": 0, "count": 1, **kwargs}
        with pytest.raises(ValueError):
            phase4_positive_block(GRID, EVENTS, **args)


def _curves(**over: Any) -> dict[str, dict[float, list[float]]]:
    """Curves at 100 replicates: aligned saturate, independent and ToD null."""
    hit, miss = [0.001] * 100, [0.5] * 100
    curves: dict[str, dict[float, list[float]]] = {
        "aligned_run": {0.0: miss, 0.08: hit},
        "aligned_central": {0.0: miss, 4.0: hit},
        "independent_run": {0.0: miss, 0.08: miss},
        "tod_matched": {0.08: miss},
    }
    curves.update(over)
    return curves


_EQUAL = ScanRecall(aligned=1.0, independent=1.0, se=0.1, equal=True)


class TestPositiveReader:
    def test_all_conjuncts_hold(self) -> None:
        result = positive_control(_curves(), recall=_EQUAL)
        assert result.discrimination_passed is True
        assert result.power_aligned_run == {0.0: 0.0, 0.08: 1.0}

    @pytest.mark.parametrize(
        ("name", "over", "recall"),
        [
            (
                "run short",
                {"aligned_run": {0.0: [0.5] * 100, 0.08: [0.001] * 79 + [0.5] * 21}},
                _EQUAL,
            ),
            ("central short", {"aligned_central": {0.0: [0.5] * 100, 4.0: [0.5] * 100}}, _EQUAL),
            (
                "independent enriches",
                {"independent_run": {0.0: [0.5] * 100, 0.08: [0.001] * 5 + [0.5] * 95}},
                _EQUAL,
            ),
            ("tod enriches", {"tod_matched": {0.08: [0.001] * 5 + [0.5] * 95}}, _EQUAL),
            ("recall unequal", {}, ScanRecall(aligned=2.0, independent=1.0, se=0.1, equal=False)),
        ],
    )
    def test_each_conjunct_alone_fails_it(
        self, name: str, over: dict[str, Any], recall: ScanRecall
    ) -> None:
        assert positive_control(_curves(**over), recall=recall).discrimination_passed is False, name

    def test_missing_recall_or_tod_is_not_recorded(self) -> None:
        assert positive_control(_curves(), recall=None).discrimination_passed is None
        curves = _curves()
        del curves["tod_matched"]
        assert positive_control(curves, recall=_EQUAL).discrimination_passed is None

    def test_a_shortfall_outranks_a_missing_part(self) -> None:
        over = {"aligned_central": {0.0: [0.5] * 100, 4.0: [0.5] * 100}}
        assert positive_control(_curves(**over), recall=None).discrimination_passed is False

    def test_guards(self) -> None:
        with pytest.raises(ValueError):
            positive_control({"aligned_run": {0.0: [0.5]}}, recall=None)
        with pytest.raises(ValueError):
            positive_control(_curves(tod_matched={0.08: [0.5] * 99}), recall=None)


class TestScanRecall:
    def test_equal_runs_reduce_to_the_spread_of_run_means(self) -> None:
        """Oracle: with equal-length runs the clustered SE is sd(run means, ddof 1) / sqrt(R)."""
        rng = np.random.default_rng(0)
        a = [rng.normal(1.0, 1, 20) for _ in range(8)]
        b = [rng.normal(1.0, 1, 20) for _ in range(6)]
        got = scan_recall(a, b)
        se_a = np.std([r.mean() for r in a], ddof=1) / np.sqrt(8)
        se_b = np.std([r.mean() for r in b], ddof=1) / np.sqrt(6)
        assert got.se == pytest.approx(np.hypot(se_a, se_b), rel=1e-12)
        assert got.aligned == pytest.approx(np.concatenate(a).mean(), rel=1e-12)
        assert (got.n_runs_aligned, got.n_runs_independent) == (8, 6)

    def test_unequal_runs_by_hand(self) -> None:
        """Oracle: the cluster-robust formula on runs [1] and [3, 3], worked by hand.

        Sums 1, 6; sizes 1, 2; mean 7/3; residuals 1 − 7/3 = −4/3 and 6 − 14/3 = 4/3; variance
        2 · (16/9 + 16/9) / 9 = 64/81, SE 8/9. The other placement is two runs [2, 2], SE 0.
        """
        got = scan_recall([[1.0], [3.0, 3.0]], [[2.0, 2.0], [2.0, 2.0]])
        assert got.aligned == pytest.approx(7 / 3)
        assert got.se == pytest.approx(8 / 9)

    @pytest.mark.parametrize(("in_se", "equal"), [(2.5, True), (3.5, False)])
    def test_the_boundary_is_three_standard_errors(self, in_se: float, equal: bool) -> None:
        """The same hand example, the other placement set ``in_se`` standard errors (8/9) away."""
        c = 7 / 3 - in_se * 8 / 9
        assert scan_recall([[1.0], [3.0, 3.0]], [[c, c], [c, c]]).equal is equal

    def test_a_run_with_no_scored_window_is_not_counted(self) -> None:
        """A run lost wholly to the holdout adds no cluster: same result, same run count."""
        runs = [[1.0], [3.0, 3.0]]
        other = [[2.0, 2.0], [2.0, 2.0]]
        assert scan_recall([*runs, []], other) == scan_recall(runs, other)

    def test_windows_correlated_within_a_run_widen_the_error(self) -> None:
        """A run-level offset the per-window SE cannot see: the clustered SE carries it."""
        rng = np.random.default_rng(1)
        runs = [rng.normal(rng.normal(0, 0.5), 0.1, 50) for _ in range(20)]
        per_window = np.concatenate(runs).std(ddof=1) / np.sqrt(1000)
        got = scan_recall(runs, runs)
        assert got.se / np.sqrt(2) > 3 * per_window

    def test_equal_within_three_standard_errors(self) -> None:
        rng = np.random.default_rng(0)
        same = [rng.normal(1.0, 1, 50) for _ in range(20)]
        other = [rng.normal(1.0, 1, 50) for _ in range(20)]
        shifted = [rng.normal(1.5, 1, 50) for _ in range(20)]
        assert scan_recall(same, other).equal
        assert not scan_recall(shifted, other).equal

    def test_needs_two_scored_runs_each(self) -> None:
        with pytest.raises(ValueError):
            scan_recall([[1.0, 2.0]], [[1.0], [2.0]])
        with pytest.raises(ValueError):
            scan_recall([[1.0], [2.0]], [[1.0, 2.0], []])


class TestRecallPlacements:
    """Oracles: the headline events' own windows, and the reach of a 900-s window (two strides)."""

    def test_aligned_is_every_headline_window(self) -> None:
        aligned, _ = recall_placements(GRID, EVENTS)
        expected = np.unique(np.concatenate([event_positions(GRID, [e]) for e in EVENTS]))
        np.testing.assert_array_equal(aligned, expected)

    def test_independent_runs_keep_clear_of_every_event_window_by_their_reach(self) -> None:
        _, independent = recall_placements(GRID, EVENTS)
        events = event_positions(GRID, list(EVENTS))
        assert independent.size > 0
        assert np.abs(independent[:, None] - events[None, :]).min() >= 3

    @pytest.mark.parametrize("seed", range(5))
    def test_the_buffer_holds_on_a_crowded_calendar(self, seed: int) -> None:
        """Events on ~30% of a 10-day grid, so an unbuffered run would often land beside one."""
        grid = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 10)
        start = pd.Timestamp(grid.start)
        events = [
            EventWindow(
                i,
                start + pd.Timedelta(minutes=240 * i),
                start + pd.Timedelta(minutes=240 * i + 60),
            )
            for i in range(58)
        ]
        _, independent = recall_placements(grid, events, seed=seed)
        occupied = event_positions(grid, events)
        assert independent.size > 0
        assert np.abs(independent[:, None] - occupied[None, :]).min() >= 3

    def test_aligned_leaves_out_events_the_headline_excludes(self) -> None:
        """A New-Year event is not in the headline set, so the aligned plant does not cover it."""
        grid = ControlGrid(datetime(2001, 12, 20, tzinfo=UTC), 20)
        start = pd.Timestamp(grid.start)
        events = [
            EventWindow(
                1, start + pd.Timedelta(days=2, hours=3), start + pd.Timedelta(days=2, hours=4)
            ),
            EventWindow(
                2, start + pd.Timedelta(days=11, hours=23), start + pd.Timedelta(days=12, hours=1)
            ),
            EventWindow(
                3, start + pd.Timedelta(days=17, hours=6), start + pd.Timedelta(days=17, hours=7)
            ),
        ]
        aligned, _ = recall_placements(grid, events)
        headline = np.unique(
            np.concatenate([event_positions(grid, [e]) for e in (events[0], events[2])])
        )
        np.testing.assert_array_equal(aligned, headline)

    def test_every_headline_run_is_placed_for_recall(self) -> None:
        """Renamed from "the aligned runs moved whole", whose size equality is false on the
        registered calendar (round 8, LB7); the shape is V6's test."""
        _, independent = recall_placements(GRID, EVENTS)
        assert independent.size == _headline_run_sizes(EVENTS)

    def test_one_draw_per_seed(self) -> None:
        a = recall_placements(GRID, EVENTS)
        b = recall_placements(GRID, EVENTS)
        c = recall_placements(GRID, EVENTS, seed=RNG_SEED + 1)
        assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))
        assert not np.array_equal(a[1], c[1]) and np.array_equal(a[0], c[0])


class TestDiurnality:
    def test_a_diurnal_field_reads_diurnal(self) -> None:
        rng = np.random.default_rng(0)
        clock = np.arange(GRID.n_windows) % WINDOWS_PER_DAY
        flat = _field(null_substrate_scores(GRID.n_windows, rng))
        daily = _field(
            null_substrate_scores(GRID.n_windows, rng) + np.cos(2 * np.pi * clock / WINDOWS_PER_DAY)
        )
        assert (
            diurnality_from_field(daily).acf_at_period
            > 0.2
            > abs(diurnality_from_field(flat).acf_at_period)
        )
        assert (
            diurnality_from_field(daily).tod_amplitude
            > 3 * diurnality_from_field(flat).tod_amplitude
        )


# ------------------------------------------------------------------------------------ composition


def _arms(n: int = 9_900, failing: str | None = None, *, streams: bool = True) -> list[TypeIArm]:
    """The eight arms, each stating its registered stream unless ``streams`` is false."""
    labels = ["null_substrate", *(m.label for m in STRUCTURED_MODELS)]
    out = []
    for label in labels:
        rejected = int(0.02 * n) if label == failing else int(0.009 * n)
        stream = control.TYPE_I_STREAMS[label] if streams else None
        out.append(type_i_arm(label, [0.001] * rejected + [0.5] * (n - rejected), stream=stream))
    return out


def _knn(failing: str | None = None) -> list[KnnCrossCheck]:
    return [
        knn_crosscheck(
            m.label,
            [0.001] * (30 if m.label == failing else 10)
            + [0.5] * (990 if m.label != failing else 970),
        )
        for m in STRUCTURED_MODELS
    ]


_FIDELITY = ScanFidelity(
    q=(7.0, 6.0, 8.0),
    pooled_q=21.0,
    band=38.94,
    passed=True,
    lag1=(0.66,) * 3,
    lag2=(0.33,) * 3,
    headline_p=(0.4, 0.5, 0.6),
)
#: (c), one reading per fidelity replicate (§6.8 item 5 (c); the owner's decision, 2026-11-28).
_DIURNAL = tuple(
    DiurnalityResult(acf_at_period=0.01 * (r + 1), tod_amplitude=0.02) for r in range(3)
)


def _positive(passed: bool = True) -> PositiveControlResult:
    over = {} if passed else {"aligned_central": {0.0: [0.5] * 100, 4.0: [0.5] * 100}}
    return positive_control(_curves(**over), recall=_EQUAL)


def _headline_run_sizes(events: Sequence[EventWindow]) -> int:
    """The headline events' run sizes summed, each run counted whole (overlaps counted twice)."""
    from gcpsig.anomaly.enrichment import aggregate_event_arms

    runs: dict[int, list[EventWindow]] = {}
    for e in aggregate_event_arms(events).headline:
        runs.setdefault(e.event_id, []).append(e)
    return sum(event_positions(GRID, run).size for run in runs.values())


#: Every part a full composition names, the fitted response among them (amendment 2026-10-02,
#: sixth entry): each refusal cell below differs from it in one way only.
_PARTS = ("type_i", "response", "knn", "positive", "fidelity", "recall", "diurnality")


def _positive_at_the_floor() -> PositiveControlResult:
    hit, miss = [0.001] * 800, [0.5] * 800
    curves = {
        "aligned_run": {0.0: miss, 0.08: hit},
        "aligned_central": {0.0: miss, 4.0: hit},
        "independent_run": {0.0: miss, 0.08: miss},
        "tod_matched": {0.08: miss},
    }
    return positive_control(curves, recall=_EQUAL)


def _compose(**over: Any) -> Any:
    kwargs: dict[str, Any] = {
        "arms": _arms(),
        # (b) at its 800 floor, so a gate test built on this composition is refused only for
        # what it tests; at 100 replicates every such verdict was refused for the floor first
        # (round 7, V2).
        "positive": _positive_at_the_floor(),
        "knn": _knn(),
        "fidelity": _FIDELITY,
        "diurnality": _DIURNAL,
        "grid": GRID,
        "n_headline_events": 35,
        "events_sha256": events_digest(EVENTS),
        **over,
    }
    if "part_commits" not in over:
        kwargs["part_commits"] = {
            p: {"commit": "64b64ad", "source": "log"}
            for p in present_parts(
                arms=kwargs["arms"],
                knn=kwargs["knn"],
                tod_matched_rate=kwargs["positive"].tod_matched_rate,
                fidelity=kwargs["fidelity"],
                recall=kwargs["positive"].recall,
                diurnality=kwargs["diurnality"],
            )
        }
    return compose_phase4_enrichment_control(**kwargs)


class TestComposition:
    @pytest.mark.parametrize("n", [1, 2, 4])
    def test_c_is_refused_unless_it_holds_one_reading_per_fidelity_replicate(self, n: int) -> None:
        """Oracle: §6.8 item 5 (c), "measured on ... (a-iv)'s replicates", of which there are
        three. Replicate 0's reading alone was the pre-2026-11-28 verdict, and it is refused."""
        with pytest.raises(ValueError):
            _compose(diurnality=_DIURNAL[:1] * n)
        assert _compose().diurnality == _DIURNAL

    def test_complete_and_passing(self) -> None:
        result = _compose()
        assert result.type_i.passed is True and result.positive.discrimination_passed is True
        assert result.passed and result.synthetic_stand_in is False
        assert result.config_echo["n_reps"] == 9_900
        assert (result.config_echo["seed"], result.config_echo["alpha"]) == (RNG_SEED, 0.01)

    @pytest.mark.parametrize(
        "over",
        [
            {"arms": _arms(failing="era_1")},
            {"arms": _arms(failing="null_substrate")},
            {"knn": _knn(failing="newyear_1")},
            {
                "fidelity": ScanFidelity(
                    q=(20.0, 15.0, 10.0),
                    pooled_q=45.0,
                    band=38.94,
                    passed=False,
                    lag1=(0.66,) * 3,
                    lag2=(0.33,) * 3,
                    headline_p=(0.5,) * 3,
                )
            },
        ],
    )
    def test_each_part_alone_fails_a(self, over: dict[str, Any]) -> None:
        result = _compose(**over)
        assert result.type_i.passed is False and not result.passed

    @pytest.mark.parametrize(
        "over",
        [{"fidelity": None}, {"knn": []}, {"knn": _knn()[:-1]}, {"arms": _arms()[:-1]}],
    )
    def test_a_missing_part_is_not_recorded(self, over: dict[str, Any]) -> None:
        result = _compose(**over)
        assert result.type_i.passed is None and not result.passed

    def test_a_failure_outranks_a_missing_part(self) -> None:
        assert _compose(arms=_arms(failing="era_1"), fidelity=None).type_i.passed is False

    def test_a_verdict_with_nothing_failed_or_missing_records_no_failure_reason(self) -> None:
        """Oracle: what the field is for, the reasons a verdict failed or is incomplete; a
        complete, passing one has none. Whether a reason is recorded is pinned, never its words
        (``CLAUDE.md``'s message rule)."""
        result = _compose()
        assert result.passed is True and result.failure_reason is None

    @pytest.mark.parametrize(
        "over",
        [
            {"arms": _arms(failing="null_substrate")},
            {"knn": _knn(failing=STRUCTURED_MODELS[0].label)},
            {"fidelity": dataclasses.replace(_FIDELITY, pooled_q=50.0, passed=False)},
            {"positive": _positive(passed=False)},
            {"knn": []},
        ],
        ids=["an_a_arm", "an_a_iii_model", "a_iv_fidelity", "b_shortfall", "a_incomplete"],
    )
    def test_each_failure_alone_records_a_failure_reason(self, over: dict[str, Any]) -> None:
        """Oracle: as above; each case fails, or leaves incomplete, exactly one part, so the
        record states a reason exactly when that part's own is stated (end mutation campaign,
        batch C, ``phase4_enrichment_control.py`` 1307 to 1319: each reason could be dropped, or
        stated on a passing verdict, with every test green)."""
        result = _compose(**over)
        assert result.passed is False and result.failure_reason is not None

    @pytest.mark.parametrize(
        "over",
        [
            {"fidelity": None},
            {"knn": []},
            {"diurnality": None},
            {"positive": positive_control(_curves(), recall=None)},
        ],
    )
    def test_any_real_scan_part_missing_marks_a_stand_in(self, over: dict[str, Any]) -> None:
        result = _compose(**over)
        assert result.synthetic_stand_in is True
        assert result.config_echo["synthetic_stand_in"] is True

    @pytest.mark.parametrize(
        "over",
        [
            {
                "arms": [
                    type_i_arm(a.label, [0.005] * 200 + [0.5] * 9_700, alpha=0.001) for a in _arms()
                ]
            },
            {
                "arms": [
                    type_i_arm(a.label, [0.005] * 200 + [0.5] * 9_700, size=1e-30) for a in _arms()
                ]
            },
            {
                "knn": [
                    knn_crosscheck(m.label, [0.005] * 30 + [0.5] * 970, alpha=0.001)
                    for m in STRUCTURED_MODELS
                ]
            },
            {"fidelity": dataclasses.replace(_FIDELITY, band=60.0)},
        ],
        ids=["arms_at_alpha_0_001", "arms_at_size_1e-30", "knn_at_alpha_0_001", "fidelity_band_60"],
    )
    def test_a_part_read_off_the_registered_rule_is_refused(self, over: dict[str, Any]) -> None:
        """The echo states the registered α, size and band; a part read otherwise cannot hide in it.

        Twice-nominal arms read at α = 0.001, or at a size of 1e-30, composed into a verdict that
        said 0.01 and 0.005 / 8, and the gate kept Outcomes 1, 4, 5 and 13 (review, chunk 6, C2).
        """
        with pytest.raises(ValueError):
            _compose(**over)

    def test_each_composed_part_names_its_computing_commit(self) -> None:
        """Amendment 2026-10-02, fourth entry: the writer's commit vouched for parts it never ran."""
        result = _compose()
        assert set(result.part_commits) == set(_PARTS)
        assert result.part_commits["knn"] == {"commit": "64b64ad", "source": "log"}

    @pytest.mark.parametrize(
        ("labels", "tod_matched_rate", "named"),
        [
            (["null_substrate", "weekly_1"], None, True),
            (["null_substrate"], 0.0, True),
            (["null_substrate"], None, False),
            ([], None, False),
        ],
        ids=["a_structured_arm", "the_tod_placement", "the_null_arm_only", "no_arm"],
    )
    def test_the_response_is_a_part_where_it_was_read(
        self, labels: list[str], tod_matched_rate: float | None, named: bool
    ) -> None:
        """The structured arms and the ToD placement read the fitted response; nothing else does
        (amendment 2026-10-02, sixth entry). Recorded mappings read as the arms do."""
        built = [type_i_arm(label, [0.5] * 10) for label in labels]
        for arms in (built, [{"label": x} for x in labels]):
            parts = present_parts(
                arms=arms,
                knn=[],
                tod_matched_rate=tod_matched_rate,
                fidelity=None,
                recall=None,
                diurnality=None,
            )
            assert ("response" in parts) is named

    @pytest.mark.parametrize(
        "part_commits",
        [
            {},
            {"type_i": {"commit": "64b64ad", "source": "log"}},
            {p: {"commit": "64b64ad", "source": "log"} for p in _PARTS if p != "response"},
            {p: {"commit": "64b64ad", "source": "log"} for p in (*_PARTS, "extra")},
            {p: {"commit": "HEAD", "source": "log"} for p in _PARTS},
            {p: {"commit": "64b64ad", "source": "guess"} for p in _PARTS},
            {p: {"commit": "abc123", "source": "log"} for p in _PARTS},
            {p: {"commit": "a" * 41, "source": "log"} for p in _PARTS},
        ],
        ids=[
            "none",
            "one_part_only",
            "the_response_unnamed",
            "a_part_not_composed",
            "not_a_sha",
            "unknown_source",
            "hex_too_short",
            "hex_too_long",
        ],
    )
    def test_composition_refuses_commits_that_do_not_match_its_parts(
        self, part_commits: dict[str, Any]
    ) -> None:
        with pytest.raises(ValueError):
            _compose(part_commits=part_commits)

    def test_the_echoed_count_is_the_smallest_arm(self) -> None:
        arms = _arms()
        arms[3] = type_i_arm(arms[3].label, [0.5] * 500)
        assert _compose(arms=arms).config_echo["n_reps"] == 500


#: The main set's grid (§4.3), typed from the protocol: the only grid the gate admits (amendment
#: 2026-10-02). Composition only echoes the grid, so the gate tests can use it at no cost.
_MAIN_SET_GRID = ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_844)

#: The registered calendar's digest, typed from amendment 2026-11-15: the 465 accepted main-set
#: events of the 2026-09-26 snapshot on the main set 2000–2015, with the 2026-10-08 window repairs
#: and the 2026-11-13 dates. The only calendar the gate admits.
_REGISTERED_CALENDAR = "7710f01b8b9d95c5a416c96f7ac73944084be1a19ebae3b921565f1016701feb"


def _registered(**over: Any) -> Any:
    """A composition on the main set's grid and the registered calendar, (b) at its 800 floor."""
    return _compose(grid=_MAIN_SET_GRID, events_sha256=_REGISTERED_CALENDAR, **over)


class TestTheGateReadsIt:
    """The composed verdict, written by the writer, read by the real lock-in aggregator."""

    def _gate(self, tmp_path: Path, result: Any) -> Any:
        d = tmp_path / "verdicts"
        d.mkdir()
        write_phase4_enrichment_control_verdict(
            result, d / "p4c.json", timestamp=_FIXED, git_commit="deadbeef" * 5
        )
        config = tmp_path / "registered.yaml"
        config.write_text("# locked\n")
        past = time.time() - 3600
        os.utime(config, (past, past))
        return aggregate_verdicts(d, config)

    def _named(self, verdict: Any) -> list[str]:
        return [r for r in verdict.lock_in_failure_reasons if CONTROL_ID in r]

    def test_a_complete_passing_control_draws_nothing_on_its_own_account(
        self, tmp_path: Path
    ) -> None:
        verdict = self._gate(tmp_path, _registered())
        assert self._named(verdict) == [], self._named(verdict)
        assert not any(CONTROL_ID in f for f in verdict.config_audit_failures)

    def test_arms_that_do_not_state_their_streams_are_refused(self, tmp_path: Path) -> None:
        """Lens 3, I3: the 2026-10-16 arms, re-composed through the public composer.

        The echo was the constant table, so arms of unknown stream passed the stream audit. It is
        now built from the arms, and the gate refuses it.
        """
        result = _registered(arms=_arms(streams=False))
        assert set(result.config_echo["type_i_streams"].values()) == {None}
        verdict = self._gate(tmp_path, result)
        assert any("type_i_streams" in r for r in self._named(verdict)), self._named(verdict)

    @pytest.mark.parametrize(
        "grid",
        [
            GRID,
            ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_843),
            ControlGrid(datetime(2000, 1, 2, tzinfo=UTC), 5_844),
            ControlGrid(datetime(1998, 8, 1, tzinfo=UTC), 6_362),
            # The main set until amendment 2026-11-15 folded 2015 into it.
            ControlGrid(datetime(2000, 1, 1, tzinfo=UTC), 5_479),
        ],
        ids=[
            "150_days_in_2001",
            "one_day_short",
            "a_day_late",
            "the_whole_archive",
            "to_the_end_of_2014",
        ],
    )
    def test_a_grid_off_the_main_set_is_refused(self, tmp_path: Path, grid: ControlGrid) -> None:
        """§2.2 and §6.6 read the main set (amendment 2026-10-02; review chunk 6, K4)."""
        verdict = self._gate(tmp_path, _compose(grid=grid, events_sha256=_REGISTERED_CALENDAR))
        assert not verdict.lock_in_permitted
        assert any(r.startswith("REFUSAL") for r in self._named(verdict)), self._named(verdict)

    @pytest.mark.parametrize("n_events", [1, 35])
    def test_a_control_read_on_another_calendar_is_refused(
        self, tmp_path: Path, n_events: int
    ) -> None:
        """A passing control read on 1 or 35 events was admitted like the real 411 (I1)."""
        other = events_digest(list(EVENTS)[:n_events])
        verdict = self._gate(
            tmp_path, _compose(grid=_MAIN_SET_GRID, n_headline_events=n_events, events_sha256=other)
        )
        assert not verdict.lock_in_permitted
        assert any(r.startswith("REFUSAL") for r in self._named(verdict)), self._named(verdict)

    def test_b_below_its_floor_is_refused(self, tmp_path: Path) -> None:
        """(b) at 100 replicates a point, under the 800 floor (amendment 2026-10-02, fourth)."""
        verdict = self._gate(tmp_path, _registered(positive=_positive()))
        assert not verdict.lock_in_permitted
        assert any(r.startswith("REFUSAL") for r in self._named(verdict)), self._named(verdict)

    def test_the_echo_names_the_calendar_read(self) -> None:
        assert _compose().config_echo["calendar_sha256"] == events_digest(EVENTS)

    def test_a_failed_a_demotes(self, tmp_path: Path) -> None:
        verdict = self._gate(tmp_path, _registered(knn=_knn(failing="era_1")))
        reasons = verdict.unreachable_outcomes.get(5, [])
        assert any(CONTROL_ID in r and "failed" in r for r in reasons), reasons

    def test_a_stand_in_is_refused(self, tmp_path: Path) -> None:
        verdict = self._gate(tmp_path, _registered(fidelity=None))
        assert not verdict.lock_in_permitted
        assert any(
            r.startswith("REFUSAL") and CONTROL_ID in r and "synthetic-stand-in" in r
            for r in verdict.lock_in_failure_reasons
        )

    def test_the_verdict_is_plain_json(self, tmp_path: Path) -> None:
        path = tmp_path / "p4c.json"
        write_phase4_enrichment_control_verdict(
            _compose(), path, timestamp=_FIXED, git_commit="deadbeef" * 5
        )
        payload = json.loads(path.read_text())
        assert payload["control_id"] == CONTROL_ID
        assert payload["result"]["type_i"]["passed"] is True
        assert payload["result"]["positive"]["power_aligned_run"] == {"0.0": 0.0, "0.08": 1.0}


@pytest.mark.parametrize("placement", ["independent_run", "tod_matched"])
@pytest.mark.parametrize(("k", "passed"), [(16, True), (17, False)])
def test_a_null_placement_is_read_at_alpha_plus_three_se(
    placement: str, k: int, passed: bool
) -> None:
    """At 800 replicates and α = 0.01 the Wald rule is 0.01 + 3·√(0.0099/800) = 0.02055: 16 of 800
    passes, 17 fails (amendment 2026-10-02, fifth entry). The reader's fixtures sat at 0 and 5 of
    100, so any tolerance in [0, 0.05) passed (round 7, V5)."""
    hit, miss = [0.001] * 800, [0.5] * 800
    null = [0.001] * k + [0.5] * (800 - k)
    curves = {
        "aligned_run": {0.0: miss, 0.08: hit},
        "aligned_central": {0.0: miss, 4.0: hit},
        "independent_run": {0.0: miss, 0.08: null if placement == "independent_run" else miss},
        "tod_matched": {0.08: null if placement == "tod_matched" else miss},
    }
    assert positive_control(curves, recall=_EQUAL).discrimination_passed is passed


@pytest.mark.parametrize("placement", ["independent_run", "tod_matched"])
def test_a_two_window_event_is_moved_with_its_gap(placement: str) -> None:
    """A run is moved whole: its positions relative to its first are the event's own. The tests
    compared only total sizes, which a placement collapsing every run to one block also matches
    (round 7, V6). Event 7 is the fixture's only multi-window event."""
    seven = [e for e in EVENTS if e.event_id == 7]
    own = event_positions(GRID, seven)
    occupied = np.zeros(GRID.n_windows, dtype=bool)
    occupied[event_positions(GRID, list(EVENTS))] = True
    moved = control._placement_positions(GRID, seven, placement, occupied, np.random.default_rng(0))
    np.testing.assert_array_equal(moved - moved[0], own - own[0])


@pytest.mark.parametrize(
    ("qs", "passed"), [((15.0, 15.0, 15.0), False), ((13.0, 12.0, 13.9375), True)]
)
def test_fidelity_reads_the_pooled_q(
    monkeypatch: pytest.MonkeyPatch, qs: tuple[float, ...], passed: bool
) -> None:
    """(a-iv) reads the sum of the three Q against 38.94: each replicate below the band, the sum
    above it, fails (round 7, B2)."""
    it = iter(qs)
    monkeypatch.setattr(control, "box_pierce", lambda *a, **k: next(it))
    fields = TestScanFidelity()._fields()
    assert scan_fidelity(fields, EVENTS).passed is passed


#: A grid holding New-Year events, so the headline is not every event, as on the registered
#: calendar (465 accepted, 429 headline). Every other fixture's events are all headline events,
#: so a block reading every event passed (round 8, LB3).
_NY_GRID = ControlGrid(datetime(2001, 11, 1, tzinfo=UTC), 150)
_NY_EVENTS = [
    EventWindow(
        i,
        pd.Timestamp(_NY_GRID.start) + pd.Timedelta(days=7 * i, hours=i % 20),
        pd.Timestamp(_NY_GRID.start) + pd.Timedelta(days=7 * i, hours=i % 20, minutes=60),
    )
    for i in range(1, 20)
] + [
    EventWindow(
        90 + d,
        pd.Timestamp(f"2002-01-0{d} 08:00", tz="UTC"),
        pd.Timestamp(f"2002-01-0{d} 14:00", tz="UTC"),
    )
    for d in (1, 2, 3)
]


class TestTheBlocksReadTheHeadline:
    """Each §6.8.5 reader computes on the headline, not every event: the result equals the
    reader's on the headline alone, and the filter removed changes it (the fixture can see it)."""

    @staticmethod
    def _every_event(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(control, "_headline", lambda events: tuple(events))

    def test_the_type_i_block(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from gcpsig.anomaly.enrichment import aggregate_event_arms

        headline = list(aggregate_event_arms(_NY_EVENTS).headline)
        assert len(headline) < len(_NY_EVENTS)
        kw: dict[str, Any] = {"arm": "null_substrate", "first": 0, "count": 4}
        got = phase4_type_i_block(_NY_GRID, _NY_EVENTS, **kw)
        np.testing.assert_array_equal(got, phase4_type_i_block(_NY_GRID, headline, **kw))
        self._every_event(monkeypatch)
        assert not np.array_equal(got, phase4_type_i_block(_NY_GRID, _NY_EVENTS, **kw))

    def test_the_aligned_positive_block(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from gcpsig.anomaly.enrichment import aggregate_event_arms

        headline = list(aggregate_event_arms(_NY_EVENTS).headline)
        kw: dict[str, Any] = {"placement": "aligned_run", "magnitude": 0.05, "first": 0, "count": 4}
        got = phase4_positive_block(_NY_GRID, _NY_EVENTS, **kw)
        np.testing.assert_array_equal(got, phase4_positive_block(_NY_GRID, headline, **kw))
        self._every_event(monkeypatch)
        assert not np.array_equal(got, phase4_positive_block(_NY_GRID, _NY_EVENTS, **kw))

    def test_the_fidelity_scans_headline_p(self) -> None:
        from gcpsig.anomaly.enrichment import aggregate_enrichment, aggregate_event_arms

        fields = []
        for seed in range(3):
            rng = np.random.default_rng(seed)
            scores = null_substrate_scores(_NY_GRID.n_windows, rng)
            keep = production_keep_mask(_NY_GRID.n_windows, rng)
            fields.append(
                build_aggregate_score_field(
                    score_frame(_NY_GRID, scores, keep),
                    start_date=_NY_GRID.start,
                    end_date=_NY_GRID.end,
                )
            )
        got = scan_fidelity(fields, _NY_EVENTS).headline_p
        headline = aggregate_event_arms(_NY_EVENTS).headline
        assert got == tuple(aggregate_enrichment(f, headline).p_value for f in fields)
        assert got != tuple(aggregate_enrichment(f, _NY_EVENTS).p_value for f in fields)


#: The end-to-end grid: 101 whole weeks, so p < 0.01 is reachable (the smallest p is 1/101) by a
#: calendar that tops both rules; ``GRID``'s 22 weeks cannot reach it. Kept short of
#: ``_POSITIVE_GRID`` because every type-I model runs here, bursts included, whose per-second
#: arithmetic grows with the span.
_E2E_GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=UTC), 707)


class TestEndToEnd:
    def test_the_score_level_parts_run_and_compose_as_a_stand_in(self) -> None:
        """A run magnitude of 2.0, not 0.5: the min-p counts the other rule's top shift against the
        calendar, so on 101 weeks the calendar must top both rules to reach p = 1/101."""
        result = run_phase4_enrichment_control(
            _E2E_GRID,
            EVENTS,
            response=RESPONSE,
            commit="64b64ad",
            n_type_i=3,
            n_positive=3,
            run_magnitudes=(0.0, 2.0),
            central_magnitudes=(0.0, 4.0),
        )
        assert [a.label for a in result.type_i.arms] == [
            "null_substrate",
            *(m.label for m in STRUCTURED_MODELS),
        ]
        assert all(a.n_reps == 3 for a in result.type_i.arms)
        # No kNN check and no fidelity scan: (a) cannot be decided, and every arm passes at 0 of 3
        # (round 8, LB8: "in (None, False)" was forced by the missing parts).
        assert result.type_i.passed is None
        assert all(a.passed for a in result.type_i.arms)
        assert result.synthetic_stand_in is True
        assert result.positive.power_aligned_run[2.0] == 1.0
        assert result.config_echo["n_headline_events"] == 35
        assert result.config_echo["grid_days"] == 707
        assert result.config_echo["grid_start"] == "2001-03-01T00:00:00+00:00"
        assert result.config_echo["calendar_sha256"] == events_digest(EVENTS)

    def test_the_headline_count_and_the_calendar_are_the_events_read(self) -> None:
        """A New-Year event is in the calendar's digest and out of the headline count (round 7,
        B3: on the main fixture every event is in the headline, so the two could be swapped)."""
        start = datetime(2001, 11, 1, tzinfo=UTC)
        events = [
            EventWindow(
                i,
                pd.Timestamp(start) + pd.Timedelta(days=7 * i, hours=i % 20),
                pd.Timestamp(start) + pd.Timedelta(days=7 * i, hours=i % 20, minutes=30),
            )
            for i in range(1, 8)
        ] + [
            EventWindow(
                99,
                pd.Timestamp("2002-01-01 10:00", tz="UTC"),
                pd.Timestamp("2002-01-01 11:00", tz="UTC"),
            )
        ]
        result = run_phase4_enrichment_control(
            ControlGrid(start, 150),
            events,
            response=RESPONSE,
            commit="64b64ad",
            n_type_i=2,
            n_positive=2,
            run_magnitudes=(0.0, 0.5),
            central_magnitudes=(0.0, 4.0),
        )
        assert result.config_echo["n_headline_events"] == 7
        assert result.config_echo["calendar_sha256"] == events_digest(events)


class TestTheCampaignsSurvivorsAtHead:
    """Closures for cr6's survivors in this module (``scripts/hpc/mutation/campaigns/README.md``)."""

    @pytest.mark.parametrize(
        "cls",
        [
            TypeIArm,
            KnnCrossCheck,
            ScanFidelity,
            ScanRecall,
            PositiveControlResult,
            DiurnalityResult,
            control.TypeIResult,
            control.Phase4EnrichmentControlResult,
        ],
    )
    def test_every_record_is_frozen(self, cls: Any) -> None:
        assert cls.__dataclass_params__.frozen

    def test_recall_reads_three_standard_errors(self) -> None:
        """§6.8 item 5 (b): equal when they differ by at most three SEs clustered by run."""
        assert control.RECALL_SE_MULTIPLE == 3.0

    def test_the_null_rate_tolerance_at_one_replicate(self) -> None:
        """The SE's denominator is the replicate count itself, one included."""
        assert control._null_rate_tolerance(0.01, 1) == pytest.approx(
            0.01 + 3.0 * math.sqrt(0.01 * 0.99), rel=1e-15
        )

    def test_an_arm_s_rate_is_its_share_rejected(self) -> None:
        assert type_i_arm("null_substrate", [0.001] * 3 + [0.5] * 97).rate == pytest.approx(0.03)

    def test_an_event_starting_on_the_main_set_s_first_second_is_in_it(self) -> None:
        first = EventWindow(
            1,
            pd.Timestamp("2000-01-01 00:00", tz="UTC"),
            pd.Timestamp("2000-01-01 01:00", tz="UTC"),
        )
        before = EventWindow(
            2,
            pd.Timestamp("1999-12-31 23:59", tz="UTC"),
            pd.Timestamp("2000-01-01 01:00", tz="UTC"),
        )
        assert control.main_set_events([first, before]) == [first]

    @pytest.mark.parametrize("block", ["type_i", "positive"])
    def test_an_empty_replicate_range_is_an_empty_block(self, block: str) -> None:
        """Count 0 is a range, not an error: the guard refuses negatives only."""
        if block == "type_i":
            got = phase4_type_i_block(GRID, EVENTS, arm="null_substrate", first=0, count=0)
        else:
            got = phase4_positive_block(
                GRID, EVENTS, placement="aligned_run", magnitude=0.0, first=0, count=0
            )
        assert got.shape == (0,)

    def test_positions_at_the_grid_s_edges_are_the_aggregates(self) -> None:
        """Oracle: the aggregate's overlap rule, at the first and last minutes of the grid,
        where the clips to the grid bite."""
        field = _field(np.zeros(GRID.n_windows))
        start = pd.Timestamp(GRID.start)
        end = start + pd.Timedelta(days=GRID.n_days)
        for windows in (
            [EventWindow(90, start, start + pd.Timedelta(minutes=10))],
            [EventWindow(91, end - pd.Timedelta(minutes=10), end)],
            # Straddling the end: only here does the clip to the last window bind (cr6, ``:580``).
            [EventWindow(92, end - pd.Timedelta(minutes=10), end + pd.Timedelta(minutes=10))],
        ):
            got = event_positions(GRID, windows)
            np.testing.assert_array_equal(got, _event_grid_indices(windows, field))
            assert got.min() >= 0 and got.max() <= GRID.n_windows - 1

    def test_the_central_window_is_clipped_to_the_grid_s_start(self) -> None:
        """An event in the grid's first minute centres before window 0. (The clip at the last
        window never binds for an event inside the grid: its centre rounds to N - 2 at most.)"""
        start = pd.Timestamp(GRID.start)
        assert (
            central_position(GRID, [EventWindow(90, start, start + pd.Timedelta(seconds=60))]) == 0
        )

    @pytest.mark.parametrize("placement", ["independent_run", "tod_matched"])
    def test_an_asymmetric_run_keeps_its_shape_and_time_of_day(self, placement: str) -> None:
        """A run whose gaps are not symmetric: a mirrored run passed V6's event 7, which is
        (cr6, ``phase4_enrichment_control.py:625-634``). ToD-matched also keeps each window's
        time of day."""
        start = pd.Timestamp(GRID.start)
        run = [
            EventWindow(90, start + pd.Timedelta(days=60, hours=10), start + pd.Timedelta(days=60, hours=10, minutes=30)),
            EventWindow(90, start + pd.Timedelta(days=61, hours=10), start + pd.Timedelta(days=61, hours=13)),
        ]  # fmt: skip
        own = event_positions(GRID, run)
        occupied = np.zeros(GRID.n_windows, dtype=bool)
        occupied[event_positions(GRID, list(EVENTS))] = True
        occupied[own] = True
        moved = control._placement_positions(
            GRID, run, placement, occupied, np.random.default_rng(0)
        )
        np.testing.assert_array_equal(moved - moved[0], own - own[0])
        if placement == "tod_matched":
            np.testing.assert_array_equal(moved % WINDOWS_PER_DAY, own % WINDOWS_PER_DAY)

    def test_a_run_with_nowhere_to_go_is_dropped(self) -> None:
        occupied = np.ones(GRID.n_windows, dtype=bool)
        moved = control._placement_positions(
            GRID, list(EVENTS), "independent_run", occupied, np.random.default_rng(0)
        )
        assert moved.shape == (0,) and moved.dtype == np.int64

    def test_recall_keeps_two_positions_clear_of_every_event_window(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the event mask dilated by two positions each way, by brute force; a 900-s
        window reaches two 300-s strides past its start (cr6, ``:662-664``)."""
        seen: dict[str, Any] = {}
        real = control._placement_positions

        def capture(grid: Any, headline: Any, placement: str, occupied: Any, rng: Any) -> Any:
            seen[placement] = occupied.copy()
            return real(grid, headline, placement, occupied, rng)

        monkeypatch.setattr(control, "_placement_positions", capture)
        recall_placements(GRID, EVENTS)
        events = event_positions(GRID, list(EVENTS))
        want = np.zeros(GRID.n_windows, dtype=bool)
        for p in events:
            want[max(0, p - 2) : p + 3] = True
        np.testing.assert_array_equal(seen["independent_run"], want)
        np.testing.assert_array_equal(np.flatnonzero(seen["aligned_run"]), events)

    def test_the_positive_block_keeps_moved_runs_off_every_event(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The mask a placement must avoid is every event window (cr6, ``:706``)."""
        seen: list[Any] = []
        real = control._placement_positions

        def capture(grid: Any, headline: Any, placement: str, occupied: Any, rng: Any) -> Any:
            seen.append(occupied.copy())
            return real(grid, headline, placement, occupied, rng)

        monkeypatch.setattr(control, "_placement_positions", capture)
        phase4_positive_block(
            GRID, EVENTS, placement="independent_run", magnitude=0.0, first=0, count=1
        )
        np.testing.assert_array_equal(np.flatnonzero(seen[0]), event_positions(GRID, list(EVENTS)))

    def test_only_the_tod_placement_reads_the_diurnal_structure(self) -> None:
        """(cr6, ``:716``): the aligned placement is unchanged by a response it does not read; the
        ToD-matched one carries whichever response it is given."""
        kw: dict[str, Any] = {"magnitude": 0.0, "first": 0, "count": 2}
        np.testing.assert_array_equal(
            phase4_positive_block(GRID, EVENTS, placement="aligned_run", **kw),
            phase4_positive_block(
                GRID, EVENTS, placement="aligned_run", diurnal_response=RESPONSE, **kw
            ),
        )
        strong = dataclasses.replace(RESPONSE, variance=RESPONSE.variance * 50)
        assert not np.array_equal(
            phase4_positive_block(
                GRID, EVENTS, placement="tod_matched", diurnal_response=RESPONSE, **kw
            ),
            phase4_positive_block(
                GRID, EVENTS, placement="tod_matched", diurnal_response=strong, **kw
            ),
        )

    def test_power_exactly_at_the_target_reaches_it(self) -> None:
        """640 of 800 hits is 0.80: reaching the target means at least it (cr6, ``:893-894``)."""
        at, miss = [0.001] * 640 + [0.5] * 160, [0.5] * 800
        curves = {
            "aligned_run": {0.0: miss, 0.08: at},
            "aligned_central": {0.0: miss, 4.0: at},
            "independent_run": {0.0: miss, 0.08: miss},
            "tod_matched": {0.08: miss},
        }
        assert control.TARGET_POWER == 0.80
        assert positive_control(curves, recall=_EQUAL).discrimination_passed is True

    def test_the_tod_amplitude_is_half_the_range_of_the_mean_by_time_of_day(self) -> None:
        """Even windows of the day 1.0, odd ones 1.001, and day 0's window 0 is 301.0: the mean
        there is 3.0 and its median 1.0, so the amplitude is (3 - 1) / 2 = 1 (cr6, ``:943-946``).
        The odd windows keep the field from being constant, which the period correlation needs."""
        base = _field(np.zeros(GRID.n_windows))
        values = 1.0 + 0.001 * (np.arange(GRID.n_windows) % 2)
        values[0] = 301.0
        field = dataclasses.replace(
            base, values=values, present=np.ones(GRID.n_windows, dtype=bool)
        )
        assert diurnality_from_field(field).tod_amplitude == 1.0

    def test_a_full_forty_hex_commit_is_a_commit(self) -> None:
        """The Atlas logs attest 40-hex heads; the length rule's upper end admits them."""
        full = "64b64ad52a5cb95f5daf30ed715009e215588f18"
        result = _compose(part_commits={p: {"commit": full, "source": "log"} for p in _PARTS})
        assert result.part_commits["type_i"]["commit"] == full

    def test_the_writer_refuses_to_overwrite_by_default(self, tmp_path: Path) -> None:
        path = tmp_path / "p4c.json"
        write_phase4_enrichment_control_verdict(
            _compose(), path, timestamp=_FIXED, git_commit="deadbeef" * 5
        )
        with pytest.raises(FileExistsError):
            write_phase4_enrichment_control_verdict(
                _compose(), path, timestamp=_FIXED, git_commit="deadbeef" * 5
            )


class TestPartStreams:
    @pytest.mark.parametrize("part", ["fidelity", "diurnality", "recall"])
    def test_each_scan_part_names_the_archive_stream_it_reads(self, part: str) -> None:
        """Oracle: §6.8.5 (c). Diurnality reads the fidelity replicates, so a composition holding
        it alone left the stream out of the echo the gate audits (lens 3)."""
        assert part_streams([part], [])["scan_archive_stream"] == SCAN_ARCHIVE_STREAM

    def test_a_part_with_no_scan_names_no_archive_stream(self) -> None:
        assert "scan_archive_stream" not in part_streams(["positive"], [])
