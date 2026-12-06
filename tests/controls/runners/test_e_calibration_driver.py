"""§9.5's driver (``scripts/study1_e_calibration.py``), driven through its ``main``.

A run goes end to end on a small main set: eight registered events in the first half of 2001,
seven eggs, one of which starts reporting on 1 April, so E = 2 cuts there. The pilot's own kind is
run (its seed, its reason, both archives, its provisional plant), its shape cut down to E = 2, two
redraws and two sizing replicates, at 3 placements a group and B = 39, both below the floors and
allowed by the pilot's exploratory reason. Each step's exit status is read as the PBS job reads it.

At this size neither archive's check adopts, and no plant would make it: over the span's six months
the drift's variance ratio is at most 1.5 whatever a is (a = 400 was tried: no p below 0.3 in the
sizing). So the verdict oracle reads the p-values each epoch's verdict is built from, which differ
between the archives, as well as the adoption, which here does not.

Oracles:

- **the check is §7.8-D2's**: the verdict each check reports is
  :func:`gcpsig.controls.runners.era_check.run_era_check`'s on the same replicates, rebuilt here
  from the placement records and the archives; and the calls are seen (``era_check_verdict`` once
  per check and archive, ``epoch_replicate_p`` once per replicate and archive);
- **common random numbers**, by construction of the design note: every window the planted archive
  reads, the clean one reads at the same key, at the same cells; a redraw's key is the same at
  every E;
- **the plant moves trial values only**: each window the two archives serve has the same eggs and
  the same valid cells;
- **the record contract**: ``compose`` refuses (exit 1, no result written) a record without its
  seed, at another commit, or without a piece's timing, and composes the untouched records;
- **the pilot's shape**, as the note fixes it: one E, one set, one redraw (Q8, decided
  2026-12-06), both archives, four sizing replicates at two magnitudes, a = 1, c = 0.5, its own
  seed;
- **the era check's engines** (ledger rows 25 and 26): each recorded p is production's, rebuilt
  from the placements by the depth-6 build and ``run_test_a_on_features``, and each adoption the
  verdict on those; ``run`` reaches the sum engine and never the Gram engine, ``size`` the
  reverse.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.alternatives import egghosts as eh
from gcpsig.config import RNG_SEED
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import e_calibration as ec
from gcpsig.controls.runners import era_check as era
from gcpsig.controls.runners import null_control_records as store
from gcpsig.controls.runners.era_check import MergedEpoch
from tests.controls import era_records as er

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_e_calibration.py"
HEAD = "c" * 40
PENDING, REFUSED = 4, 1
SPLIT = date(2001, 4, 1)
SHAPE: dict[str, Any] = {
    "epochs": [2],
    "sets": 1,
    "redraws": 2,
    "sizing_replicates": 2,
    "sizing_steps": 2,
    "a_max": 4.0,
    "magnitude": 1.0,
    "c_phi": 0.5,
}
#: Below the floors, as the pilot's reason allows: 3 placements a group, and B = 39, the fewest
#: permutations at which a p below 0.05 (Test A's level, and the rate conjunct's) can occur.
REPLICATES, PERMUTATIONS = 3, 39


def _driver() -> ModuleType:
    sys.modules.pop("study1_e_calibration_test", None)
    spec = importlib.util.spec_from_file_location("study1_e_calibration_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_e_calibration_test"] = module
    spec.loader.exec_module(module)
    return module


drv = _driver()


def _periods() -> list[eh.Period]:
    def period(egg: int, start: datetime | None) -> eh.Period:
        return eh.Period(
            egg_id=egg,
            family="Orion",
            valid_from=start,
            valid_to=None,
            latitude=None,
            longitude=None,
            row=egg,
            basis="keyword",
        )

    split = datetime(SPLIT.year, SPLIT.month, SPLIT.day, tzinfo=UTC)
    return [period(e, None) for e in range(1, 7)] + [period(7, split)]


def _inputs(root: Path) -> tuple[Path, Path]:
    registry = root / "registry.html"
    registry.write_bytes(b"a stand-in registry; the driver's loader is patched\n")
    egghosts = root / "egghosts_locked.csv"
    eh.write_locked(_periods(), egghosts)
    return registry, egghosts


def _patch(mp: pytest.MonkeyPatch) -> None:
    mp.setattr(drv, "start_state", lambda _driver: HEAD)
    mp.setattr(drv, "unmoved", lambda _commit, _driver: None)
    mp.setattr(drv, "load_event_registry", lambda _path: er.small_registry())
    mp.setattr(drv, "PILOT_SHAPE", dict(SHAPE))


def _plan_args(out: Path, registry: Path, egghosts: Path, *extra: str) -> list[str]:
    return [
        "plan",
        "--registry",
        str(registry),
        "--egghosts",
        str(egghosts),
        "--out",
        str(out),
        "--first",
        er.SMALL_FIRST.isoformat(),
        "--last",
        er.SMALL_LAST.isoformat(),
        "--replicates",
        str(REPLICATES),
        "--permutations",
        str(PERMUTATIONS),
        *extra,
    ]


def _until_done(step: str, out: Path) -> None:
    for _ in range(10):
        rc = drv.main([step, "--out", str(out)])
        if rc == 0:
            return
        assert rc == PENDING, f"{step} exited {rc}"
    raise AssertionError(f"{step} never finished")


@pytest.fixture(scope="module")
def pilot(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """The pilot's kind, end to end to just before compose, with every window read logged."""
    root = tmp_path_factory.mktemp("e_calibration")
    out = root / "out"
    registry, egghosts = _inputs(root)
    reads: list[tuple[tuple[int, int], float, datetime, tuple[int, ...], bytes]] = []
    original = ec.TrialArchive.window

    def logged(self: ec.TrialArchive, t_start: datetime, duration_seconds: int) -> Any:
        w = original(self, t_start, duration_seconds)
        key = (int(self.key[0]), int(self.key[1]))
        reads.append((key, self.magnitude, t_start, w.egg_ids, w.valid_mask.tobytes()))
        return w

    with pytest.MonkeyPatch.context() as mp:
        _patch(mp)
        mp.setattr(ec.TrialArchive, "window", logged)
        assert drv.main([*_plan_args(out, registry, egghosts), "--pilot"]) == 0
        _until_done("place", out)
        _until_done("size", out)
        assert drv.main(["run", "--out", str(out)]) == 0
    yield {"out": out, "root": root, "reads": reads, "registry": registry, "egghosts": egghosts}


def _plan(out: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((out / drv.PLAN_FILE).read_text(encoding="utf-8"))
    return doc


class TestPilotShape:
    def test_the_note_s_shape(self) -> None:
        shape = dict(drv.PILOT_SHAPE)
        assert shape == {
            "epochs": [10],
            "sets": 1,
            "redraws": 1,
            "sizing_replicates": 4,
            "sizing_steps": 2,
            "a_max": 4.0,
            "magnitude": 1.0,
            "c_phi": 0.5,
        }
        assert ec.MEASUREMENT_SEED != RNG_SEED

    def test_its_run_scores_one_e_one_set_one_redraw_at_two_hundred(self) -> None:
        plan = {**drv.PILOT_SHAPE, "replicates": 200}
        decided = {(10, 0): (MergedEpoch(("e00",), 40), MergedEpoch(("e01", "e02"), 60))}
        units = drv.check_units(plan, decided)
        assert len(units) == 1 * 2 * 200
        assert {(n, g) for n, g, *_ in units} == {(10, 0)}
        assert {d for _, _, d, _, _ in units} == {0}

    def test_the_plan_records_the_pilot_s_seed_reason_and_shape(
        self, pilot: dict[str, Any]
    ) -> None:
        plan = _plan(pilot["out"])
        assert plan["kind"] == drv.PILOT and plan["seed"] == ec.MEASUREMENT_SEED
        assert plan["exploratory_reason"] == drv.PILOT_REASON
        assert {k: plan[k] for k in SHAPE} == SHAPE
        assert plan["events"] == 8
        assert plan["cuts"]["2"]["event_counts"] == {"e00": 4, "e01": 4}
        assert plan["cuts"]["2"]["epochs"][1]["first_day"] == SPLIT.isoformat()


class TestThePieces:
    def test_each_record_carries_its_seed_and_its_pieces(self, pilot: dict[str, Any]) -> None:
        out = pilot["out"]
        found = {"placements": 0, "checks": 0, "sizing/match": 0, "sizing/a": 0}
        expect = {
            "placements": {"matching"},
            "checks": {"features_clean", "test_a_clean", "features_planted", "test_a_planted"},
            "sizing/match": {"matching"},
            "sizing/a": {"features", "test_a"},
        }
        for path in out.rglob("*.json"):
            if path.name == drv.PLAN_FILE:
                continue
            rel = path.relative_to(out).as_posix()
            kind = next(k for k in found if rel.startswith(k))
            doc = json.loads(path.read_text(encoding="utf-8"))
            assert doc["git_commit"] == HEAD
            assert doc["record"]["seed"] == ec.MEASUREMENT_SEED
            assert set(doc["record"]["pieces"]) == expect[kind], rel
            found[kind] += 1
        # 3 placements of each of the two epochs; 2 redraws x 2 epochs x 3; 2 matches
        assert found["placements"] == 6 and found["checks"] == 12 and found["sizing/match"] == 2
        # one magnitude, or two if a_max reached Type-I 0.10 on two replicates; each read in full
        read = len(list((out / "sizing").glob("a*")))
        assert read in (1, 2) and found["sizing/a"] == SHAPE["sizing_replicates"] * read

    def test_both_archives_are_scored_at_the_pilot_s_plant(self, pilot: dict[str, Any]) -> None:
        for path in (pilot["out"] / "checks").rglob("*.json"):
            record = json.loads(path.read_text(encoding="utf-8"))["record"]
            assert set(record["p"]) == {"clean", "planted"}
            assert record["magnitude"] == SHAPE["magnitude"]


class TestCommonRandomNumbers:
    def test_the_planted_archive_reads_every_window_the_clean_one_reads(
        self, pilot: dict[str, Any]
    ) -> None:
        checks = {ec.trial_key(ec.MEASUREMENT_SEED, 0, d) for d in range(SHAPE["redraws"])}
        reads = [(k, a, t) for k, a, t, _, _ in pilot["reads"] if k in checks]
        clean = {(k, t) for k, a, t in reads if a == 0.0}
        planted = {(k, t) for k, a, t in reads if a == SHAPE["magnitude"]}
        assert clean and clean == planted
        assert {a for _, a, _ in reads} == {0.0, SHAPE["magnitude"]}

    def test_the_plant_moves_no_egg_and_no_valid_cell(self, pilot: dict[str, Any]) -> None:
        cells: dict[tuple[Any, datetime], set[tuple[tuple[int, ...], bytes]]] = {}
        for k, _, t, eggs, mask in pilot["reads"]:
            cells.setdefault((k, t), set()).add((eggs, mask))
        assert all(len(v) == 1 for v in cells.values())

    def test_a_redraw_s_key_is_the_same_at_every_e(self) -> None:
        assert ec.trial_key(ec.MEASUREMENT_SEED, 0, 1) == ec.trial_key(ec.MEASUREMENT_SEED, 0, 1)
        keys = {(n, ec.trial_key(ec.MEASUREMENT_SEED, 0, 1)) for n in ec.E_GRID}
        assert len({k for _, k in keys}) == 1


def _compose(out: Path) -> int:
    with pytest.MonkeyPatch.context() as mp:
        _patch(mp)
        rc: int = drv.main(["compose", "--out", str(out)])
        return rc


class TestTheCheckIsSevenEightD2s:
    def test_compose_calls_the_check_s_verdict_on_the_records_p_values(
        self, pilot: dict[str, Any], tmp_path: Path
    ) -> None:
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        calls: list[dict[str, list[float]]] = []
        original = era.era_check_verdict

        def spy(p_values: Any, **kw: Any) -> era.EraCheckResult:
            calls.append({k: list(v) for k, v in p_values.items()})
            return original(p_values, **kw)

        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            mp.setattr(era, "era_check_verdict", spy)
            assert drv.main(["compose", "--out", str(out)]) == 0
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))
        assert len(result["checks"]) == 2 and len(calls) == 4  # 2 redraws x 2 archives
        for d in range(2):
            for a in ec.ARCHIVES:
                expected = {
                    label: [
                        json.loads(p.read_text(encoding="utf-8"))["record"]["p"][a]
                        for p in sorted(
                            (out / f"checks/E02/g00/d{d:03d}/{label}").glob("*.json"),
                            key=lambda q: int(q.stem),
                        )
                    ]
                    for label in ("e00", "e01")
                }
                assert expected in calls

    def test_each_verdict_is_run_era_check_s_on_the_same_replicates(
        self, pilot: dict[str, Any], tmp_path: Path
    ) -> None:
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        assert _compose(out) == 0
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))
        plan = _plan(out)
        decided, owed = drv.merge_plans(out, plan, HEAD)
        assert not owed
        merged = decided[(2, 0)]
        index = ec.Coverage.from_record(plan["coverage"]).index()
        seen: dict[str, list[list[float]]] = {"clean": [], "planted": []}
        for check in result["checks"]:
            key = ec.trial_key(ec.MEASUREMENT_SEED, 0, check["redraw"])
            for a, magnitude in (("clean", 0.0), ("planted", SHAPE["magnitude"])):
                archive = ec.TrialArchive(index, key, magnitude=magnitude)
                replicates = {
                    m.label: [
                        ef.epoch_replicate(
                            None,
                            store.read_records(
                                out, f"placements/E02/g00/{m.label}", REPLICATES, HEAD
                            )[r],
                            window_of=archive.window,
                        )
                        for r in range(REPLICATES)
                    ]
                    for m in merged
                }
                verdict = era.run_era_check(
                    replicates,
                    plan=merged,
                    c_phi=0.5,
                    B=PERMUTATIONS,
                    seed=ec.MEASUREMENT_SEED,
                    exploratory_reason="the oracle: run_era_check on the same replicates",
                )
                assert check["adopt"][a] == verdict.adopt_era_augmented_match
                # What the verdict is built from: each epoch's p-values, the records' for this
                # archive, in replicate order.
                for epoch in verdict.epochs:
                    recorded = [
                        json.loads(q.read_text(encoding="utf-8"))["record"]["p"][a]
                        for q in sorted(
                            (out / f"checks/E02/g00/d{check['redraw']:03d}/{epoch.epoch}").glob(
                                "*.json"
                            ),
                            key=lambda q: int(q.stem),
                        )
                    ]
                    assert list(epoch.p_values) == recorded
                    seen[a].append(recorded)
        # The oracle can fail: the archives' p-values differ, so a swap would show.
        assert seen["clean"] != seen["planted"]

    def test_run_scores_through_the_check_s_replicate_p(self, tmp_path: Path) -> None:
        out = tmp_path / "out"
        registry, egghosts = _inputs(tmp_path)
        seen: list[tuple[str, int]] = []
        original = era.epoch_replicate_p

        def spy(rep: Any, **kw: Any) -> float:
            seen.append((kw["epoch"], kw["replicate"]))
            return float(original(rep, **kw))

        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            mp.setattr(drv, "PILOT_SHAPE", {**SHAPE, "redraws": 1, "sizing_replicates": 1})
            mp.setattr(era, "epoch_replicate_p", spy)
            assert drv.main([*_plan_args(out, registry, egghosts), "--pilot"]) == 0
            _until_done("place", out)
            assert drv.main(["run", "--out", str(out)]) == 0
        # one call per replicate and archive: 2 epochs x 3 replicates x 2 archives
        assert sorted(seen) == sorted(
            (e, r) for e in ("e00", "e01") for r in range(3) for _ in "ab"
        )


class TestTheCheckSEngine:
    """The era check's two engine changes through ``main`` (``docs/optimization_ledger.md`` rows 25
    and 26): ``run`` scores each check replicate's features at depth 5 without the echo and its
    Test A by sufficient sums, and records production's p; ``size`` keeps production's Test A.
    The oracle is the path the check took before 2026-12-06, rebuilt here from the placement records
    and the archives: the depth-6 build read at depth 5 (``contrast_features(...).at_depth(5)``)
    and production's Test A on it (``run_test_a_on_features``, three Grams a draw)."""

    def test_each_recorded_p_and_adoption_is_production_s(
        self, pilot: dict[str, Any], tmp_path: Path
    ) -> None:
        from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
        from gcpsig.supervised.phase3.features import contrast_features
        from gcpsig.supervised.test_a import run_test_a_on_features

        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        assert _compose(out) == 0
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))
        plan = _plan(out)
        merged = drv.merge_plans(out, plan, HEAD)[0][(2, 0)]
        index = ec.Coverage.from_record(plan["coverage"]).index()
        compared: list[float] = []
        for check in result["checks"]:
            d = check["redraw"]
            key = ec.trial_key(ec.MEASUREMENT_SEED, 0, d)
            for a, magnitude in (("clean", 0.0), ("planted", SHAPE["magnitude"])):
                archive = ec.TrialArchive(index, key, magnitude=magnitude)
                production: dict[str, list[float]] = {}
                for m in merged:
                    placements = store.read_records(
                        out, f"placements/E02/g00/{m.label}", REPLICATES, HEAD
                    )
                    records = sorted(
                        (out / f"checks/E02/g00/d{d:03d}/{m.label}").glob("*.json"),
                        key=lambda q: int(q.stem),
                    )
                    production[m.label] = []
                    for r, (placement, path) in enumerate(zip(placements, records, strict=True)):
                        events, baselines = contrast_features(
                            None,
                            ef.placement_contrast(placement),
                            tau=SUBPATH_TAU_HEADLINE,
                            window_of=archive.window,
                        ).at_depth(5)
                        p = run_test_a_on_features(
                            events,
                            baselines,
                            depth=5,
                            T_seconds=900,
                            c_phi=SHAPE["c_phi"],
                            kernel="linear",
                            B=PERMUTATIONS,
                            seed=era.era_check_seed(m.label, r, seed=ec.MEASUREMENT_SEED),
                            exploratory_reason="the oracle: production's Test A",
                        ).p_value
                        recorded = json.loads(path.read_text(encoding="utf-8"))["record"]["p"][a]
                        assert recorded == p, (d, a, m.label, r)
                        production[m.label].append(p)
                        compared.append(p)
                verdict = era.era_check_verdict(
                    production,
                    plan=merged,
                    c_phi=SHAPE["c_phi"],
                    B=PERMUTATIONS,
                    seed=ec.MEASUREMENT_SEED,
                    exploratory_reason="the oracle: production's Test A",
                )
                assert check["adopt"][a] == verdict.adopt_era_augmented_match
        assert len(compared) == 2 * 2 * 2 * REPLICATES and len(set(compared)) > 1

    def test_run_scores_by_sums_and_size_by_production_s_engine(self, tmp_path: Path) -> None:
        import gcpsig.supervised.test_a as test_a

        out = tmp_path / "out"
        registry, egghosts = _inputs(tmp_path)
        calls = {"sums": 0, "production": 0}
        from gcpsig.mmd import permutation_test as production
        from gcpsig.mmd.permutation import linear_sum_permutation_test as sums

        def counted_sums(*a: Any, **k: Any) -> Any:
            calls["sums"] += 1
            return sums(*a, **k)

        def counted_production(*a: Any, **k: Any) -> Any:
            calls["production"] += 1
            return production(*a, **k)

        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            mp.setattr(drv, "PILOT_SHAPE", {**SHAPE, "redraws": 1, "sizing_replicates": 1})
            mp.setattr(era, "linear_sum_permutation_test", counted_sums)
            mp.setattr(test_a, "permutation_test", counted_production)
            assert drv.main([*_plan_args(out, registry, egghosts), "--pilot"]) == 0
            _until_done("place", out)
            _until_done("size", out)
            assert calls["sums"] == 0 and calls["production"] > 0
            calls.update(sums=0, production=0)
            assert drv.main(["run", "--out", str(out)]) == 0
        # 2 epochs x 3 replicates x 2 archives, all by sums
        assert calls == {"sums": 12, "production": 0}


class TestComposeRefuses:
    def _tamper(self, pilot: dict[str, Any], tmp_path: Path, change: Any) -> Path:
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        path = next((out / "checks").rglob("*.json"))
        doc = json.loads(path.read_text(encoding="utf-8"))
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf-8")
        return out

    def test_the_untouched_records_compose(self, pilot: dict[str, Any], tmp_path: Path) -> None:
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        assert _compose(out) == 0 and (out / drv.RESULT_FILE).exists()
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))
        assert {"matching", "features_clean", "test_a_planted", "sizing_test_a"} <= set(
            result["cost"]
        )
        assert result["selection"] is None  # the pilot selects nothing
        assert set(result["rates"]["2"]) == {"clean", "planted"}

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d["record"].pop("seed"),
            lambda d: d.update(git_commit="d" * 40),
            lambda d: d["record"]["pieces"].pop("test_a_planted"),
            lambda d: d["record"]["pieces"]["features_clean"].pop("wall_s"),
        ],
        ids=["no seed", "another commit", "a piece missing", "a timing missing"],
    )
    def test_a_record_without_its_provenance(
        self, pilot: dict[str, Any], tmp_path: Path, change: Any
    ) -> None:
        out = self._tamper(pilot, tmp_path, change)
        assert _compose(out) == REFUSED
        assert not (out / drv.RESULT_FILE).exists()


class TestPlanRefuses:
    def test_a_real_run_without_its_inputs(self, tmp_path: Path) -> None:
        registry, egghosts = _inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            rc = drv.main(
                [
                    "plan",
                    "--registry",
                    str(registry),
                    "--egghosts",
                    str(egghosts),
                    "--out",
                    str(tmp_path / "out"),
                    "--real",
                ]
            )
        assert rc == REFUSED and not (tmp_path / "out" / drv.PLAN_FILE).exists()

    def test_a_stand_in_below_the_floors_without_a_reason(self, tmp_path: Path) -> None:
        registry, egghosts = _inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            rc = drv.main(
                [
                    *_plan_args(tmp_path / "out", registry, egghosts),
                    "--synthetic-stand-in",
                    "--c-phi",
                    "0.5",
                ]
            )
        assert rc == REFUSED and not (tmp_path / "out" / drv.PLAN_FILE).exists()


class TestCentralPlan:
    def test_it_must_be_the_same_thinned_geometry(self) -> None:
        planned = ef.main_set_plan(er.small_registry())
        thinned, _ = drv.thinned_rosters(_periods(), planned)
        events: list[dict[str, Any]] = [
            {
                "event_id": w.event_id,
                "t_start": w.t_start.isoformat(),
                "eggs": list(thinned[w.event_id]),
            }
            for w in planned
        ]
        seed = drv.lockin.lock_seed("central")
        doc = {"seed": seed, "geometries": [{"name": "main_thinned", "events": events}]}
        assert drv.central_plan_failures(doc, thinned, planned) == []
        events[0] = {**events[0], "eggs": events[0]["eggs"][:-1]}
        assert drv.central_plan_failures(doc, thinned, planned)
        assert drv.central_plan_failures({**doc, "seed": seed + 1}, thinned, planned)
