"""§9.4's search ranges for §6.9.4's two arms on the central reading (amendment 2026-12-09, fifth
and eleventh entries).

Oracles: §4.5's criterion 5 as the matcher reads it (``matching.COVERAGE_TOLERANCE``, a tenth,
compared exactly), the exact binomial tail (scipy), and amendment 2026-12-09 (eleventh entry)'s rule
as its decided text states it: the ladder 0.00025 × 2ᵏ, k = 0…11, read upward, a rung holding when
the median over replicates of the share of event windows keeping ten baselines is at least 99% of
the same median at the background alone, the top the rung before the first that fails (0.00025 if
the first fails, 0.512 if none does), and the range (0, top] searched from an eighth of the top.
"""

from __future__ import annotations

import importlib.util
import math
import statistics
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from scipy.stats import binom

from gcpsig.eventset import matching
from gcpsig.paths.window import NULL_FRACTION_BAR

_PATH = Path(__file__).parents[2] / "scripts" / "study1_battery_calibration.py"


def _load() -> ModuleType:
    name = "study1_battery_calibration"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bc = _load()


def _period() -> ModuleType:
    name = "study1_period_battery_calibration"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _PATH.with_name(f"{name}.py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _exceeds(eggs: int, rate: float) -> float:
    """The chance a window of ``eggs`` eggs at per-cell rate ``rate`` misses more than a tenth."""
    cells = eggs * bc.T_SECONDS
    bound = matching.COVERAGE_TOLERANCE * cells
    assert bound.denominator == 1  # a tenth of whole seconds × eggs: an exact count
    return float(binom.sf(int(bound), cells, rate))


class TestThePerCellArmsCentralTop:
    """Amendment 2026-12-09 (fifth entry): (0, 0.08], below criterion 5's tenth against a complete
    baseline."""

    def test_its_top_keeps_every_window_of_five_eggs_or_more_within_the_tenth(self) -> None:
        low, _, top = bc.MAGNITUDE_RANGE["missing_cell"]
        assert (low, top) == (0.0, 0.08)
        assert bc.COVERAGE_MIN_EGGS * bc.T_SECONDS == 4_500
        # The draft's figure, 7.6 × 10⁻⁷ at 4,500 cells, and below the standard on every roster
        # from five eggs to the unthinned geometry's largest, 138.
        assert _exceeds(bc.COVERAGE_MIN_EGGS, top) == pytest.approx(7.624e-7, rel=1e-3)
        assert all(_exceeds(n, top) < bc.TAIL_STANDARD for n in range(bc.COVERAGE_MIN_EGGS, 139))

    def test_five_eggs_is_the_smallest_window_it_holds(self) -> None:
        top = bc.MAGNITUDE_RANGE["missing_cell"][2]
        assert _exceeds(bc.COVERAGE_MIN_EGGS - 1, top) >= bc.TAIL_STANDARD

    def test_the_bound_itself_would_lose_half_the_windows(self) -> None:
        # Why the top sits below the tenth: at 0.10 the realised share straddles the bound.
        tenth = float(matching.COVERAGE_TOLERANCE)
        assert _exceeds(5, tenth) == pytest.approx(0.49, abs=0.01)
        assert _exceeds(65, tenth) == pytest.approx(0.50, abs=0.01)
        top = bc.MAGNITUDE_RANGE["missing_cell"][2]
        assert top < tenth

    def test_the_doubling_from_its_guess_meets_the_top_at_its_fourth_point(self) -> None:
        _, guess, top = bc.MAGNITUDE_RANGE["missing_cell"]
        path = [guess * 2.0**k for k in range(4)]
        assert path[-1] == top
        # Through size(): a median that never reaches the threshold reads 0.01 … 0.08, then stops.
        seen: list[float] = []

        def never(m: float) -> float:
            seen.append(m)
            return 0.0

        result = bc.size(never, "missing_cell", threshold=1.0)
        assert result["status"] == "unreachable" and result["magnitude"] == top
        assert seen == path


class TestThePerCellArmsPeriodTop:
    """Amendment 2026-12-09 (fifth entry): the period reading's per-cell grid ends at §4.2's bar,
    beyond which the archive run admits no tile of the arm; its outage grid stands. Amendment
    2026-12-11 (second entry): the bar is read on a tile's whole null share, so under a cell
    background b the top is (bar − b)/(1 − b); a design run, with none, keeps the bar. Oracle: the
    decided text's figures, 0.30 and 0.29/0.99, and the identity 1 − (1 − top)(1 − b) = bar."""

    def test_without_a_background_its_grid_ends_at_the_null_fraction_bar(self) -> None:
        period = _period()
        assert period.GRID_RANGE["missing_cell"] == (1e-3, float(NULL_FRACTION_BAR))
        assert period.grid_range(None) == period.GRID_RANGE
        points = period.grid("missing_cell", None)
        assert points[0] == pytest.approx(1e-3) and points[-1] == pytest.approx(0.30)
        assert len(points) == period.GRID_POINTS
        assert period.GRID_RANGE["missing_outage"] == (5e-3, 0.95)

    @pytest.mark.parametrize("outage", [0.0, 0.01, 0.02])
    def test_under_the_lock_s_cell_background_it_ends_at_0_29_over_0_99(
        self, outage: float
    ) -> None:
        period = _period()
        background = bc.Background(0.01, outage)
        top = period.grid("missing_cell", background)[-1]
        assert top == pytest.approx(0.29 / 0.99, abs=1e-15)
        assert 1.0 - (1.0 - top) * (1.0 - 0.01) == pytest.approx(0.30, abs=1e-15)
        # Only the per-cell arm's top moves: the outage arm and every other kind keep their range.
        moved = period.grid_range(background)
        assert {k: v for k, v in moved.items() if k != "missing_cell"} == {
            k: v for k, v in period.GRID_RANGE.items() if k != "missing_cell"
        }
        assert moved["missing_cell"][0] == period.GRID_RANGE["missing_cell"][0]


# ---------------------------------------------------------------------------
# Amendment 2026-12-09 (eleventh entry): the outage arm's central top, computed from the harness's
# matching
# ---------------------------------------------------------------------------


def _shares(value: float, n: int = 100) -> list[float]:
    return [value] * n


def _read(by_rung: dict[float, list[float]], background: float = 1.0) -> dict[str, Any]:
    out: dict[str, Any] = bc.read_outage_ladder(_shares(background), by_rung)
    return out


class TestTheOutageLadder:
    def test_it_is_the_decided_ladder(self) -> None:
        assert bc.OUTAGE_LADDER == tuple(0.00025 * 2**k for k in range(12))
        assert bc.OUTAGE_LADDER[0] == 0.00025 and bc.OUTAGE_LADDER[-1] == 0.512
        assert (bc.OUTAGE_HOLD_SHARE, bc.OUTAGE_LADDER_REPLICATES) == (0.99, 100)

    def test_the_top_is_the_rung_before_the_first_that_fails(self) -> None:
        ladder = bc.OUTAGE_LADDER
        rungs = {m: _shares(1.0 if k < 5 else 0.5) for k, m in enumerate(ladder)}
        out = _read(rungs)
        assert out["top"] == ladder[4] and out["next"] is None
        # It read rungs 0 to 5, the fifth failing, and records each rung's two medians.
        assert [r["magnitude"] for r in out["rungs"]] == list(ladder[:6])
        assert [r["holds"] for r in out["rungs"]] == [True] * 5 + [False]
        assert all(r["background_median"] == 1.0 for r in out["rungs"])

    def test_the_first_rung_failing_leaves_the_floor_and_none_failing_the_ladder_s_top(
        self,
    ) -> None:
        ladder = bc.OUTAGE_LADDER
        assert _read({m: _shares(0.0) for m in ladder})["top"] == ladder[0]
        assert _read({m: _shares(1.0) for m in ladder})["top"] == ladder[-1]

    def test_a_rung_holds_at_exactly_99_percent_and_fails_just_below(self) -> None:
        ladder = bc.OUTAGE_LADDER
        background = 0.96
        at = bc.OUTAGE_HOLD_SHARE * background
        holds = bc.read_outage_ladder(_shares(background), {ladder[0]: _shares(at)})
        assert holds["rungs"][0]["holds"] is True and holds["next"] == ladder[1]
        below = math.nextafter(at, 0.0)
        fails = bc.read_outage_ladder(_shares(background), {ladder[0]: _shares(below)})
        assert fails["rungs"][0]["holds"] is False and fails["top"] == ladder[0]

    def test_the_median_is_over_the_replicates_shares(self) -> None:
        ladder = bc.OUTAGE_LADDER
        background = [0.9] * 50 + [1.0] * 50  # median 0.95
        rung = [0.0] * 49 + [0.95 * 0.99] * 51  # median 0.9405 = 0.99 × 0.95: holds
        out = bc.read_outage_ladder(background, {ladder[0]: rung})
        assert out["rungs"][0]["background_median"] == statistics.median(background)
        assert out["rungs"][0]["median"] == statistics.median(rung)
        assert out["rungs"][0]["holds"] is True
        # The mean would have failed it.
        assert statistics.fmean(rung) < 0.99 * statistics.fmean(background)

    def test_a_share_that_rises_again_does_not_lift_the_top_past_a_failure(self) -> None:
        ladder = bc.OUTAGE_LADDER
        rungs = {m: _shares(0.5 if k == 3 else 1.0) for k, m in enumerate(ladder)}
        assert _read(rungs)["top"] == ladder[2]

    def test_a_rung_not_yet_read_is_owed_and_sets_no_top(self) -> None:
        ladder = bc.OUTAGE_LADDER
        out = _read({ladder[0]: _shares(1.0), ladder[2]: _shares(1.0)})
        assert out["top"] is None and out["next"] == ladder[1]
        assert [r["magnitude"] for r in out["rungs"]] == [ladder[0]]

    def test_a_share_is_each_replicate_s_full_set_count_over_its_events(self) -> None:
        windows = {"events": 8, "events_full": 6}
        assert bc.full_share(windows) == 0.75


class TestTheOutageArmsRangeIsThePlans:
    """Amendment 2026-12-09 (eleventh entry): "``MAGNITUDE_RANGE["missing_outage"]``: no longer a
    constant. It becomes ``(0.0, top / 8, top)``, read from the computed top, so ``size`` reads
    top/8, top/4, top/2 and top, and reports ``unreachable`` at the top"; through ``size_cell``, the
    ``size`` step's call, under the plan ``configure`` read."""

    @pytest.fixture(autouse=True)
    def _restore(self) -> Any:
        yield
        bc.configure({})

    def _size(
        self, monkeypatch: pytest.MonkeyPatch, plan: dict[str, Any]
    ) -> tuple[Any, list[float]]:
        seen: list[float] = []

        def never(*args: Any, **kwargs: Any) -> float:
            seen.append(args[3])
            return 0.0

        monkeypatch.setattr(bc, "sizing_median", never)
        bc.configure(plan)
        result = bc.size_cell(None, 0, bc.Cell("missing_outage"), 2, 1)
        return result, seen

    def test_the_search_reads_an_eighth_of_the_plan_s_top_doubling_to_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        top = bc.OUTAGE_LADDER[5]
        result, seen = self._size(monkeypatch, {"outage_top": top, "threshold": 1.0})
        assert seen == [top / 8, top / 4, top / 2, top]
        assert result["status"] == "unreachable" and result["magnitude"] == top

    def test_a_plan_without_a_top_cannot_size_the_arm(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        with pytest.raises(ValueError):
            self._size(monkeypatch, {"threshold": 1.0})

    def test_a_top_off_the_ladder_is_refused(self) -> None:
        with pytest.raises(ValueError):
            bc.configure({"outage_top": 0.003})
