"""Tests for :mod:`gcpsig.controls.runners.registered_writer` — K's values from the verdicts.

The verdict directory is the lock-in gate's all-pass fixture (``test_aggregator.py``'s
``verdict_dir``), whose event-set verdict is the real producer's shape.

Oracles, by part:

- **Each composed value**: the fixture file's own field, read back from disk here, not through the
  module; ξ₀ = 4.26×10⁻⁵ and ρ_w(30, 900 s) = 0.334/(29·√450) as Appendix A states them.
- **What is not built**: nothing, since 2026-12-07. §7.6's directional cells' Test B readings
  left this list on 2026-11-29, §9.2's period floors on 2026-11-30, §9.4's battery on 2026-12-05
  and §9.5's E (``s1-era-epoch-count-calibration``, unbuilt from 2026-12-06) on 2026-12-07: each
  verdict-read value is read from its lock-in verdict in the directory, and a missing or failing
  one is named as such.
- **The era check's E** (``TestTheEpochCountProducer``): ten, by the rule of amendment 2026-12-08
  (seventh entry), which retired §9.5's calibration of E, and the top of the grid {1, …, 10};
  composed with no §9.5 verdict in the directory, and unmoved by a stale one that selects 3.
- **Test B's control**: §10's paired reading (amendment 2026-11-14, third entry) with the exact
  one-sided McNemar p computed by hand, 2⁻ᵏ for k discordant replicates all on Bonferroni's side,
  on each side of 0.05 (k = 5 fires at 1/32, k = 4 does not at 1/16), on the curve and on a cell.

**Standing in.** The ``built`` fixture stands in each unbuilt producer, through the mapping the
gate and the writer both read; there is none since §9.5's retirement (from 2026-12-07 it stood E
in, since E's producer then tied §9.5's verdict to R by git, which the stand-in R here cannot be).
"""

from __future__ import annotations

import dataclasses
import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.directional_cells_trigger import CONTROL_ID as CELLS_ID
from gcpsig.controls.runners.e_calibration import E_CALIBRATION_ID
from gcpsig.controls.runners.period_floors import CONTROL_ID as PERIOD_FLOORS_CONTROL_ID
from gcpsig.controls.runners.registered_writer import (
    RegisteredCompositionError,
    check_registered,
    compose_registered,
    compose_registered_from,
)
from gcpsig.eventset.epochs import ERA_EPOCH_COUNTS
from gcpsig.registered import (
    REGISTERED_KEYS,
    RegisteredValues,
    load_registered,
    write_registered,
)
from tests.controls.runners import test_aggregator as _aggregator_suite
from tests.controls.runners.cells_records import passing_envelope as passing_cells_envelope
from tests.controls.runners.test_aggregator import STAND_INS, stand_in_unbuilt_producers

verdict_dir = _aggregator_suite.verdict_dir

R = "0123456789abcdef0123456789abcdef01234567"
EVENT_SET_ID = "§6.8.7+§9.1+§9.2 (event-set)"
XI0 = 4.26e-5
RHO_W = 0.334 / (29 * math.sqrt(450))

#: §9.4's battery keys, read from its lock-in verdict since 2026-12-05 (no producer is unbuilt).
BATTERY_KEYS: frozenset[str] = frozenset(
    {
        "battery.fallback_adopted",
        "battery.joint_false_positive_rate",
        "battery.surviving_tests",
        "battery.minimums",
    }
)
BATTERY_ID = "§9.4 battery (lock-in)"

#: §9.2's period floors, which read the event-set verdict's selected c and N_cal beside their own
#: verdict (2026-11-30), so they fall with it.
FLOOR_KEYS: frozenset[str] = frozenset(
    {"floors.period_keep", "floors.period_flip", "floors.period_test_c_auc", "floors.period_phase5"}
)

#: The keys the event-set verdict produces.
EVENT_SET_KEYS: frozenset[str] = frozenset(
    {
        "c_phi",
        "effect_threshold",
        "rho_star",
        "floors.test_c_auc",
        "floors.phase5_joint_rbf",
        "test_b_family_wise",
        "deliverables.power_curve",
        "deliverables.power_at_xi0",
        "deliverables.power_at_rho_w",
        "deliverables.level_mmds_per_replicate",
        "geometry.n_cal",
        "geometry.m_events",
    }
)


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> None:
    stand_in_unbuilt_producers(monkeypatch)


def _event_set_doc(directory: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((directory / "event_set.json").read_text())
    return doc


def _rewrite_event_set(directory: Path, change: Any) -> None:
    doc = _event_set_doc(directory)
    change(doc["result"])
    (directory / "event_set.json").write_text(json.dumps(doc))


def _problems(directory: Path, registration: str = R) -> set[tuple[str, str, str]]:
    """Every producer's problem with ``directory``; none where it composes."""
    try:
        compose_registered(directory, registration=registration)
    except RegisteredCompositionError as refused:
        return {(p.key, p.kind, p.producer) for p in refused.problems}
    return set()


def _verdicts(directory: Path) -> dict[str, dict[str, Any]]:
    envelopes = (json.loads(p.read_text()) for p in sorted(directory.glob("*.json")))
    return {e["control_id"]: e for e in envelopes}


class TestTheWriterOnTheAllPassDirectory:
    def test_the_all_pass_directory_composes_its_battery_keys_the_verdict_s(
        self, verdict_dir: Path, built: None
    ) -> None:
        """The battery's four keys are its lock-in verdict's fields (``battery_records``); E's
        producer is tested in ``TestTheEpochCountProducer``."""
        values = compose_registered(verdict_dir, registration=R)
        battery = _verdicts(verdict_dir)[BATTERY_ID]["result"]
        assert values.battery.fallback_adopted is battery["fallback_adopted"]
        assert values.battery.joint_false_positive_rate == battery["joint_false_positive_rate"]
        assert list(values.battery.surviving_tests) == battery["surviving_tests"]
        assert asdict(values.battery.minimums) == battery["minimums"]

    def test_the_table_names_no_producer_unbuilt(self) -> None:
        """§9.5's calibration of E was the last producer not built (2026-12-06 to 2026-12-07)."""
        assert {k.key for k in REGISTERED_KEYS if "not built" in k.producer} == set()

    def test_at_a_stand_in_r_nothing_is_refused(self, verdict_dir: Path) -> None:
        """Without a stand-in, at an R that is no commit, every producer composes: none reads R
        since §9.5's retirement (amendment 2026-12-08, seventh entry; until then E's producer
        could not tie §9.5's verdict to such an R and refused), and none fails on the all-pass
        directory."""
        assert STAND_INS == {}
        assert _problems(verdict_dir) == set()

    def test_test_b_names_the_cells_even_when_the_curve_reads(
        self, verdict_dir: Path, built: None
    ) -> None:
        """Both inputs are read: the curve reads, the cells' verdict is missing, and the refusal
        names it. Mirror: with the verdict there, Test B's control has no problem."""
        compose_registered(verdict_dir, registration=R)
        (verdict_dir / "directional_cells_trigger.json").unlink()
        problems = {
            (k, kind, p) for k, kind, p in _problems(verdict_dir) if k == "test_b_family_wise"
        }
        assert problems == {("test_b_family_wise", "missing", CELLS_ID)}

    def test_a_cells_verdict_that_does_not_read_is_named_failing(self, verdict_dir: Path) -> None:
        path = verdict_dir / "directional_cells_trigger.json"
        doc = json.loads(path.read_text())
        doc["result"]["cells"][2]["reading"]["fired"] = True
        path.write_text(json.dumps(doc))
        problems = {
            (k, kind, p) for k, kind, p in _problems(verdict_dir) if k == "test_b_family_wise"
        }
        assert problems == {("test_b_family_wise", "failing", CELLS_ID)}

    def test_an_off_grid_c_is_named_with_every_value_read_at_it(self, verdict_dir: Path) -> None:
        """Every problem, not those of one kind: an off-grid c is named, and so is every value whose
        verdict ran at the c the event-set verdict no longer gives, the battery's among them, so
        each value's own check runs (the 2026-11-29 mutant that survived)."""
        _rewrite_event_set(verdict_dir, lambda r: r["selection"].update(selected_c=0.75))
        problems = _problems(verdict_dir)
        assert ("c_phi", "failing", EVENT_SET_ID) in problems
        assert {(k, kind, p) for k, kind, p in problems if p == BATTERY_ID} == {
            (key, "failing", BATTERY_ID) for key in BATTERY_KEYS
        }


@pytest.mark.usefixtures("built")
class TestComposition:
    def test_each_value_is_its_producer_s_field(self, verdict_dir: Path) -> None:
        values = compose_registered(verdict_dir, registration=R)
        event = _event_set_doc(verdict_dir)["result"]
        assert values.registration_commit == R
        assert values.c_phi == event["selection"]["selected_c"] == 0.5
        assert values.effect_threshold == event["threshold"]["median_mmd"]
        assert values.rho_star == event["rho_star_final"]
        assert values.floors.test_c_auc == event["testc_floor"]["median_auc"]
        assert (
            values.floors.phase5_joint_rbf
            == event["phase5_floor"]["points"][0]["median_phase5_joint_mmd"]
        )
        points = event["final_curve"]["points"]
        assert [
            (p.rho, p.power, list(p.ci), p.n_replicates) for p in values.deliverables.power_curve
        ] == [
            (q["rho"], q["test_a_power"], q["test_a_power_ci"], q["n_replicates"]) for q in points
        ]
        (xi0,) = [q for q in points if abs(q["rho"] - XI0) <= 1e-12 * XI0]
        (rho_w,) = [q for q in points if abs(q["rho"] - RHO_W) <= 1e-9 * RHO_W]
        assert values.deliverables.power_at_xi0.rho == xi0["rho"]
        assert values.deliverables.power_at_rho_w.rho == rho_w["rho"]
        assert values.deliverables.power_at_rho_w.power == rho_w["test_a_power"]
        assert [list(r) for r in values.deliverables.level_mmds_per_replicate] == event[
            "threshold"
        ]["level_mmds_per_replicate"]
        assert (values.geometry.n_cal, values.geometry.m_events) == (
            event["config_echo"]["n_eggs"],
            event["config_echo"]["m_events"],
        )
        assert (
            values.fixed.B,
            values.fixed.bootstrap_resamples,
            values.fixed.phase5_null_draws,
        ) == (
            10_000,
            10_000,
            1_000,
        )
        assert values.fixed.seed == RNG_SEED
        assert values.fixed.c_grid == (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
        # Oracle: the design measurement's own A_W, its source expression evaluated
        # (scripts/study1_phase4_targeted_power.py); §6.6 reports in its units.
        from tests.controls.test_phase4_port_provenance import _script_constants

        assert values.day_of_year.fixed_date_unit == _script_constants()["A_W"]
        # §9.2's period floors are the fixture's own verdict's, not stand-ins (2026-11-30).
        floors = _verdicts(verdict_dir)[PERIOD_FLOORS_CONTROL_ID]["result"]["floors"]
        assert values.floors.period_flip == floors["period_flip"]
        assert values.floors.period_keep == floors["period_keep"]

    def test_test_b_is_the_max_statistic_when_nothing_fires(self, verdict_dir: Path) -> None:
        """The fixture's crossing point has no discordant replicate at its level: McNemar p = 1."""
        assert compose_registered(verdict_dir, registration=R).test_b_family_wise == "max_statistic"

    def test_the_composed_values_write_and_load_as_themselves(
        self, verdict_dir: Path, tmp_path: Path
    ) -> None:
        values = compose_registered(verdict_dir, registration=R)
        path = tmp_path / "registered.yaml"
        write_registered(values, path)
        assert load_registered(path) == values

    @pytest.mark.parametrize("registration", ["abc1234", R.upper(), ""])
    def test_a_registration_that_is_not_a_full_commit_is_refused(
        self, verdict_dir: Path, registration: str
    ) -> None:
        with pytest.raises(ValueError) as refused:
            compose_registered(verdict_dir, registration=registration)
        assert not isinstance(refused.value, RegisteredCompositionError)


@pytest.mark.usefixtures("built")
class TestMissingAndFailingProducers:
    def test_without_the_event_set_verdict_its_every_value_is_missing(
        self, verdict_dir: Path
    ) -> None:
        (verdict_dir / "event_set.json").unlink()
        assert _problems(verdict_dir) == {
            (key, "missing", EVENT_SET_ID) for key in EVENT_SET_KEYS | FLOOR_KEYS | BATTERY_KEYS
        }

    @pytest.mark.parametrize(
        ("change", "keys"),
        [
            (lambda r: r["selection"].update(selection_failed=True), {"c_phi"}),
            # The floors ran at c = 0.5, which a selected c of None or 0.75 is not.
            (
                lambda r: r["selection"].update(selected_c=None),
                {"c_phi", *FLOOR_KEYS, *BATTERY_KEYS},
            ),
            # In the verdict, outside the grid: the writer's own domain check, not the gate's.
            (
                lambda r: r["selection"].update(selected_c=0.75),
                {"c_phi", *FLOOR_KEYS, *BATTERY_KEYS},
            ),
            (
                lambda r: r.update(threshold=None),
                {"effect_threshold", "deliverables.level_mmds_per_replicate"},
            ),
            # The battery was sized at the 2.5866e-4 the verdict no longer records, so §9.4's keys
            # are refused with it (review round 4, I1).
            (
                lambda r: r["threshold"].update(median_mmd=-1e-4),
                {"effect_threshold", *BATTERY_KEYS},
            ),
            (lambda r: r.update(testc_floor=None), {"floors.test_c_auc"}),
            (lambda r: r.update(rho_star_final=None), {"rho_star"}),
            (lambda r: r.update(phase5_floor=None), {"floors.phase5_joint_rbf"}),
            (
                lambda r: r["final_curve"]["points"][2].update(rho=4.3e-5),  # still ascending
                {"deliverables.power_at_xi0"},
            ),
            (
                lambda r: [
                    p.update(test_b_level_rejections=None) for p in r["final_curve"]["points"]
                ],
                {"test_b_family_wise"},
            ),
        ],
    )
    def test_a_failing_producer_is_named(
        self, verdict_dir: Path, change: Any, keys: set[str]
    ) -> None:
        _rewrite_event_set(verdict_dir, change)
        problems = _problems(verdict_dir)
        assert {key for key, _, _ in problems} == keys
        assert {kind for _, kind, _ in problems} == {"failing"}

    def test_every_problem_is_listed_not_only_the_first(self, verdict_dir: Path) -> None:
        _rewrite_event_set(verdict_dir, lambda r: r.update(testc_floor=None, rho_star_final=None))
        assert {key for key, _, _ in _problems(verdict_dir)} == {"floors.test_c_auc", "rho_star"}

    def test_an_undefined_phase5_crossing_gives_a_null_floor(self, verdict_dir: Path) -> None:
        """Undefined is not missing: no ρ*_P5, no floor, and the file holds null (the gate's
        reading, amendment 2026-09-28, fourth entry)."""
        _rewrite_event_set(
            verdict_dir,
            lambda r: (r.update(phase5_floor=None), r["final_curve"].update(phase5_rho_star=None)),
        )
        assert compose_registered(verdict_dir, registration=R).floors.phase5_joint_rbf is None


def _set_level_rejections(result: dict[str, Any], counts: list[int]) -> None:
    """Put ``counts`` at the fixture's mechanism level (4, its largest median share) at every point."""
    for point in result["final_curve"]["points"]:
        shares = point["median_level_shares"]
        level = shares.index(max(shares))
        point["test_b_level_rejections"][level] = counts


class TestTheTestBControl:
    @pytest.mark.parametrize(
        ("bonferroni_only", "control"), [(5, "bonferroni"), (4, "max_statistic")]
    )
    def test_the_curve_s_reading_decides_at_mcnemar_s_level(
        self,
        verdict_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        bonferroni_only: int,
        control: str,
    ) -> None:
        """k discordant replicates, all Bonferroni's: p = 2⁻ᵏ, 1/32 fires and 1/16 does not."""
        stand_in_unbuilt_producers(monkeypatch)
        _rewrite_event_set(
            verdict_dir,
            lambda r: _set_level_rejections(r, [10, 10 + bonferroni_only, bonferroni_only, 0]),
        )
        assert compose_registered(verdict_dir, registration=R).test_b_family_wise == control

    @pytest.mark.parametrize(
        ("bonferroni_only", "control"), [(5, "bonferroni"), (4, "max_statistic")]
    )
    def test_a_directional_cell_that_fires_registers_bonferroni(
        self,
        verdict_dir: Path,
        monkeypatch: pytest.MonkeyPatch,
        bonferroni_only: int,
        control: str,
    ) -> None:
        """§10: "if any injection fires". The curve does not fire; one cell of the directory's
        cells verdict does at 2⁻⁵, or does not at 2⁻⁴: read from the verdict's records."""
        stand_in_unbuilt_producers(monkeypatch)
        (verdict_dir / "directional_cells_trigger.json").write_text(
            json.dumps(passing_cells_envelope(firing={"push_0.1": bonferroni_only}))
        )
        assert compose_registered(verdict_dir, registration=R).test_b_family_wise == control


@pytest.mark.usefixtures("built")
class TestCheckingAWrittenFile:
    @pytest.fixture
    def composed(self, verdict_dir: Path) -> tuple[RegisteredValues, dict[str, dict[str, Any]]]:
        verdicts = _verdicts(verdict_dir)
        return compose_registered_from(verdicts, registration=R), verdicts

    def test_a_faithful_file_has_no_mismatch(
        self, composed: tuple[RegisteredValues, dict[str, Any]]
    ) -> None:
        values, verdicts = composed
        assert check_registered(values, verdicts, registration=R, record_registration=R) == []

    @pytest.mark.parametrize(
        ("key", "change"),
        [
            ("c_phi", lambda v: dataclasses.replace(v, c_phi=1.0)),
            (
                "effect_threshold",
                lambda v: dataclasses.replace(
                    v, effect_threshold=v.effect_threshold * (1 + 2**-40)
                ),
            ),
            (
                "test_b_family_wise",
                lambda v: dataclasses.replace(v, test_b_family_wise="bonferroni"),
            ),
            (
                "floors.phase5_joint_rbf",
                lambda v: dataclasses.replace(
                    v, floors=dataclasses.replace(v.floors, phase5_joint_rbf=None)
                ),
            ),
            (
                "deliverables.level_mmds_per_replicate",
                lambda v: dataclasses.replace(
                    v,
                    deliverables=dataclasses.replace(
                        v.deliverables,
                        level_mmds_per_replicate=(
                            (0.0, 0.0, 0.0, 0.0, 1.0),
                            *v.deliverables.level_mmds_per_replicate[1:],
                        ),
                    ),
                ),
            ),
            (
                "geometry.m_events",
                lambda v: dataclasses.replace(
                    v, geometry=dataclasses.replace(v.geometry, m_events=450)
                ),
            ),
            (
                "floors.period_keep",
                lambda v: dataclasses.replace(
                    v, floors=dataclasses.replace(v.floors, period_keep=5e-6)
                ),
            ),
        ],
    )
    def test_one_value_changed_is_the_one_mismatch(
        self, composed: tuple[RegisteredValues, dict[str, Any]], key: str, change: Any
    ) -> None:
        values, verdicts = composed
        assert [m.key for m in check_registered(change(values), verdicts)] == [key]

    def test_a_value_whose_producer_is_gone_is_a_mismatch(
        self, composed: tuple[RegisteredValues, dict[str, Any]]
    ) -> None:
        values, verdicts = composed
        without = {k: v for k, v in verdicts.items() if k != EVENT_SET_ID}
        assert {m.key for m in check_registered(values, without)} == set(
            EVENT_SET_KEYS | FLOOR_KEYS | BATTERY_KEYS
        )

    @pytest.mark.parametrize(
        ("registration", "record", "mismatched"),
        [
            (R, R, False),
            (R[:12], R, False),  # the header's R, abbreviated
            ("f" * 40, R, True),
            ("f" * 12, R, True),
            (R, "f" * 40, True),
            (None, None, False),
        ],
    )
    def test_the_file_is_tied_to_r_and_to_the_record(
        self,
        composed: tuple[RegisteredValues, dict[str, Any]],
        registration: str | None,
        record: str | None,
        mismatched: bool,
    ) -> None:
        values, verdicts = composed
        keys = [
            m.key
            for m in check_registered(
                values, verdicts, registration=registration, record_registration=record
            )
        ]
        assert keys == (["registration_commit"] if mismatched else [])


def test_with_the_real_producers_a_faithful_file_checks_clean(
    verdict_dir: Path, built: None
) -> None:
    """Every producer but §9.5's E is built since 2026-12-05 (E is stood in): a file composed from
    the directory mismatches on nothing, and a battery value the verdict does not give is named
    alone."""
    verdicts = _verdicts(verdict_dir)
    values = compose_registered_from(verdicts, registration=R)
    assert check_registered(values, verdicts) == []
    battery = verdicts[BATTERY_ID]["result"]
    battery["surviving_tests"] = ["§6.9.1"]
    assert [m.key for m in check_registered(values, verdicts)] == ["battery.surviving_tests"]


class TestThePeriodFloors:
    """§9.2's four floors from their lock-in verdict, at the locked c and N_cal (2026-11-30).

    Mirror cases: the fixture's verdict composes its floors; the same directory without it, with a
    failed one, or with one at another c or N, refuses each floor by its kind.
    """

    KEYS = (
        "floors.period_keep",
        "floors.period_flip",
        "floors.period_test_c_auc",
        "floors.period_phase5",
    )

    def _floor_problems(self, directory: Path) -> set[tuple[str, str, str]]:
        return {p for p in _problems(directory) if p[0] in self.KEYS}

    def test_the_fixture_s_verdict_gives_each_floor(self, verdict_dir: Path) -> None:
        assert self._floor_problems(verdict_dir) == set()

    def test_without_the_verdict_each_floor_is_missing(self, verdict_dir: Path) -> None:
        (verdict_dir / "period_floors.json").unlink()
        assert self._floor_problems(verdict_dir) == {
            (k, "missing", PERIOD_FLOORS_CONTROL_ID) for k in self.KEYS
        }

    def test_a_failed_verdict_fails_each_floor(self, verdict_dir: Path) -> None:
        from tests.controls.runners.floors_records import failing_envelope

        (verdict_dir / "period_floors.json").write_text(json.dumps(failing_envelope()))
        assert self._floor_problems(verdict_dir) == {
            (k, "failing", PERIOD_FLOORS_CONTROL_ID) for k in self.KEYS
        }

    @pytest.mark.parametrize(("c_phi", "n_eggs"), [(1.0, 30), (0.5, 65)])
    def test_a_verdict_at_another_c_or_n_fails_each_floor(
        self, verdict_dir: Path, c_phi: float, n_eggs: int
    ) -> None:
        from tests.controls.runners.floors_records import passing_envelope

        doc = passing_envelope(c_phi=c_phi, n_eggs=n_eggs)
        (verdict_dir / "period_floors.json").write_text(json.dumps(doc))
        assert self._floor_problems(verdict_dir) == {
            (k, "failing", PERIOD_FLOORS_CONTROL_ID) for k in self.KEYS
        }

    def test_a_verdict_marked_unpassed_is_refused_though_it_holds_floors(
        self, verdict_dir: Path
    ) -> None:
        """The writer reads ``passed`` itself: a verdict whose flag says no is not read for its
        floors, whatever it holds (the gate's re-derivation is a separate entry point)."""
        from tests.controls.runners.floors_records import passing_envelope

        doc = passing_envelope()
        doc["result"]["passed"] = False
        (verdict_dir / "period_floors.json").write_text(json.dumps(doc))
        assert self._floor_problems(verdict_dir) == {
            (k, "failing", PERIOD_FLOORS_CONTROL_ID) for k in self.KEYS
        }


class TestTheBatteryProducer:
    """§9.4's battery keys come from its lock-in verdict at the event-set verdict's c and N_cal
    (scripts/study1_battery_lockin.py); each refusal is named against that verdict."""

    def _rewrite(self, directory: Path, change: Any) -> None:
        path = directory / "battery.json"
        doc = json.loads(path.read_text())
        change(doc["result"])
        path.write_text(json.dumps(doc))

    def _battery_problems(self, directory: Path) -> set[tuple[str, str]]:
        return {(k, kind) for k, kind, p in _problems(directory) if p == BATTERY_ID}

    def test_without_its_verdict_each_key_is_missing(self, verdict_dir: Path) -> None:
        (verdict_dir / "battery.json").unlink()
        assert self._battery_problems(verdict_dir) == {(k, "missing") for k in BATTERY_KEYS}

    def test_a_dry_run_s_verdict_is_refused(self, verdict_dir: Path) -> None:
        self._rewrite(verdict_dir, lambda r: r["config_echo"].update(synthetic_stand_in=True))
        assert self._battery_problems(verdict_dir) == {(k, "failing") for k in BATTERY_KEYS}

    @pytest.mark.parametrize(("field", "value"), [("c_phi", 1.0), ("n_cal", 65)])
    def test_a_verdict_at_another_c_or_n_is_refused(
        self, verdict_dir: Path, field: str, value: float
    ) -> None:
        self._rewrite(verdict_dir, lambda r: r["config_echo"].update({field: value}))
        assert self._battery_problems(verdict_dir) == {(k, "failing") for k in BATTERY_KEYS}

    @pytest.mark.parametrize(
        ("field", "value", "registered"),
        [
            ("threshold", 4e-4, "effect_threshold"),
            ("keep_floor", 2e-6, "floors.period_keep"),
            ("flip_floor", 2e-6, "floors.period_flip"),
        ],
    )
    def test_a_verdict_sized_at_another_reference_is_refused(
        self, verdict_dir: Path, field: str, value: float, registered: str
    ) -> None:
        """Review round 4, I1: §9.4 sizes the battery to §9.2's threshold and keep floor, and its
        verdict echoes the values its lock plan read. One planned at the 4e-4 and 2e-6 the
        fixture's lock once carried, which neither verdict of the directory gives, refuses every
        key. Oracle: the value K registers under ``registered``, read from the verdict it is
        taken from (the event-set verdict's ``threshold.median_mmd``, the period floors'
        ``floors.period_keep``). Mirror: the all-pass directory's battery, sized at them, refuses
        none."""
        event_set = json.loads((verdict_dir / "event_set.json").read_text())["result"]
        floors = json.loads((verdict_dir / "period_floors.json").read_text())["result"]
        reference = {
            "effect_threshold": event_set["threshold"]["median_mmd"],
            "floors.period_keep": floors["floors"]["period_keep"],
            "floors.period_flip": floors["floors"]["period_flip"],
        }
        assert self._battery_problems(verdict_dir) == set()
        echo = json.loads((verdict_dir / "battery.json").read_text())["result"]["config_echo"]
        assert echo[field] == reference[registered] != value
        self._rewrite(verdict_dir, lambda r: r["config_echo"].update({field: value}))
        assert self._battery_problems(verdict_dir) == {(k, "failing") for k in BATTERY_KEYS}

    def test_a_rate_still_above_the_target_under_the_fallback_refuses_the_rate_alone(
        self, verdict_dir: Path
    ) -> None:
        """Amendment 2026-11-29 (ninth entry): lock-in is refused until an amendment resolves it."""

        def over(r: dict[str, Any]) -> None:
            r.update(
                fallback_adopted=True,
                joint_false_positive_rate=0.12,
                joint_false_positive_target_met=False,
            )

        self._rewrite(verdict_dir, over)
        assert self._battery_problems(verdict_dir) == {
            ("battery.joint_false_positive_rate", "failing")
        }

    def test_a_verdict_without_a_field_names_that_key(self, verdict_dir: Path) -> None:
        self._rewrite(verdict_dir, lambda r: r.pop("minimums"))
        assert self._battery_problems(verdict_dir) == {("battery.minimums", "failing")}

    @pytest.mark.parametrize("change", ["power_target", "ladder_step", "dropped"])
    def test_a_verdict_decided_under_other_rule_constants_is_refused(
        self, verdict_dir: Path, change: str
    ) -> None:
        """The verdict echoes the constants ``decide`` ran under (2026-12-06): a target, a ladder
        step, or no echo at all, other than this code's, refuses every key. Mirror: the all-pass
        directory's verdict, composed through the driver, refuses none (``TestAllPass``)."""

        def other(r: dict[str, Any]) -> None:
            if change == "power_target":
                r["rules"]["power_target"] = 0.75
            elif change == "ladder_step":
                r["rules"]["ladder_step"]["contributing_eggs"] = 4
            else:
                del r["rules"]

        assert self._battery_problems(verdict_dir) == set()
        self._rewrite(verdict_dir, other)
        assert self._battery_problems(verdict_dir) == {(k, "failing") for k in BATTERY_KEYS}


# ------------------------------------------------------------------------------- the era check's E

E_KEY = "era_check.epoch_count"


def _stale_section_9_5_verdict(directory: Path, selected: int) -> None:
    """A §9.5 real run's verdict selecting ``selected``, left in ``directory``."""
    envelope = _aggregator_suite._envelope(
        E_CALIBRATION_ID, {"kind": "real", "selection": {"selected": selected}}
    )
    (directory / "e_calibration.json").write_text(json.dumps(envelope))


class TestTheEpochCountProducer:
    """K's writer composes E from the constant since §9.5's retirement (amendment 2026-12-08,
    seventh entry: "E is ten, fixed by rule"), through ``compose_registered``, the write path K's
    step calls, with nothing stood in. From 2026-12-07 it read E from §9.5's real verdict, tied to
    R. Oracle: the amendment's ten, which is the top of the era check's grid {1, …, 10}."""

    def test_e_is_ten_with_no_section_9_5_verdict(self, verdict_dir: Path) -> None:
        assert STAND_INS == {}
        assert E_CALIBRATION_ID not in _verdicts(verdict_dir)
        values = compose_registered(verdict_dir, registration=R)
        assert values.era_check.epoch_count == 10
        assert max(ERA_EPOCH_COUNTS) == 10

    def test_a_stale_section_9_5_verdict_does_not_move_e(self, verdict_dir: Path) -> None:
        """The writer reads no §9.5 verdict: one selecting 3 leaves E at ten (the gate refuses its
        unknown id: ``test_aggregator.py``'s ``TestSection95IsRetired``)."""
        _stale_section_9_5_verdict(verdict_dir, 3)
        assert E_CALIBRATION_ID in _verdicts(verdict_dir)
        assert compose_registered(verdict_dir, registration=R).era_check.epoch_count == 10

    def test_check_registered_holds_a_file_to_ten(self, verdict_dir: Path) -> None:
        """After K the gate composes the values again: a file holding another E is the one
        mismatch, at any R."""
        verdicts = _verdicts(verdict_dir)
        values = compose_registered_from(verdicts, registration=R)
        assert check_registered(values, verdicts, record_registration=R) == []
        other = dataclasses.replace(
            values, era_check=dataclasses.replace(values.era_check, epoch_count=7)
        )
        assert [m.key for m in check_registered(other, verdicts, record_registration=R)] == [E_KEY]
