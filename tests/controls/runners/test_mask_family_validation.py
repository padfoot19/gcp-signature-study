"""§6.9.9's validation (amendment 2026-12-03, first and second entries).

Oracles:
- the simulations against generator (v)'s definition: balanced signs summing to 0, loadings of
  √ρ, the instrumental one on the PEAR and Orion eggs alone in the phase map's order, and each
  loaded pair's correlation near sᵢsⱼρ at a large ρ;
- common random numbers: a set's null draws the same under both simulations and every multiple;
- the schedule against §9.2's period-floor rule as amended for §6.9.9: seven search multiples,
  two more on the short side, then one final run of each simulation at the crossing;
- the verdict's two lines against an exact binomial computed here from ``math.comb``.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pytest

from gcpsig.alternatives import mask_family as mf
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners import mask_family_validation as mv

REASON = "unit test of §6.9.9's validation"
PEAR, ORION, MIND, OTHER = "PEAR_portable", "Orion", "Mindsong", "other"
T0 = datetime(2006, 3, 1, 10, 0, tzinfo=UTC)


def _event(i: int, fams: tuple[str, ...]) -> mv.ValidationEvent:
    return mv.ValidationEvent(i, T0.replace(day=1 + i), tuple(range(1, len(fams) + 1)), fams)


FAMS = (ORION, ORION, ORION, PEAR, MIND, MIND, MIND, OTHER)


class TestTheGeometry:
    def test_the_battery_plan_s_thinned_geometry_is_read(self) -> None:
        plan = {
            "geometries": [
                {"name": "tuning", "events": []},
                {
                    "name": "main_thinned",
                    "events": [
                        {
                            "event_id": 4,
                            "t_start": T0.isoformat(),
                            "eggs": [7, 9],
                            "families": [ORION, MIND],
                        }
                    ],
                },
            ]
        }
        got = mv.events_from_battery_plan(plan)
        assert got == (mv.ValidationEvent(4, T0, (7, 9), (ORION, MIND)),)
        assert (
            mv.family_lookup(got)(9, T0) == MIND
            and mv.family_lookup(got)(9, T0.replace(year=2007)) == OTHER
        )

    @pytest.mark.parametrize(
        "plan",
        [
            {"geometries": [{"name": "main_upper", "events": []}]},
            {
                "geometries": [
                    {
                        "name": "main_thinned",
                        "events": [
                            {
                                "event_id": 1,
                                "t_start": T0.isoformat(),
                                "eggs": [1, 2],
                                "families": [ORION],
                            }
                        ],
                    }
                ]
            },
        ],
    )
    def test_a_plan_without_the_geometry_or_with_a_family_short_is_refused(
        self, plan: dict[str, Any]
    ) -> None:
        with pytest.raises(ValueError):
            mv.events_from_battery_plan(plan)


class TestTheSimulations:
    def test_genuine_loads_every_egg_with_balanced_signs(self) -> None:
        rng = np.random.default_rng(1)
        load = mv.loadings(_event(0, FAMS), "genuine", 0.04, sign_rng=rng, phase_rank={})
        assert np.allclose(np.abs(load), 0.2) and load.sum() == pytest.approx(0.0)

    def test_instrumental_loads_the_mask_eggs_alone_in_the_phase_map_s_order(self) -> None:
        rank = {1: 0.9, 2: 0.1, 3: 0.5, 4: 0.3, 5: 0.0, 6: 0.0, 7: 0.0, 8: 0.0}
        load = mv.loadings(
            _event(0, FAMS),
            "instrumental",
            0.04,
            sign_rng=np.random.default_rng(1),
            phase_rank=rank,
        )
        # Deterministic eggs 1-4 by rank: 2 (0.1), 4 (0.3), 3 (0.5), 1 (0.9) -> +, +, -, -.
        assert list(load[:4] / 0.2) == pytest.approx([-1.0, 1.0, -1.0, 1.0])
        assert list(load[4:]) == [0.0] * 4

    def test_an_odd_count_leaves_its_middle_egg_unloaded(self) -> None:
        fams = (ORION, ORION, PEAR, MIND)
        rank = {1: 0.1, 2: 0.2, 3: 0.3, 4: 0.4}
        load = mv.loadings(
            _event(0, fams),
            "instrumental",
            0.25,
            sign_rng=np.random.default_rng(1),
            phase_rank=rank,
        )
        assert list(load / 0.5) == pytest.approx([1.0, 0.0, -1.0, 0.0])

    def test_a_loaded_pair_s_correlation_is_near_its_sign_times_rho(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """At ρ = 0.3 a 900-s window resolves the sign and size of each loaded pair."""
        events = (_event(0, FAMS),)
        rho = 0.3
        multiple = rho / rho_window_equivalent(len(FAMS), mv.T_SECONDS)
        central = mv.draw_set(events, "instrumental", multiple, 0)
        r = np.asarray(np.corrcoef(central.events[0].trial_sums.astype(np.float64), rowvar=False))
        rank_rng = np.random.default_rng(mv._seq(0, mv._DRAW_PHASE))
        rank = {egg: float(rank_rng.random()) for egg in range(1, 9)}
        load = mv.loadings(
            events[0], "instrumental", rho, sign_rng=np.random.default_rng(0), phase_rank=rank
        )
        s = np.sign(load)
        for i in range(4):
            for j in range(i + 1, 4):
                assert r[i, j] == pytest.approx(s[i] * s[j] * rho, abs=0.1)
        assert abs(r[4, 5]) < 0.1 and abs(r[0, 4]) < 0.1

    def test_the_null_draws_are_common_to_both_simulations_and_every_multiple(self) -> None:
        events = (_event(0, FAMS), _event(1, FAMS))
        a = mv.draw_set(events, "genuine", 2.0, 3)
        b = mv.draw_set(events, "instrumental", 5.0, 3)
        for x, y in zip(a.baselines, b.baselines, strict=True):
            assert np.array_equal(x.trial_sums, y.trial_sums)
        # The eggs neither simulation loads (instrumental: Mindsong and other) keep their draw.
        assert np.array_equal(a.events[0].trial_sums[:, 7], b.events[0].trial_sums[:, 7]) is False
        assert np.array_equal(
            b.events[0].trial_sums[:, 4:],
            mv.draw_set(events, "instrumental", 9.0, 3).events[0].trial_sums[:, 4:],
        )
        assert a.baseline_events == (0,) * 10 + (1,) * 10 and a.event_ids == (0, 1)

    def test_a_magnitude_at_or_above_one_is_refused(self) -> None:
        events = (_event(0, FAMS),)
        too_big = 1.0 / rho_window_equivalent(len(FAMS), mv.T_SECONDS)
        with pytest.raises(ValueError):
            mv.draw_set(events, "genuine", too_big, 0)


def _runs(
    rates: dict[str, float], n: int = mv.SEARCH_SETS, provisional: float = 1.0
) -> dict[str, list[dict[str, Any]]]:
    """Planted runs: each named run's sets with the given fraction rejecting at Phase 5.

    A rejecting set reads p = 0.049 and the rest exactly 0.05, which does not reject: Phase 5
    rejects at p < 0.05, strictly, as §7.1 reads it.
    """
    out = {}
    for name, rate in rates.items():
        stage, _, key = name.split("_")
        multiple = provisional * mv.GRID_STEP ** int(key) if stage != "final" else provisional
        k = round(rate * n)
        out[name] = [
            {
                "multiple": multiple,
                "replicate": r,
                "phase5_p": 0.049 if r < k else 0.05,
                "mask_fires": False,
            }
            for r in range(n)
        ]
    return out


class TestTheSchedule:
    def test_first_the_seven_search_multiples(self) -> None:
        due = mv.next_runs({}, 2.0)
        assert [s.name for s in due] == [f"search_genuine_{k:+d}" for k in range(-3, 4)]
        assert [s.multiple for s in due] == pytest.approx(
            [2.0 * 2 ** (k / 3) for k in range(-3, 4)]
        )
        assert {s.sets for s in due} == {200}

    def test_a_crossing_inside_the_grid_schedules_one_final_run_of_each_simulation_there(
        self,
    ) -> None:
        rates = {
            f"search_genuine_{k:+d}": r
            for k, r in zip(range(-3, 4), (0.1, 0.3, 0.5, 0.7, 0.9, 0.95, 1.0), strict=True)
        }
        due = mv.next_runs(_runs(rates), 1.0)
        assert [(s.name, s.sets) for s in due] == [
            ("final_genuine_+0", 400),
            ("final_instrumental_+0", 400),
        ]
        # 0.80 between 0.7 at step 0 and 0.9 at step 1, linear in log₁₀: half a step.
        assert due[0].multiple == pytest.approx(2 ** (0.5 / 3))

    def test_no_crossing_extends_on_the_short_side_then_gives_up(self) -> None:
        low = {f"search_genuine_{k:+d}": 0.2 for k in range(-3, 4)}
        due = mv.next_runs(_runs(low), 1.0)
        assert [s.name for s in due] == ["extension_genuine_+4", "extension_genuine_+5"]
        still = {**low, "extension_genuine_+4": 0.3, "extension_genuine_+5": 0.4}
        assert mv.next_runs(_runs(still), 1.0) == []
        verdict = mv.compose_validation(_runs(still), provisional=1.0, config_echo={})
        assert verdict.point is None and not verdict.passed and verdict.reasons

    def test_a_curve_already_above_0_80_extends_downward(self) -> None:
        high = {f"search_genuine_{k:+d}": 0.95 for k in range(-3, 4)}
        assert [s.name for s in mv.next_runs(_runs(high), 1.0)] == [
            "extension_genuine_-4",
            "extension_genuine_-5",
        ]


def _exact_sf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, j) * p**j * (1 - p) ** (n - j) for j in range(k, n + 1))


def _complete(inst_fires: int, gen_fires: int) -> dict[str, list[dict[str, Any]]]:
    rates = {
        f"search_genuine_{k:+d}": r
        for k, r in zip(range(-3, 4), (0.1, 0.3, 0.5, 0.7, 0.9, 0.95, 1.0), strict=True)
    }
    runs = _runs(rates)
    point = mv.next_runs(runs, 1.0)[0].multiple
    for sim, fires in (("instrumental", inst_fires), ("genuine", gen_fires)):
        runs[f"final_{sim}_+0"] = [
            {"multiple": point, "replicate": r, "phase5_p": 0.5, "mask_fires": r < fires}
            for r in range(400)
        ]
    return runs


class TestTheVerdict:
    @pytest.mark.parametrize(
        ("inst", "gen"),
        [(320, 20), (319, 20), (320, 0), (400, 30)],
    )
    def test_its_two_lines(self, inst: int, gen: int) -> None:
        verdict = mv.compose_validation(_complete(inst, gen), provisional=1.0, config_echo={"x": 1})
        p = _exact_sf(gen, 400, 0.05)
        assert verdict.genuine is not None and verdict.genuine["binomial_p"] == pytest.approx(
            p, rel=1e-9
        )
        assert verdict.passed is (inst >= 320 and p >= 0.05)
        assert verdict.config_echo == {"x": 1, "provisional": 1.0}

    def test_a_run_still_due_or_one_unscheduled_is_refused(self) -> None:
        runs = _complete(330, 20)
        partial = {k: v for k, v in runs.items() if k != "final_genuine_+0"}
        with pytest.raises(ValueError):
            mv.compose_validation(partial, provisional=1.0, config_echo={})
        stray = {**runs, "extension_genuine_+4": runs["search_genuine_+3"]}
        with pytest.raises(ValueError):
            mv.compose_validation(stray, provisional=1.0, config_echo={})


def test_a_set_is_read_end_to_end_at_a_small_geometry() -> None:
    """Phase 5's central p and §6.9.9's tier on one set of eight events, B = 99."""
    events = tuple(_event(i, FAMS) for i in range(8))
    table = mv.null_table(events, draws=200)
    got = mv.read_set(
        events, "instrumental", 40.0, 0, table=table, n_permutations=99, exploratory_reason=REASON
    )
    assert set(got) == {
        "simulation",
        "multiple",
        "replicate",
        "phase5_p",
        "mask_p",
        "mask_fires",
        "mask_statistic",
    }
    assert 0.0 < got["phase5_p"] <= 1.0 and 0.0 < got["mask_p"] <= 1.0
    assert got["mask_fires"] is (got["mask_p"] <= 0.05)
    assert isinstance(mf.SIGN_TIER_GATED, str)


def test_the_driver_s_table_is_the_module_s_key_for_key(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The driver draws each key in a worker; the keys are build_null_table's exactly."""
    import importlib.util
    import json
    from pathlib import Path

    script = Path(__file__).parents[3] / "scripts" / "study1_mask_family_validation.py"
    spec = importlib.util.spec_from_file_location("study1_mask_family_validation", script)
    assert spec is not None and spec.loader is not None
    drv = importlib.util.module_from_spec(spec)
    # Registered, as a worker unpickles the driver's key function by its module's name.
    monkeypatch.setitem(sys.modules, "study1_mask_family_validation", drv)
    spec.loader.exec_module(drv)
    events = (_event(0, FAMS), _event(1, FAMS[:5]))
    plan = {
        "geometries": [
            {
                "name": "main_thinned",
                "events": [
                    {
                        "event_id": e.event_id,
                        "t_start": e.t_start.isoformat(),
                        "eggs": list(e.eggs),
                        "families": list(e.families),
                    }
                    for e in events
                ],
            }
        ]
    }
    battery = tmp_path / "battery.json"
    battery.write_text(json.dumps(plan), encoding="utf-8")
    out = tmp_path / "run"
    argv = ["plan", "--battery-plan", str(battery), "--provisional", "1", "--out", str(out)]
    # A pilot: a plan with no reason is the lock-in run's, held to its point and plan (2026-12-06).
    assert drv.main([*argv, "--table-draws", "50", "--exploratory-reason", REASON]) == 0
    assert drv.main(["table", "--workers", "2", "--out", str(out)]) == 0
    got = drv._table(out)
    want = mv.null_table(events, draws=50)
    assert set(got.moments) == set(want.moments) and got.draws == want.draws == 50
    for key, m in want.moments.items():
        assert np.array_equal(got.moments[key], np.asarray(m))


def test_a_set_below_b_without_a_reason_is_refused_before_it_is_drawn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Phase 5 is handed the table's reason, which would also excuse fewer permutations."""
    from gcpsig.mmd.permutation import ProtocolViolationError

    drawn: list[int] = []
    monkeypatch.setattr(mv, "draw_set", lambda *a, **kw: drawn.append(1))
    events = (_event(0, FAMS),)
    with pytest.raises(ProtocolViolationError):
        mv.read_set(
            events, "genuine", 1.0, 0, table=mv.null_table(events, draws=10), n_permutations=999
        )
    assert drawn == []


class TestEachStageReadsItsOwn:
    EVENTS = tuple(_event(i, FAMS) for i in range(8))

    def test_phase5_s_p_is_run_phase5_s_joint_headline_on_the_same_set(self) -> None:
        from gcpsig.network.phase5 import run_phase5

        table = mv.null_table(self.EVENTS, draws=200)
        got = mv.read_set(
            self.EVENTS,
            "genuine",
            20.0,
            2,
            table=table,
            mask=False,
            n_permutations=99,
            exploratory_reason=REASON,
        )
        central = mv.draw_set(self.EVENTS, "genuine", 20.0, 2)
        whole = run_phase5(
            central.events,
            central.baselines,
            B=99,
            seed=int(mv._seq(2, mv._DRAW_PHASE5).generate_state(1)[0]),
            exploratory_reason=REASON,
            null_draws=None,
            null_table=table,
            baseline_events=central.baseline_events,
        )
        assert got["phase5_p"] == whole.joint_headline.p_value
        assert got["mask_p"] is None and got["mask_fires"] is None

    def test_a_final_set_reads_the_mask_tier_alone_and_a_set_reading_neither_is_refused(
        self,
    ) -> None:
        table = mv.null_table(self.EVENTS, draws=50)
        got = mv.read_set(
            self.EVENTS,
            "instrumental",
            20.0,
            0,
            table=table,
            phase5=False,
            n_permutations=99,
            exploratory_reason=REASON,
        )
        assert got["phase5_p"] is None and got["mask_fires"] is (got["mask_p"] <= 0.05)
        with pytest.raises(ValueError):
            mv.read_set(
                self.EVENTS,
                "genuine",
                1.0,
                0,
                table=table,
                phase5=False,
                mask=False,
                n_permutations=99,
                exploratory_reason=REASON,
            )

    def test_the_driver_reads_phase5_in_the_search_and_design_and_the_tier_in_a_final(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import importlib.util
        from pathlib import Path

        script = Path(__file__).parents[3] / "scripts" / "study1_mask_family_validation.py"
        spec = importlib.util.spec_from_file_location("study1_mask_family_validation", script)
        assert spec is not None and spec.loader is not None
        drv = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, "study1_mask_family_validation", drv)
        spec.loader.exec_module(drv)
        seen: list[tuple[bool, bool]] = []

        def read(*a: Any, phase5: bool, mask: bool, **kw: Any) -> dict[str, Any]:
            seen.append((phase5, mask))
            return {"replicate": a[3]}

        monkeypatch.setattr(mv, "read_set", read)
        drv._WORKER.update(
            plan={"n_permutations": 99, "exploratory_reason": REASON}, events=(), table=None
        )
        for stage in ("design", "search", "extension", "final"):
            drv._one("genuine", 1.0, 0, stage)
        assert seen == [(True, False), (True, False), (True, False), (False, True)]


class TestTheGatesReading:
    """The lock-in gate's reader (:func:`mv.validation_verdict_failures`): a verdict is read only
    where its records compose to it under the schedule. Oracle: the schedule's rules (seven search
    multiples from the provisional point, then one final run of each simulation at the crossing;
    200 and 400 sets, replicates in order) and the verdict's two lines, each broken once on planted
    records the producer composed (``mask_family_records``), with the unbroken verdict as the
    mirror."""

    def test_a_composed_verdict_reads(self) -> None:
        from tests.controls.runners import mask_family_records as records

        for instrumental in (330, 300):
            assert mv.validation_verdict_failures(records.envelope(instrumental=instrumental)) == []

    @staticmethod
    def _flip_passed(r: dict[str, Any]) -> None:
        r["passed"] = not r["passed"]

    @staticmethod
    def _fire_more(r: dict[str, Any]) -> None:
        # The planted run fires on replicates 0-329: the last 40 did not.
        for s in r["runs"]["final_instrumental_+0"][-40:]:
            s["mask_fires"] = True

    @staticmethod
    def _shift_run(r: dict[str, Any]) -> None:
        for s in r["runs"]["search_genuine_+3"]:
            s["multiple"] *= 1.01

    @staticmethod
    def _reorder(r: dict[str, Any]) -> None:
        run = r["runs"]["final_genuine_+0"]
        run[0], run[1] = run[1], run[0]

    @staticmethod
    def _stray(r: dict[str, Any]) -> None:
        r["runs"]["extension_genuine_+4"] = [
            {**s, "multiple": mv.multiple_at(mv.PROVISIONAL_POINT, 4)}
            for s in r["runs"]["search_genuine_+3"]
        ]

    @staticmethod
    def _due(r: dict[str, Any]) -> None:
        del r["runs"]["final_genuine_+0"]

    @staticmethod
    def _short(r: dict[str, Any]) -> None:
        r["runs"]["final_genuine_+0"].pop()

    @staticmethod
    def _other_simulation(r: dict[str, Any]) -> None:
        r["runs"]["final_genuine_+0"][5]["simulation"] = "instrumental"

    @staticmethod
    def _no_reading(r: dict[str, Any]) -> None:
        r["runs"]["search_genuine_+0"][7]["phase5_p"] = None

    @staticmethod
    def _moved_provisional(r: dict[str, Any]) -> None:
        r["config_echo"]["provisional"] = 9.49

    @staticmethod
    def _reasons(r: dict[str, Any]) -> None:
        r["reasons"] = ["a reason the runs do not give"]

    _BREAKS = (
        "_flip_passed",
        "_fire_more",
        "_shift_run",
        "_reorder",
        "_stray",
        "_due",
        "_short",
        "_other_simulation",
        "_no_reading",
        "_moved_provisional",
        "_reasons",
    )

    @pytest.mark.parametrize("brk", _BREAKS)
    def test_one_break_is_found(self, brk: str) -> None:
        from tests.controls.runners import mask_family_records as records

        doc = records.envelope()
        getattr(self, brk)(doc["result"])
        assert mv.validation_verdict_failures(doc) != []

    def test_a_run_off_its_scheduled_multiple_is_found_where_its_verdict_agrees_with_it(
        self,
    ) -> None:
        """A search run read at another multiple than the schedule gives it, with the stored curve,
        point, rates and decision recomposed from the moved runs, so that only the schedule's
        multiple can find it."""
        from tests.controls.runners import mask_family_records as records

        doc = records.envelope()
        r = doc["result"]
        self._shift_run(r)
        echo = {k: v for k, v in r["config_echo"].items() if k != "provisional"}
        moved = mv.compose_validation(r["runs"], provisional=mv.PROVISIONAL_POINT, config_echo=echo)
        plain = json.loads(json.dumps(mv.asdict_verdict(moved)))
        for key in ("curve", "point", "instrumental", "genuine", "passed", "reasons"):
            r[key] = plain[key]
        assert mv.validation_verdict_failures(doc) != []

    def test_another_control_is_not_read(self) -> None:
        from tests.controls.runners import mask_family_records as records

        doc = records.envelope()
        doc["control_id"] = "§9.4 battery (lock-in)"
        assert mv.validation_verdict_failures(doc) != []

    def test_the_registered_echo_is_the_constructions(self) -> None:
        """The provisional point is the design measurement's (docs/alternatives_diagnostics.md
        2026-12-04, 8.739), B is §7's and the reason a pilot's: none."""
        assert mv.REGISTERED_ECHO == {
            "n_permutations": 10_000,
            "exploratory_reason": None,
            "table_draws": 1_000_000,
            "stream": 9_909,
            "provisional": 8.739,
        }


def _driver(monkeypatch: pytest.MonkeyPatch) -> Any:
    """``scripts/study1_mask_family_validation.py``, loaded as its workers unpickle it."""
    import importlib.util
    from pathlib import Path

    script = Path(__file__).parents[3] / "scripts" / "study1_mask_family_validation.py"
    spec = importlib.util.spec_from_file_location("study1_mask_family_validation", script)
    assert spec is not None and spec.loader is not None
    drv = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "study1_mask_family_validation", drv)
    spec.loader.exec_module(drv)
    return drv


class _Reached(Exception):  # noqa: N818 -- a signal that work began, not an error
    """Raised by a stand-in for the work a step does once its guards have passed."""


class TestTheLockInRunStartsOnlyAtItsPointAndPlan:
    """§6.9.9's lock-in run is held to two values fixed before it starts (2026-12-06): the
    provisional point, 8.739, which the design measurement fixed (``docs/alternatives_diagnostics.md``
    2026-12-04) and the gate's echo audit holds; and the plan, the battery lock's central plan,
    built at ``lock_seed("central")`` (amendment 2026-12-06, second entry, and the owner's decision
    of the same day). A run on another of either was refused only at its end, after 2,200 or more
    sets. A plan with no exploratory reason is the lock-in run's; a pilot's is free. Oracles: those
    two decisions, and the battery lock-in driver's own ``lock_seed``. Each guard is driven through
    the driver's ``main``; ``run`` and ``compose`` are stopped where their work would begin, by a
    stand-in raising a type no refusal raises, so a refusal and a pass are told apart by type."""

    @staticmethod
    def _central(tmp_path: Any, seed: int | None) -> Any:
        """A battery plan of two events at the battery geometry, built at ``seed``."""
        events = (_event(0, FAMS), _event(1, FAMS[:5]))
        plan: dict[str, Any] = {
            "geometries": [
                {
                    "name": "main_thinned",
                    "events": [
                        {
                            "event_id": e.event_id,
                            "t_start": e.t_start.isoformat(),
                            "eggs": list(e.eggs),
                            "families": list(e.families),
                        }
                        for e in events
                    ],
                }
            ]
        }
        if seed is not None:
            plan["seed"] = seed
        path = tmp_path / f"central_{seed}.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        return path

    @staticmethod
    def _plan_argv(battery: Any, provisional: str, out: Any, *extra: str) -> list[str]:
        return [
            "plan", "--battery-plan", str(battery), "--provisional", provisional,
            "--out", str(out), "--table-draws", "50", *extra,
        ]  # fmt: skip

    def test_the_central_seed_is_the_battery_lock_s(self) -> None:
        """Oracle: ``scripts/study1_battery_lockin.py``'s ``lock_seed("central")``, which builds the
        plan its ``plan`` step reads, loaded from the script itself."""
        from tests.controls.runners.test_battery_lockin_driver import d as lockin

        assert mv.battery_lock_central_seed() == lockin.lock_seed("central")
        assert mv.battery_lock_central_seed() != lockin.lock_seed("period")

    def test_at_the_point_on_the_central_plan_the_lock_in_plan_is_written(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        drv = _driver(monkeypatch)
        central = self._central(tmp_path, mv.battery_lock_central_seed())
        out = tmp_path / "lock"
        assert drv.main(self._plan_argv(central, "8.739", out)) == 0
        plan = json.loads((out / drv.PLAN_FILE).read_text())
        assert plan["provisional"] == mv.PROVISIONAL_POINT and plan["exploratory_reason"] is None
        assert plan["n_permutations"] == 10_000

    @pytest.mark.parametrize(
        ("provisional", "seed"),
        [
            ("9.49", "central"),  # the design measurement's placeholder
            ("8.74", "central"),  # the point as rounded in the entry's heading
            ("8.739", 2026112030),  # the plan of 2026-11-22, the design measurement's
            ("8.739", "lock_period"),  # the battery lock's other stream
            ("8.739", None),  # a plan that names no seed
        ],
        ids=["placeholder", "rounded", "plan-2026-11-22", "period-seed", "no-seed"],
    )
    def test_off_its_point_or_plan_the_lock_in_plan_is_refused_and_not_written(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch, provisional: str, seed: Any
    ) -> None:
        from tests.controls.runners.test_battery_lockin_driver import d as lockin

        drv = _driver(monkeypatch)
        if seed == "central":
            seed = mv.battery_lock_central_seed()
        elif seed == "lock_period":
            seed = lockin.lock_seed("period")
        central = self._central(tmp_path, seed)
        out = tmp_path / "lock"
        assert drv.main(self._plan_argv(central, provisional, out)) == 1
        assert not (out / drv.PLAN_FILE).exists()

    def test_a_pilot_is_free_of_both(self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        drv = _driver(monkeypatch)
        other = self._central(tmp_path, 2026112030)
        out = tmp_path / "pilot"
        argv = self._plan_argv(other, "9.49", out, "--exploratory-reason", REASON)
        assert drv.main([*argv, "--permutations", "99"]) == 0
        assert json.loads((out / drv.PLAN_FILE).read_text())["provisional"] == 9.49

    @pytest.mark.parametrize("step", ["run", "compose"])
    @pytest.mark.parametrize("moved", [None, "provisional", "plan"])
    def test_run_and_compose_refuse_a_lock_in_plan_moved_after_it_was_written(
        self, tmp_path: Any, monkeypatch: pytest.MonkeyPatch, step: str, moved: str | None
    ) -> None:
        """The plan step's file, edited to another point, or pointed at another plan with its
        digest, is refused before the step's work begins; unedited, the work begins (the mirror)."""
        drv = _driver(monkeypatch)
        monkeypatch.setattr(drv, "start_state", lambda _driver: "0" * 40)

        def reached(*_: Any, **__: Any) -> Any:
            raise _Reached

        monkeypatch.setattr(drv, "_draw", reached)
        monkeypatch.setattr(mv, "compose_validation", reached)
        central = self._central(tmp_path, mv.battery_lock_central_seed())
        out = tmp_path / "lock"
        assert drv.main(self._plan_argv(central, "8.739", out)) == 0
        assert drv.main(["table", "--out", str(out)]) == 0
        plan_path = out / drv.PLAN_FILE
        plan = json.loads(plan_path.read_text())
        if moved == "provisional":
            plan["provisional"] = 9.49
        elif moved == "plan":
            other = self._central(tmp_path, 2026112030)
            plan["battery_plan"] = str(other)
            plan["battery_plan_sha256"] = hashlib.sha256(other.read_bytes()).hexdigest()
        plan_path.write_text(json.dumps(plan))
        argv = [step, "--out", str(out), *(["--index", "0"] if step == "run" else [])]
        if moved is None:
            with pytest.raises(_Reached):
                drv.main(argv)
        else:
            assert drv.main(argv) == 1

    def test_the_guard_reads_no_reason_as_the_lock_in_run(self) -> None:
        """The rule itself: no reason, at the point, on the central seed, passes; each value moved
        alone fails; a reason frees both."""
        central = {"seed": mv.battery_lock_central_seed()}
        assert (
            mv.lock_plan_failures(provisional=8.739, battery_plan=central, exploratory_reason=None)
            == []
        )
        assert (
            len(
                mv.lock_plan_failures(
                    provisional=9.49, battery_plan={"seed": 1}, exploratory_reason=None
                )
            )
            == 2
        )
        assert (
            mv.lock_plan_failures(provisional=9.49, battery_plan={}, exploratory_reason=REASON)
            == []
        )
