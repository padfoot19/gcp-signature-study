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
  verdict on those; ``run`` reaches the sum engine and never the Gram engine, the pilot's ``size``
  the reverse;
- **the sizing's engine by kind** (Q12, the owner's decision of 2026-12-06): a real run's and a
  stand-in's ``size`` reach the sum engine and never production's, the pilot's the reverse, each
  seen by spies on both engines with the B and permutation seed they are given; each recorded
  sizing p is production's (``run_test_a_on_features`` on the features rebuilt from the records,
  at the plan's B and the sizing's seed); the plan and each sizing record name the engine, and
  ``size`` and ``compose`` refuse a plan or a record that names another.
- **the Lock-in clause's order** (2026-12-07; the design note's §14): a real ``plan`` and
  ``compose`` exit 3 before their first read at a lock state short of R or past K
  (``tests.acquisition.phase1_days``' DRAFT and AFTER_K), and run at AFTER_R, recording it; the
  pilot and a stand-in never read the lock state (a spy on ``read_lock_state``);
- **the verdict K reads** (2026-12-07): ``compose`` writes a verdict envelope under §9.5's control
  id; the pilot's is refused as K's writer reads it (a ``ValueError``, not undecided), and a real
  run whose plant is out of reach in the bracket composes a verdict that selects no E, which K's
  writer refuses as undecided (``EpochCountUndecidedError``). The out-of-reach case is the small
  set's own: no plant moves its p below 0.3 (above), so the first read, at a_max = 4, misses.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import re
import shutil
import sys
from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.alternatives import egghosts as eh
from gcpsig.config import RNG_SEED
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import e_calibration as ec
from gcpsig.controls.runners import era_check as era
from gcpsig.controls.runners import null_control_records as store
from gcpsig.controls.runners.era_check import MergedEpoch
from tests.acquisition.phase1_days import AFTER_K, AFTER_R, DRAFT
from tests.controls import era_records as er
from tests.controls.runners import e_calibration_records

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_e_calibration.py"
HEAD = "c" * 40
PENDING, REFUSED, ORDER_REFUSED = 4, 1, 3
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
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))["result"]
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
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))["result"]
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
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))["result"]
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
        """The pilot: its checks on the era check's sum engine, its sizing on production's. The sum
        engine is spied where the era check binds it and where §9.5's sizing binds it."""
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
            mp.setattr(ec, "linear_sum_permutation_test", counted_sums)
            mp.setattr(test_a, "permutation_test", counted_production)
            assert drv.main([*_plan_args(out, registry, egghosts), "--pilot"]) == 0
            _until_done("place", out)
            _until_done("size", out)
            assert calls["sums"] == 0 and calls["production"] > 0
            calls.update(sums=0, production=0)
            assert drv.main(["run", "--out", str(out)]) == 0
        # 2 epochs x 3 replicates x 2 archives, all by sums
        assert calls == {"sums": 12, "production": 0}


def _sizing_records(out: Path) -> list[dict[str, Any]]:
    """Every sizing p record, in (magnitude, replicate) order."""
    return [
        json.loads(path.read_text(encoding="utf-8"))["record"]
        for folder in sorted((out / "sizing").glob("a*"))
        for path in sorted(folder.glob("*.json"), key=lambda q: int(q.stem))
    ]


def _production_sizing_p(out: Path, record: Mapping[str, Any]) -> float:
    """The oracle: production's p for a sizing record, rebuilt from its inputs and not its p.

    The replicate's match read back from ``OUT/sizing/match``, its archive at the sizing's trial
    key and the record's magnitude, its features by ``epoch_replicate``, and
    ``run_test_a_on_features`` (three Grams rebuilt a draw) at the plan's c and B and the sizing's
    permutation seed under the plan's seed.
    """
    from gcpsig.supervised.test_a import run_test_a_on_features

    plan = _plan(out)
    replicate = int(record["replicate"])
    match = json.loads(
        store.record_path(out, "sizing/match", replicate).read_text(encoding="utf-8")
    )["record"]
    index = ec.Coverage.from_record(plan["coverage"]).index()
    archive = ec.TrialArchive(
        index, ec.sizing_trial_key(int(plan["seed"]), replicate), magnitude=record["magnitude"]
    )
    rep = ef.epoch_replicate(None, match, window_of=archive.window)
    return float(
        run_test_a_on_features(
            rep.event_features,
            rep.baseline_features,
            depth=5,
            T_seconds=900,
            c_phi=float(plan["c_phi"]),
            kernel="linear",
            B=int(plan["n_permutations"]),
            seed=ec.sizing_test_a_seed(int(plan["seed"]), replicate),
            exploratory_reason="the oracle: production's Test A",
        ).p_value
    )


class _EngineSpies:
    """Both engines, counted with the B and seed each is given: the sum engine where §9.5's sizing
    binds it (and the era check, for completeness), production's where Test A's feature entry
    binds ``permutation_test``."""

    def __init__(self, mp: pytest.MonkeyPatch) -> None:
        import gcpsig.supervised.test_a as test_a
        from gcpsig.mmd import permutation_test as production
        from gcpsig.mmd.permutation import linear_sum_permutation_test as sums

        self.sums: list[tuple[int, int | None]] = []
        self.production: list[tuple[int, int | None]] = []

        def counted_sums(x: Any, y: Any, b: int, *, seed: int | None = None) -> Any:
            self.sums.append((b, seed))
            return sums(x, y, b, seed=seed)

        def counted_production(x: Any, y: Any, statistic: Any, **k: Any) -> Any:
            self.production.append((k["B"], k["seed"]))
            return production(x, y, statistic, **k)

        mp.setattr(ec, "linear_sum_permutation_test", counted_sums)
        mp.setattr(era, "linear_sum_permutation_test", counted_sums)
        mp.setattr(test_a, "permutation_test", counted_production)


def _real_plan_args(root: Path, out: Path, mp: pytest.MonkeyPatch) -> list[str]:
    """``plan --real`` on the small main set, its refusals met by stand-ins: the small span as the
    main set, the stand-in registry's hash as the pinned snapshot's, §9.4's central plan built on
    this geometry, and §9.1's c read as 0.5; the verdict's registered echo held to the same span and
    hash. One sizing replicate, in the bracket the owner decided (a_max = 4, 8 reads), and the
    registered echo's count held to it; on this small set the first read misses, so the sizing
    stops there. The auxiliary manifest pins the egg-host file's own sha256, from its bytes, since
    a real plan refuses any other (2026-12-07). The lock state is after R (AFTER_R)."""
    registry, egghosts = _inputs(root)
    planned = ef.main_set_plan(er.small_registry())
    thinned, _ = drv.thinned_rosters(_periods(), planned)
    central = root / "central_plan.json"
    events = [
        {
            "event_id": w.event_id,
            "t_start": w.t_start.isoformat(),
            "eggs": list(thinned[w.event_id]),
        }
        for w in planned
    ]
    central.write_text(
        json.dumps(
            {
                "seed": drv.lockin.lock_seed("central"),
                "geometries": [{"name": drv.THINNED_GEOMETRY, "events": events}],
            }
        ),
        encoding="utf-8",
    )
    verdict = root / "event_set_verdict.json"
    verdict.write_text("{}", encoding="utf-8")
    mp.setattr(drv, "REGISTRY_SNAPSHOT_SHA256", drv._sha256(registry))
    mp.setattr(drv, "MAIN_SET", (er.SMALL_FIRST, er.SMALL_LAST))
    mp.setattr(drv, "_selected_c", lambda _path: 0.5)
    mp.setattr(drv, "read_lock_state", lambda *_a, **_k: AFTER_R)
    mp.setitem(ec.REGISTERED_ECHO, "first", er.SMALL_FIRST.isoformat())
    mp.setitem(ec.REGISTERED_ECHO, "last", er.SMALL_LAST.isoformat())
    mp.setitem(ec.REGISTERED_ECHO, "registry_sha256", drv._sha256(registry))
    mp.setitem(ec.REGISTERED_ECHO, "sizing_replicates", 1)
    e_calibration_records.lock_egghosts(mp, root, hashlib.sha256(egghosts.read_bytes()).hexdigest())
    return [
        "plan",
        "--registry",
        str(registry),
        "--egghosts",
        str(egghosts),
        "--out",
        str(out),
        "--real",
        "--central-plan",
        str(central),
        "--event-set-verdict",
        str(verdict),
        "--sizing-replicates",
        "1",
    ]


class TestTheSizingEngine:
    """The sizing's engine by the run's kind (the owner's decision of 2026-12-06, Q12; design notes
    ninth entry), through ``main``: a real run's and a stand-in's on the era check's sum engine,
    the pilot's on production's, as it was built and submitted before Q12."""

    def test_each_kind_s_engine(self) -> None:
        """The table the plan writes from: the pilot alone keeps production's engine, and the
        sizing reach probe (2026-12-07) reads the real sizing's."""
        assert drv.SIZING_ENGINE == {
            drv.REAL: ec.SIZING_ENGINE_SUM,
            drv.STAND_IN: ec.SIZING_ENGINE_SUM,
            drv.PILOT: ec.SIZING_ENGINE_PRODUCTION,
            drv.PROBE: ec.SIZING_ENGINE_SUM,
        }

    def test_a_real_run_sizes_on_the_sum_engine_at_b_10000_and_its_seed(
        self, tmp_path: Path
    ) -> None:
        """At the real run's B = 10,000 and seed (``RNG_SEED``): the sum engine is given the
        sizing's B and permutation seed (stream 9_505), production's engine is never reached, the
        plan and the record name the sum engine, and the recorded p is production's."""
        out = tmp_path / "out"
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            assert drv.main(_real_plan_args(tmp_path, out, mp)) == 0
            spies = _EngineSpies(mp)
            assert drv.main(["size", "--out", str(out)]) == 0
        plan = _plan(out)
        assert plan["kind"] == drv.REAL and plan["seed"] == RNG_SEED
        assert plan["n_permutations"] == 10_000 and plan["exploratory_reason"] is None
        assert plan["sizing_engine"] == ec.SIZING_ENGINE_SUM
        assert spies.sums == [(10_000, ec.sizing_test_a_seed(RNG_SEED, 0))]
        assert spies.production == []
        (record,) = _sizing_records(out)
        assert record["engine"] == ec.SIZING_ENGINE_SUM and record["magnitude"] == 4.0
        assert record["p"] == _production_sizing_p(out, record)

    def test_a_stand_in_sizes_on_the_sum_engine_at_its_own_b(self, tmp_path: Path) -> None:
        """At B = 39 (below the floor, with a reason), so a B the engine did not get from the plan
        shows in the p: each recorded p is production's at the plan's B and the sizing's seed."""
        out = tmp_path / "out"
        registry, egghosts = _inputs(tmp_path)
        args = [
            *_plan_args(out, registry, egghosts),
            "--synthetic-stand-in",
            "--c-phi",
            "0.5",
            "--exploratory-reason",
            "a test of the stand-in's sizing below the floors",
            "--sizing-replicates",
            "3",
            "--sizing-steps",
            "1",
        ]
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            assert drv.main(args) == 0
            spies = _EngineSpies(mp)
            assert drv.main(["size", "--out", str(out)]) == 0
        assert _plan(out)["sizing_engine"] == ec.SIZING_ENGINE_SUM
        assert sorted(spies.sums) == sorted(
            (PERMUTATIONS, ec.sizing_test_a_seed(RNG_SEED, r)) for r in range(3)
        )
        assert spies.production == []
        records = _sizing_records(out)
        assert len(records) == 3 and {r["engine"] for r in records} == {ec.SIZING_ENGINE_SUM}
        ps = [r["p"] for r in records]
        assert ps == [_production_sizing_p(out, r) for r in records]
        assert len(set(ps)) > 1  # three distinct p: a stream the engine did not get would show

    def test_the_pilot_sizes_on_production_s_engine(self, pilot: dict[str, Any]) -> None:
        """The pilot's plan and every sizing record name production's engine, and each p is
        production's."""
        out = pilot["out"]
        assert _plan(out)["sizing_engine"] == ec.SIZING_ENGINE_PRODUCTION
        records = _sizing_records(out)
        assert records and {r["engine"] for r in records} == {ec.SIZING_ENGINE_PRODUCTION}
        assert [r["p"] for r in records] == [_production_sizing_p(out, r) for r in records]

    @pytest.mark.parametrize(
        "change",
        [
            lambda plan: plan.update(sizing_engine=ec.SIZING_ENGINE_SUM),
            lambda plan: plan.pop("sizing_engine"),
            lambda plan: plan.update(sizing_engine="gram"),
        ],
        ids=["another engine than its kind's", "none (written before Q12)", "an unknown one"],
    )
    def test_size_refuses_a_plan_whose_engine_is_not_its_kind_s(
        self, pilot: dict[str, Any], tmp_path: Path, change: Any
    ) -> None:
        """Through ``size`` on the pilot's records: the untouched plan reads its finished sizing and
        exits 0; a plan naming another engine, or none, exits 1."""
        for tampered in (False, True):
            out = tmp_path / f"out_{tampered}"
            shutil.copytree(pilot["out"], out)
            if tampered:
                plan = _plan(out)
                change(plan)
                (out / drv.PLAN_FILE).write_text(json.dumps(plan), encoding="utf-8")
            with pytest.MonkeyPatch.context() as mp:
                _patch(mp)
                rc = drv.main(["size", "--out", str(out)])
            assert rc == (REFUSED if tampered else 0)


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
        result = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))["result"]
        assert {"matching", "features_clean", "test_a_planted", "sizing_test_a"} <= set(
            result["cost"]
        )
        assert result["selection"] is None  # the pilot selects nothing
        assert set(result["rates"]["2"]) == {"clean", "planted"}
        assert result["sizing"]["engine"] == ec.SIZING_ENGINE_PRODUCTION

    def test_the_pilot_s_verdict_is_refused_as_k_reads_it(
        self, pilot: dict[str, Any], tmp_path: Path
    ) -> None:
        """Composed through ``main`` under §9.5's control id: a verdict K's writer refuses as not a
        real run's (a ``ValueError``), never as an undecided one, and never gives an E."""
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        assert _compose(out) == 0
        envelope = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))
        assert envelope["control_id"] == ec.E_CALIBRATION_ID
        assert envelope["result"]["kind"] == drv.PILOT
        with pytest.raises(ValueError) as refused:
            ec.selected_epoch_count(envelope, c_phi=0.5)
        assert not isinstance(refused.value, ec.EpochCountUndecidedError)

    def test_a_plan_written_at_another_commit(self, pilot: dict[str, Any], tmp_path: Path) -> None:
        """Every record at this commit, the plan alone at another: refused, no result."""
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        plan = _plan(out)
        plan["git_commit"] = "d" * 40
        (out / drv.PLAN_FILE).write_text(json.dumps(plan), encoding="utf-8")
        assert _compose(out) == REFUSED
        assert not (out / drv.RESULT_FILE).exists()

    def test_a_sizing_record_scored_on_another_engine(
        self, pilot: dict[str, Any], tmp_path: Path
    ) -> None:
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        path = next((out / "sizing").glob("a*/*.json"))
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["record"]["engine"] = ec.SIZING_ENGINE_SUM
        path.write_text(json.dumps(doc), encoding="utf-8")
        assert _compose(out) == REFUSED
        assert not (out / drv.RESULT_FILE).exists()

    @pytest.mark.parametrize(
        "change",
        [
            lambda plan: plan.update(sizing_engine=ec.SIZING_ENGINE_SUM),
            lambda plan: plan.pop("sizing_engine"),
        ],
        ids=["another engine than its kind's", "none (written before Q12)"],
    )
    def test_a_plan_whose_engine_is_not_its_kind_s(
        self, pilot: dict[str, Any], tmp_path: Path, change: Any
    ) -> None:
        """The pilot's records under a plan naming the sum engine, or none: refused, no result.

        ``compose`` reads the plan's engine through ``sizing_engine``, so a plan whose engine is
        not its kind's is refused before any record is read against it.
        """
        out = tmp_path / "out"
        shutil.copytree(pilot["out"], out)
        plan = _plan(out)
        change(plan)
        (out / drv.PLAN_FILE).write_text(json.dumps(plan), encoding="utf-8")
        assert _compose(out) == REFUSED
        assert not (out / drv.RESULT_FILE).exists()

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
        """After R (the order admits it), so the refusal is the inputs' own."""
        registry, egghosts = _inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            mp.setattr(drv, "read_lock_state", lambda *_a, **_k: AFTER_R)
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


# ------------------------------------------------------------------------------- the lock-in order


class _ReachedError(Exception):
    """A read the order check should have stopped before."""


def _reached(*_a: Any, **_k: Any) -> Any:
    raise _ReachedError


def _code(argv: list[str]) -> int:
    """``main``'s status as the job reads it: a ``SystemExit`` (the order's refusal) included."""
    try:
        return int(drv.main(argv))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else REFUSED


@pytest.fixture(scope="module")
def real_out(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A real run planned and sized after R, before compose: its plant out of reach."""
    root = tmp_path_factory.mktemp("e_calibration_real")
    out = root / "out"
    with pytest.MonkeyPatch.context() as mp:
        _patch(mp)
        assert drv.main(_real_plan_args(root, out, mp)) == 0
        assert drv.main(["size", "--out", str(out)]) == 0
    return out


class TestTheLockInOrder:
    """§9.5 runs after R and before K (the Lock-in clause; the design note's Q3 and §14)."""

    @pytest.mark.parametrize("state", [DRAFT, AFTER_K], ids=["draft", "after-K"])
    def test_a_real_plan_outside_the_window_exits_3_before_any_read(
        self, tmp_path: Path, state: Any
    ) -> None:
        out = tmp_path / "out"
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            args = _real_plan_args(tmp_path, out, mp)
            mp.setattr(drv, "read_lock_state", lambda *_a, **_k: state)
            mp.setattr(drv, "load_event_registry", _reached)
            mp.setattr(drv, "_selected_c", _reached)
            assert _code(args) == ORDER_REFUSED
        assert not (out / drv.PLAN_FILE).exists()

    def test_after_r_a_real_plan_runs_and_records_its_state(self, real_out: Path) -> None:
        """The positive control: the same plan at AFTER_R (``real_out``) is written, and records
        the state it was admitted under."""
        plan = _plan(real_out)
        assert plan["kind"] == drv.REAL and plan["lock_state"] == AFTER_R.as_record()

    @pytest.mark.parametrize("state", [DRAFT, AFTER_K], ids=["draft", "after-K"])
    @pytest.mark.parametrize("kind", ["--pilot", "--synthetic-stand-in"])
    def test_the_pilot_and_a_stand_in_never_read_the_lock_state(
        self, tmp_path: Path, state: Any, kind: str
    ) -> None:
        out = tmp_path / "out"
        registry, egghosts = _inputs(tmp_path)
        read: list[Any] = []

        def spy(*_a: Any, **_k: Any) -> Any:
            read.append(state)
            return state

        extra = [kind]
        if kind == "--synthetic-stand-in":
            extra += ["--c-phi", "0.5", "--exploratory-reason", "a test of the order's exemption"]
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            mp.setattr(drv, "read_lock_state", spy)
            assert _code([*_plan_args(out, registry, egghosts), *extra]) == 0
        assert read == [] and _plan(out)["lock_state"] is None

    @pytest.mark.parametrize("state", [DRAFT, AFTER_K], ids=["draft", "after-K"])
    def test_a_real_compose_outside_the_window_exits_3_before_any_read(
        self, real_out: Path, tmp_path: Path, state: Any
    ) -> None:
        out = tmp_path / "out"
        shutil.copytree(real_out, out)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            mp.setattr(drv, "read_lock_state", lambda *_a, **_k: state)
            mp.setattr(drv, "sizing_of", _reached)
            assert _code(["compose", "--out", str(out)]) == ORDER_REFUSED
        assert not (out / drv.RESULT_FILE).exists()


def _as_registered(mp: pytest.MonkeyPatch, out: Path, egghosts: str | None) -> None:
    """The small real run's echo as the registered construction: its span, its registry, its one
    sizing replicate a read; the auxiliary manifest pinning ``egghosts``; compose after R."""
    for key, value in (
        ("first", er.SMALL_FIRST.isoformat()),
        ("last", er.SMALL_LAST.isoformat()),
        ("registry_sha256", _plan(out)["registry_sha256"]),
        ("sizing_replicates", 1),
    ):
        mp.setitem(ec.REGISTERED_ECHO, key, value)
    e_calibration_records.lock_egghosts(mp, out.parent, egghosts)
    mp.setattr(drv, "read_lock_state", lambda *_a, **_k: AFTER_R)


def _egghosts_sha256(real_out: Path) -> str:
    """The sha256 of the egg-host file the real plan read (``_inputs``), from its bytes."""
    return hashlib.sha256((real_out.parent / "egghosts_locked.csv").read_bytes()).hexdigest()


class TestARealRunOutOfReach:
    """Q6's outcome through ``main``: a real run whose plant is out of reach in the bracket composes
    a verdict that reads and selects no E; K's writer refuses it as undecided, and picks none."""

    def test_its_verdict_reads_and_selects_no_e(self, real_out: Path, tmp_path: Path) -> None:
        out = tmp_path / "out"
        shutil.copytree(real_out, out)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_registered(mp, out, _egghosts_sha256(real_out))
            assert _code(["compose", "--out", str(out)]) == 0
            envelope = json.loads((out / drv.RESULT_FILE).read_text(encoding="utf-8"))
            result = envelope["result"]
            assert result["sizing"]["reachable"] is False
            assert len(result["sizing"]["path"]) == 1 and result["sizing"]["path"][0][0] == 4.0
            assert result["checks"] == [] and result["selection"] is None
            assert result["no_selection"] == ec.NO_SELECTION_OUT_OF_REACH
            assert result["lock_state"] == AFTER_R.as_record()
            assert ec.verdict_failures(envelope, c_phi=0.5) == []
            with pytest.raises(ec.EpochCountUndecidedError) as undecided:
                ec.selected_epoch_count(envelope, c_phi=0.5)
            assert undecided.value.cause == ec.NO_SELECTION_OUT_OF_REACH

    @pytest.mark.parametrize(
        "case", ["the manifest pins none", "another egg-host file", "400 sizing replicates"]
    )
    def test_a_real_compose_off_the_lock_or_the_sizing_count_writes_nothing(
        self, real_out: Path, tmp_path: Path, case: str
    ) -> None:
        """``compose`` reads a real verdict as K's writer does before writing it (2026-12-07): with
        the manifest pinning no egg-host file (``EggHostsNotLockedError``, a ``ValueError`` the
        driver refuses on), pinning another, or the registered 400 sizing replicates a read against
        the plan's one, it exits 1 and writes no verdict. Mirror:
        ``test_its_verdict_reads_and_selects_no_e``."""
        out = tmp_path / "out"
        shutil.copytree(real_out, out)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            pinned = {"the manifest pins none": None, "another egg-host file": "5" * 64}
            _as_registered(mp, out, pinned.get(case, _egghosts_sha256(real_out)))
            if case == "400 sizing replicates":
                mp.setitem(ec.REGISTERED_ECHO, "sizing_replicates", ec.SIZING_REPLICATES)
            assert _code(["compose", "--out", str(out)]) == REFUSED
        assert not (out / drv.RESULT_FILE).exists()

    @pytest.mark.parametrize(
        "case", ["the manifest pins none", "another egg-host file", "another sizing count"]
    )
    def test_a_real_plan_off_the_lock_or_the_sizing_count_is_refused_before_any_read(
        self, tmp_path: Path, case: str
    ) -> None:
        """What ``compose`` refuses of a real run (``test_a_real_compose_off_the_lock_or_the_
        sizing_count_writes_nothing``), ``plan`` refuses up front (2026-12-07): the manifest
        pinning no egg-host file, pinning another than the file's own sha256 (``"5" * 64``), or
        two sizing replicates a read against the registered echo's one. Each exits 1 through
        ``main`` and writes no plan, before the registry is loaded or §9.1's verdict read (each a
        stand-in that raises if reached), so a real run is not computed for days to be refused at
        compose. Mirror: ``test_the_mirror_a_real_plan_on_the_lock_and_the_count_is_written``."""
        out = tmp_path / "out"
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            args = _real_plan_args(tmp_path, out, mp)
            if case == "another sizing count":
                assert args[-2:] == ["--sizing-replicates", "1"]
                args = [*args[:-1], "2"]
            else:
                pinned = None if case == "the manifest pins none" else "5" * 64
                e_calibration_records.lock_egghosts(mp, tmp_path, pinned)
            mp.setattr(drv, "load_event_registry", _reached)
            mp.setattr(drv, "_selected_c", _reached)
            assert _code(args) == REFUSED
        assert not (out / drv.PLAN_FILE).exists()

    def test_the_manifest_pinning_none_is_refused_with_its_own_error(self, tmp_path: Path) -> None:
        """The typed error a caller branches on: ``plan`` raises ``EggHostsNotLockedError`` (the
        one ``compose`` raises) while the manifest pins nothing, and ``main`` refuses on it as on
        any ``ValueError``."""
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            args = _real_plan_args(tmp_path, tmp_path / "out", mp)
            e_calibration_records.lock_egghosts(mp, tmp_path, None)
            mp.setattr(drv, "load_event_registry", _reached)
            mp.setattr(drv, "_selected_c", _reached)
            with pytest.raises(ec.EggHostsNotLockedError):
                drv.cmd_plan(drv._parser().parse_args(args))
        assert not (tmp_path / "out" / drv.PLAN_FILE).exists()

    def test_the_mirror_a_real_plan_on_the_lock_and_the_count_is_written(
        self, real_out: Path
    ) -> None:
        """The same plan with the manifest pinning the file's own sha256 and the registered count
        (``real_out``): written, recording the locked file it read by that sha256 and the count."""
        plan = _plan(real_out)
        assert plan["egghosts"] == {
            "egghosts_locked": str(real_out.parent / "egghosts_locked.csv"),
            "sha256": _egghosts_sha256(real_out),
        }
        assert plan["sizing_replicates"] == 1

    def test_a_real_plan_outside_the_bracket_is_refused(self, tmp_path: Path) -> None:
        """The bracket the owner decided (Q6): a real plan asking another is refused at plan time,
        as K's writer would refuse its verdict."""
        out = tmp_path / "out"
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            args = _real_plan_args(tmp_path, out, mp)
            assert _code([*args, "--a-max", "8"]) == REFUSED
            assert _code([*args, "--sizing-steps", "4"]) == REFUSED
        assert not (out / drv.PLAN_FILE).exists()


# ------------------------------------------------------------------------ the sizing reach probe

#: The probe's replicates at the small main set: four, its shape's 400 cut down as the pilot's is.
PROBE_REPLICATES = 4
#: The probe's three reads: a_max, which decides, and the two beyond the bracket, which do not.
PROBE_READS = (4.0, 40.0, 400.0)
_SRC_AND_SCRIPTS = (_ROOT / "src", _ROOT / "scripts")
_SEED_FILES = ("e_calibration.py", "study1_e_calibration.py")
_MAPPING = _ROOT / "configs" / "device_family_mapping.yaml"
#: A stand-in egg-host snapshot: an empty ``<markers>`` table, which the real parser reads.
_SNAPSHOT_TEXT = "<markers></markers>\n"


def _probe_inputs(root: Path) -> tuple[Path, Path]:
    """The stand-in registry, and a stand-in egg-host snapshot in place of the pilot's."""
    registry, _ = _inputs(root)
    snapshot = root / "markers.xml"
    snapshot.write_text(_SNAPSHOT_TEXT, encoding="utf-8")
    return registry, snapshot


def _as_probe(mp: pytest.MonkeyPatch, registry: Path, snapshot: Path) -> None:
    """The probe's refusals met by stand-ins, as a real plan's are (:func:`_real_plan_args`): the
    small span as the main set, the stand-in registry's hash as the pinned snapshot's; its shape's
    400 replicates cut to :data:`PROBE_REPLICATES`, the rest of the shape the probe's; and the
    egg-host snapshot read under the real draft mapping with its pin moved to the stand-in's bytes
    (so the driver's sha check runs as written), its periods the small set's."""
    mp.setattr(drv, "REGISTRY_SNAPSHOT_SHA256", drv._sha256(registry))
    mp.setattr(drv, "MAIN_SET", (er.SMALL_FIRST, er.SMALL_LAST))
    mp.setattr(drv, "PROBE_SHAPE", {**drv.PROBE_SHAPE, "sizing_replicates": PROBE_REPLICATES})
    pinned = dataclasses.replace(
        eh.load_mapping(_MAPPING), snapshot_sha256=eh.snapshot_sha256(snapshot)
    )
    mp.setattr(eh, "load_mapping", lambda _path: pinned)
    mp.setattr(eh, "build_periods", lambda _rows, _mapping: _periods())


def _probe_args(out: Path, registry: Path, snapshot: Path, *extra: str) -> list[str]:
    return [
        "plan",
        "--registry",
        str(registry),
        "--snapshot",
        str(snapshot),
        "--out",
        str(out),
        "--sizing-probe",
        *extra,
    ]


def _event_window_plant(seconds: Any, magnitude: float) -> Any:
    """A strong plant for the positive control: each trial's variance ``1 + magnitude`` times in
    every registered event window of the small main set, and unchanged outside them."""
    s = np.ones(np.shape(seconds), dtype=np.float64)
    for w in ef.main_set_plan(er.small_registry()):
        start = int(w.t_start.timestamp())
        s[(seconds >= start) & (seconds < start + w.duration_seconds)] = 1.0 + magnitude
    return s


def _plant_beyond_the_bracket(seconds: Any, magnitude: float) -> Any:
    """The same plant above the bracket's a_max = 4 alone, and none at or below it."""
    if magnitude > ec.A_MAX:
        return _event_window_plant(seconds, magnitude)
    return np.ones(np.shape(seconds), dtype=np.float64)


def _run_probe(root: Path, mp: pytest.MonkeyPatch) -> Path:
    """The probe end to end through ``main``: plan, size until done, compose."""
    out = root / "out"
    registry, snapshot = _probe_inputs(root)
    _patch(mp)
    _as_probe(mp, registry, snapshot)
    assert drv.main(_probe_args(out, registry, snapshot)) == 0
    _until_done("size", out)
    assert drv.main(["compose", "--out", str(out)]) == 0
    return out


@pytest.fixture(scope="module")
def probe(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The probe at the small main set under the design note's own plant, the drift: no plant
    reaches here (the module docstring), so its read misses."""
    with pytest.MonkeyPatch.context() as mp:
        return _run_probe(tmp_path_factory.mktemp("e_sizing_probe"), mp)


def _probe_record(out: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((out / drv.PROBE_RESULT_FILE).read_text(encoding="utf-8"))
    return doc


def _read_at(out: Path, a: float) -> list[dict[str, Any]]:
    """The p records of the read at ``a``, in replicate order."""
    folder = out / "sizing" / f"a{a!r}"
    return [
        json.loads(path.read_text(encoding="utf-8"))["record"]
        for path in sorted(folder.glob("*.json"), key=lambda q: int(q.stem))
    ]


def _match_records(out: Path) -> list[dict[str, Any]]:
    return [
        json.loads(store.record_path(out, "sizing/match", r).read_text(encoding="utf-8"))["record"]
        for r in range(PROBE_REPLICATES)
    ]


def _cp_upper_at_zero(n: int) -> float:
    """Clopper–Pearson's 95% upper end at 0 of ``n``, in closed form: ``1 − 0.025^(1/n)``."""
    return float(1.0 - 0.025 ** (1.0 / n))


def _mean_scale(start: str, duration_seconds: int, a: float) -> float:
    """The oracle: a window's mean planted variance scale, ``drift_scale`` over its seconds."""
    first = int(datetime.fromisoformat(start).timestamp())
    seconds = np.arange(first, first + duration_seconds, dtype=np.int64)
    return float(np.mean(ec.drift_scale(seconds, a)))


def _scales(match: Mapping[str, Any], a: float) -> tuple[float, float]:
    """The oracle: a match's mean planted scale on its event windows and on its baseline windows,
    read from the record's own fields (not through the harness's reader)."""
    events = [
        _mean_scale(e["t_window"]["t_start"], e["t_window"]["duration_seconds"], a)
        for e in match["events"]
    ]
    baselines = [
        _mean_scale(b, m["duration_seconds"], a) for m in match["test_a"] for b in m["baselines"]
    ]
    return float(np.mean(events)), float(np.mean(baselines))


class TestTheSizingReachProbe:
    """§9.5's sizing reach probe (2026-12-07), through ``main``: the sizing's first read alone, at
    a = a_max = 4 on the real sizing's geometry, count and engine, B = 10,000, c = 0.5, its own
    seed, and beside it the owner's diagnostic reads at a = 40 and 400 on the same replicates,
    matches and seeds, which decide nothing. Oracles: the shape as the coordinator's brief fixes
    it; the share of recorded p below 0.05 counted from each read's records here, its interval in
    closed form at the two ends a count can reach (0 of n and n of n), and "reaches" as §9.5's
    target, 1/10 compared exactly; the engine spies (:class:`_EngineSpies`) and production's p
    rebuilt from the records (:func:`_production_sizing_p`); spies on the match and on the sizing
    p for the pairing; and the drift's mean planted scale over each window's seconds for the span
    positions and the first-order contrast. The positive control is a plant strong enough at this
    size, a variance raised in the registered windows themselves; the mirror is the drift, which
    no magnitude makes reach here; and a plant present only beyond the bracket separates the read
    that decides from the reads that do not."""

    def test_its_shape(self) -> None:
        assert drv.PROBE_SHAPE == {
            "epochs": [],
            "sets": 1,
            "redraws": 1,
            "sizing_replicates": 400,
            "sizing_steps": 1,
            "a_max": 4.0,
            "magnitude": None,
            "c_phi": 0.5,
            "diagnostic_magnitudes": [40.0, 400.0],
        }
        assert ec.PROBE_DIAGNOSTIC_MAGNITUDES == (40.0, 400.0)
        assert all(a > ec.A_MAX for a in ec.PROBE_DIAGNOSTIC_MAGNITUDES)
        assert drv.SIZING_ENGINE[drv.PROBE] == ec.SIZING_ENGINE_SUM
        assert drv.SEED[drv.PROBE] == ec.PROBE_SEED

    def test_its_seed_is_its_own(self) -> None:
        """Different from every other seed §9.5 draws from: the real run's and the pilot's, and no
        dated seed written anywhere else in ``src/`` or ``scripts/`` (the sizing-engine bench's
        2026120634 draws the same sizing streams)."""
        assert ec.PROBE_SEED not in {RNG_SEED, ec.MEASUREMENT_SEED}
        elsewhere = {
            int(found)
            for top in _SRC_AND_SCRIPTS
            for path in top.rglob("*.py")
            if path.name not in _SEED_FILES
            for found in re.findall(r"\b(20\d{8})\b", path.read_text(encoding="utf-8"))
        }
        assert 2026120634 in elsewhere  # the bench's sizing seed: the scan reads the files
        assert ec.PROBE_SEED not in elsewhere

    def test_the_plan_is_the_probe_s(self, probe: Path) -> None:
        plan = _plan(probe)
        assert (plan["kind"], plan["seed"]) == (drv.PROBE, ec.PROBE_SEED)
        assert plan["n_permutations"] == 10_000 and plan["c_phi"] == 0.5
        assert plan["sizing_engine"] == ec.SIZING_ENGINE_SUM
        assert (plan["a_max"], plan["sizing_steps"], plan["magnitude"]) == (4.0, 1, None)
        assert plan["diagnostic_magnitudes"] == [40.0, 400.0]
        assert plan["epochs"] == [] and plan["lock_state"] is None
        assert plan["exploratory_reason"] == drv.PROBE_REASON
        assert (plan["first"], plan["last"]) == (
            er.SMALL_FIRST.isoformat(),
            er.SMALL_LAST.isoformat(),
        )
        assert plan["events"] == len(ef.main_set_plan(er.small_registry()))
        source = plan["egghosts"]
        assert source["draft"] is True and "egghosts_locked" not in source
        assert source["egghosts_snapshot"].endswith("markers.xml")
        assert source["snapshot_sha256"] == hashlib.sha256(_SNAPSHOT_TEXT.encode()).hexdigest()
        assert source["mapping_sha256"] == hashlib.sha256(_MAPPING.read_bytes()).hexdigest()

    def test_it_reads_a_max_and_beyond_on_every_replicate_and_nothing_else(
        self, probe: Path
    ) -> None:
        """Three reads, at 4, 40 and 400, each on every replicate: no bisection, no placement, no
        check."""
        assert [p.name for p in sorted((probe / "sizing").glob("a*"))] == [
            "a4.0",
            "a40.0",
            "a400.0",
        ]
        for a in PROBE_READS:
            records = _read_at(probe, a)
            assert [r["replicate"] for r in records] == list(range(PROBE_REPLICATES))
            assert {r["magnitude"] for r in records} == {a}
            assert {r["seed"] for r in records} == {ec.PROBE_SEED}
        assert not (probe / "placements").exists() and not (probe / "checks").exists()

    def test_its_record_is_the_read_counted_from_the_records(self, probe: Path) -> None:
        envelope = _probe_record(probe)
        assert envelope["control_id"] == ec.SIZING_PROBE_ID
        result = envelope["result"]
        ps = [r["p"] for r in _read_at(probe, 4.0)]
        k, n = sum(p < 0.05 for p in ps), len(ps)
        assert (k, n) == (0, PROBE_REPLICATES)  # the drift does not reach at this size
        reach = result["reach"]
        assert reach["a"] == 4.0 and reach["target"] == "1/10"
        assert (reach["type_i"]["k"], reach["type_i"]["n"], reach["type_i"]["rate"]) == (k, n, 0.0)
        lo, hi = reach["type_i"]["interval"]
        assert lo == 0.0 and hi == pytest.approx(_cp_upper_at_zero(n), rel=1e-9)
        assert reach["reaches"] is False
        assert result["sizing"]["path"] == [[4.0, k, n]]
        beyond = result["diagnostic_beyond_bracket"]
        assert beyond["decides"] is False and beyond["a_max"] == 4.0
        assert [d["a"] for d in beyond["reads"]] == [40.0, 400.0]
        for d in beyond["reads"]:
            ps = [r["p"] for r in _read_at(probe, d["a"])]
            assert (d["type_i"]["k"], d["type_i"]["n"]) == (sum(p < 0.05 for p in ps), len(ps))
            assert set(d) == {"a", "type_i", "first_order_contrast"}
        assert (result["seed"], result["c_phi"], result["n_permutations"]) == (
            ec.PROBE_SEED,
            0.5,
            10_000,
        )
        assert result["config_echo"]["diagnostic_magnitudes"] == [40.0, 400.0]
        assert set(result["cost"]) == {
            "sizing_features",
            "sizing_matching",
            "sizing_test_a",
            "diagnostic_features",
            "diagnostic_test_a",
        }
        assert result["cost"]["sizing_matching"]["n"] == PROBE_REPLICATES
        assert result["cost"]["diagnostic_test_a"]["n"] == 2 * PROBE_REPLICATES
        assert not (probe / drv.RESULT_FILE).exists()  # never §9.5's verdict

    def test_its_span_positions_and_contrast_are_the_drift_s(self, probe: Path) -> None:
        """Each replicate's mean planted scale on its events and on its baselines, from the
        match's own fields and ``drift_scale`` over each window's seconds: at a = 1 they are the
        span positions plus one, and at each read's a their ratio less one is the contrast."""
        result = _probe_record(probe)["result"]
        matches = _match_records(probe)
        spans = result["span_positions"]["replicates"]
        assert [s["replicate"] for s in spans] == list(range(PROBE_REPLICATES))
        for s, match in zip(spans, matches, strict=True):
            e, b = _scales(match, 1.0)
            assert s["events"] == pytest.approx(e - 1.0, rel=1e-12)
            assert s["baselines"] == pytest.approx(b - 1.0, rel=1e-12)
            assert s["baselines_minus_events"] == pytest.approx(b - e, rel=1e-6, abs=1e-12)
        diffs = [s["baselines_minus_events"] for s in spans]
        summary = result["span_positions"]["baselines_minus_events"]
        assert (summary["least"], summary["greatest"]) == (min(diffs), max(diffs))
        reads = [result["reach"], *result["diagnostic_beyond_bracket"]["reads"]]
        assert [r["a"] for r in reads] == list(PROBE_READS)
        for read in reads:
            contrasts = [(lambda eb: eb[1] / eb[0] - 1.0)(_scales(m, read["a"])) for m in matches]
            got = read["first_order_contrast"]
            assert got["mean"] == pytest.approx(float(np.mean(contrasts)), rel=1e-6, abs=1e-12)
            assert got["least"] == pytest.approx(min(contrasts), rel=1e-6, abs=1e-12)
            assert got["greatest"] == pytest.approx(max(contrasts), rel=1e-6, abs=1e-12)

    def test_k_s_reader_refuses_it(self, probe: Path) -> None:
        """K's writer reads E from §9.5's verdict alone: the probe's record is refused as not one
        (a ``ValueError``), never read as an undecided calibration."""
        envelope = _probe_record(probe)
        assert ec.verdict_failures(envelope, c_phi=None) != []
        with pytest.raises(ValueError) as refused:
            ec.selected_epoch_count(envelope, c_phi=None)
        assert not isinstance(refused.value, ec.EpochCountUndecidedError)

    def test_each_replicate_is_matched_once_and_read_at_every_magnitude_on_it(
        self, tmp_path: Path
    ) -> None:
        """One ``size`` round reads all three magnitudes and leaves nothing owed. Each replicate's
        match is drawn once (a spy on ``sizing_match``: four calls, not twelve), and every
        magnitude reads that match at the replicate's one trial key and one permutation seed (a
        spy on the sizing p): the three reads are paired."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        matched: list[int] = []
        scored: list[tuple[int, float, tuple[int, int], int, str]] = []
        original_match, original_p = drv.sizing_match, ec.sizing_p

        def match_spy(*a: Any, **k: Any) -> Any:
            matched.append(int(k["replicate"]))
            return original_match(*a, **k)

        def p_spy(record: Mapping[str, Any], **k: Any) -> Any:
            archive = k["source"].__self__
            key = (int(archive.key[0]), int(archive.key[1]))
            contrast = json.dumps([record["events"], record["test_a"]], sort_keys=True)
            scored.append((int(record["replicate"]), archive.magnitude, key, k["seed"], contrast))
            return original_p(record, **k)

        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert drv.main(_probe_args(out, registry, snapshot)) == 0
            mp.setattr(drv, "sizing_match", match_spy)
            mp.setattr(ec, "sizing_p", p_spy)
            assert drv.main(["size", "--out", str(out)]) == 0
        assert sorted(matched) == list(range(PROBE_REPLICATES))
        stored = _match_records(out)
        for r in range(PROBE_REPLICATES):
            mine = [s for s in scored if s[0] == r]
            assert [s[1] for s in mine] == list(PROBE_READS)
            assert {s[2] for s in mine} == {ec.sizing_trial_key(ec.PROBE_SEED, r)}
            assert {s[3] for s in mine} == {ec.sizing_test_a_seed(ec.PROBE_SEED, r)}
            assert {s[4] for s in mine} == {
                json.dumps([stored[r]["events"], stored[r]["test_a"]], sort_keys=True)
            }
        for a in PROBE_READS:
            assert [r["p"] for r in _read_at(out, a)] != []

    def test_it_sizes_on_the_sum_engine_at_b_10000_and_its_seed(self, tmp_path: Path) -> None:
        """The spies see the sum engine at the probe's B and the sizing's permutation seed under
        the probe's seed, three times a replicate, and production's engine never; each read's
        recorded p is production's."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert drv.main(_probe_args(out, registry, snapshot)) == 0
            spies = _EngineSpies(mp)
            assert drv.main(["size", "--out", str(out)]) == 0
        assert sorted(spies.sums) == sorted(
            (10_000, ec.sizing_test_a_seed(ec.PROBE_SEED, r))
            for r in range(PROBE_REPLICATES)
            for _ in PROBE_READS
        )
        assert spies.production == []
        for a in PROBE_READS:
            record = _read_at(out, a)[0]
            assert record["p"] == _production_sizing_p(out, record)

    def test_the_positive_control_a_strong_plant_reaches(self, tmp_path: Path) -> None:
        """The probe's own a = 4 as a variance raised five-fold inside the registered windows: every
        p is below 0.05, so the read is n of n, its interval [0.025^(1/n), 1], and it reaches; the
        reads beyond, a stronger plant still, are n of n too."""
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(ec, "drift_scale", _event_window_plant)
            out = _run_probe(tmp_path, mp)
        ps = [r["p"] for r in _read_at(out, 4.0)]
        assert len(ps) == PROBE_REPLICATES and all(p < 0.05 for p in ps)
        result = _probe_record(out)["result"]
        reach = result["reach"]
        n = PROBE_REPLICATES
        assert (reach["type_i"]["k"], reach["type_i"]["n"]) == (n, n)
        lo, hi = reach["type_i"]["interval"]
        assert lo == pytest.approx(0.025 ** (1.0 / n), rel=1e-9) and hi == 1.0
        assert reach["reaches"] is True
        beyond = result["diagnostic_beyond_bracket"]["reads"]
        assert [(d["type_i"]["k"], d["type_i"]["n"]) for d in beyond] == [(n, n), (n, n)]

    def test_whether_it_reaches_is_read_at_a_max_alone(self, tmp_path: Path) -> None:
        """A plant present only beyond the bracket: the reads at 40 and 400 are n of n, and the
        read at 4, on the clean archive, misses; so the probe does not reach. Mirror: the positive
        control, the same plant at 4 too, reaches."""
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(ec, "drift_scale", _plant_beyond_the_bracket)
            out = _run_probe(tmp_path, mp)
        n = PROBE_REPLICATES
        assert sum(r["p"] < 0.05 for r in _read_at(out, 4.0)) == 0  # the premise
        for a in PROBE_READS[1:]:
            assert all(r["p"] < 0.05 for r in _read_at(out, a))
        result = _probe_record(out)["result"]
        assert result["reach"]["reaches"] is False
        assert (result["reach"]["type_i"]["k"], result["reach"]["type_i"]["n"]) == (0, n)
        assert result["sizing"]["path"] == [[4.0, 0, n]]
        assert result["sizing"]["reachable"] is False
        beyond = result["diagnostic_beyond_bracket"]
        assert beyond["decides"] is False
        assert [(d["type_i"]["k"], d["type_i"]["n"]) for d in beyond["reads"]] == [(n, n), (n, n)]

    def test_the_reads_beyond_the_bracket_decide_nothing(self, probe: Path, tmp_path: Path) -> None:
        """Every diagnostic p moved to the lattice's least, 1/10001: the reads beyond are n of n,
        and nothing outside them moves, the reach, the sizing and the record's every other field.
        They carry no ``reaches`` and ``decides`` stays false."""
        out = tmp_path / "out"
        shutil.copytree(probe, out)
        (out / drv.PROBE_RESULT_FILE).unlink()
        for a in PROBE_READS[1:]:
            for path in (out / "sizing" / f"a{a!r}").glob("*.json"):
                doc = json.loads(path.read_text(encoding="utf-8"))
                doc["record"]["p"] = 1 / 10_001
                path.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            assert drv.main(["compose", "--out", str(out)]) == 0
        before = _probe_record(probe)["result"]
        after = _probe_record(out)["result"]
        beyond = after.pop("diagnostic_beyond_bracket")
        before.pop("diagnostic_beyond_bracket")
        assert after == before
        n = PROBE_REPLICATES
        assert beyond["decides"] is False
        assert [(d["type_i"]["k"], d["type_i"]["n"]) for d in beyond["reads"]] == [(n, n), (n, n)]
        assert all("reaches" not in d for d in beyond["reads"])

    @pytest.mark.parametrize(
        ("k", "n", "reaches"),
        [(40, 400, True), (39, 400, False), (41, 400, True), (0, 400, False), (1, 10, True)],
    )
    def test_it_reaches_at_the_target_exactly(self, k: int, n: int, reaches: bool) -> None:
        """§9.5's target, Type-I 0.10, reached at a share of exactly 1/10 and missed one rejection
        under it, as the bisection reads its first magnitude (:func:`ec.sizing_state`)."""
        state = ec.SizingState(((4.0, k, n),), None, 4.0 if reaches else None, reaches)
        read = ec.sizing_reach(state)
        assert read["reaches"] is reaches
        assert (read["type_i"]["k"], read["type_i"]["n"]) == (k, n)

    def test_compose_before_the_read_writes_nothing(self, tmp_path: Path) -> None:
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert drv.main(_probe_args(out, registry, snapshot)) == 0
            assert drv.main(["compose", "--out", str(out)]) == REFUSED
        assert not (out / drv.PROBE_RESULT_FILE).exists()

    @pytest.mark.parametrize(
        ("folder", "change"),
        [
            (None, None),
            ("a4.0", "seed"),
            ("a400.0", "seed"),
            ("a40.0", "engine"),
            ("a400.0", "missing"),
        ],
        ids=[
            "mirror",
            "a_max_without_seed",
            "beyond_without_seed",
            "beyond_on_production",
            "beyond_short",
        ],
    )
    def test_compose_refuses_a_record_that_cannot_vouch(
        self, probe: Path, tmp_path: Path, folder: str | None, change: str | None
    ) -> None:
        """Every read's records are read as a calibration's sizing is: one without its seed or
        scored on another engine is refused, as is a read beyond the bracket short of a replicate,
        and nothing is written. Mirror: the same copy untouched composes."""
        out = tmp_path / "out"
        shutil.copytree(probe, out)
        (out / drv.PROBE_RESULT_FILE).unlink()
        if folder is not None:
            path = out / "sizing" / folder / "003.json"
            if change == "missing":
                path.unlink()
            else:
                doc = json.loads(path.read_text(encoding="utf-8"))
                if change == "seed":
                    doc["record"].pop("seed")
                else:
                    doc["record"]["engine"] = ec.SIZING_ENGINE_PRODUCTION
                path.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            rc = drv.main(["compose", "--out", str(out)])
        assert rc == (0 if folder is None else REFUSED)
        assert (out / drv.PROBE_RESULT_FILE).exists() is (folder is None)

    @pytest.mark.parametrize(
        "extra",
        [
            ["--epochs", "2"],
            ["--sets", "1"],
            ["--redraws", "1"],
            ["--sizing-replicates", "400"],
            ["--sizing-steps", "1"],
            ["--a-max", "4"],
            ["--magnitude", "1"],
            ["--c-phi", "0.5"],
            ["--replicates", "3"],
            ["--exploratory-reason", "x"],
            ["--central-plan", "x"],
            ["--event-set-verdict", "x"],
            ["--first", "2001-01-02"],
            ["--permutations", "39"],
        ],
        ids=lambda extra: extra[0],
    )
    def test_its_plan_refuses_what_its_shape_fixes(self, tmp_path: Path, extra: list[str]) -> None:
        """Each flag the probe's shape or geometry fixes is refused, at its own value too, and no
        plan is written. Mirror: ``test_the_plan_is_the_probe_s``, the bare plan written."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert drv.main(_probe_args(out, registry, snapshot, *extra)) == REFUSED
        assert not (out / drv.PLAN_FILE).exists()

    def test_its_plan_refuses_the_locked_egghost_file(self, tmp_path: Path) -> None:
        """The probe reads the egg-host snapshot the pilot read, never a locked file. Mirror:
        ``test_the_plan_is_the_probe_s``, the snapshot's plan written."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        _, egghosts = _inputs(tmp_path)
        args = _probe_args(out, registry, snapshot)
        args[args.index("--snapshot") : args.index("--snapshot") + 2] = [
            "--egghosts",
            str(egghosts),
        ]
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert drv.main(args) == REFUSED
        assert not (out / drv.PLAN_FILE).exists()

    def test_its_plan_refuses_a_snapshot_off_the_mapping_s_pin(self, tmp_path: Path) -> None:
        """A snapshot whose bytes are not the ones the mapping pins is refused, by the driver's own
        sha check. Mirror: ``test_the_plan_is_the_probe_s``, the pinned bytes planned."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            snapshot.write_text("<markers> </markers>\n", encoding="utf-8")
            assert drv.main(_probe_args(out, registry, snapshot)) == REFUSED
        assert not (out / drv.PLAN_FILE).exists()

    def test_its_plan_refuses_another_registry(self, tmp_path: Path) -> None:
        """Off the pinned snapshot's sha256 (here the real pin, which the stand-in is not)."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            mp.setattr(drv, "REGISTRY_SNAPSHOT_SHA256", REGISTRY_SNAPSHOT_SHA256)
            assert drv.main(_probe_args(out, registry, snapshot)) == REFUSED
        assert not (out / drv.PLAN_FILE).exists()

    @pytest.mark.parametrize("state", [DRAFT, AFTER_K], ids=["draft", "after-K"])
    def test_it_never_reads_the_lock_state(self, tmp_path: Path, state: Any) -> None:
        """A dated measurement before R, as the pilot is: its plan never reads the lock state."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        read: list[Any] = []

        def spy(*_a: Any, **_k: Any) -> Any:
            read.append(state)
            return state

        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            mp.setattr(drv, "read_lock_state", spy)
            assert _code(_probe_args(out, registry, snapshot)) == 0
        assert read == [] and _plan(out)["lock_state"] is None
