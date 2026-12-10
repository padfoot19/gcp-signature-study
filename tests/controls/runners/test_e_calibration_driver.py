"""§9.5's driver (``scripts/study1_e_calibration.py``) through its ``main``: the reach probe.

§9.5 is retired (amendment 2026-12-08, seventh entry). The driver keeps one step of it, the sizing
reach probe (``docs/phase6_diagnostics.md`` 2026-12-07, second entry); its pilot, its real run and
its stand-in, with their tests here, are removed and re-derived at ``f4801d6a``, where they were
built and tested. The probe runs end to end on a small main set: eight registered events in the
first half of 2001, seven eggs, one of which starts reporting on 1 April. Over the span's six
months the drift's variance ratio is at most 1.5 whatever a is, so no drift reaches here.

Oracles:

- **the probe's shape and seed**, as the coordinator's brief fixed them (2026-12-07), and its seed
  different from every other dated seed in ``src/`` and ``scripts/`` and from the pilot's
  2026120621 (the pilot's at ``f4801d6a``);
- **the sizing's engine** (Q12, the owner's decision of 2026-12-06): spies on both engines with the
  B and permutation seed they are given; each recorded p is production's
  (``run_test_a_on_features`` on the features rebuilt from the records);
- **the read counted from its records**, its interval in closed form at 0 of n and n of n, and
  "reaches" as §9.5's target, 1/10 compared exactly;
- **the drift's mean planted scale** over each window's seconds for the span positions and the
  first-order contrast;
- **the retirement** (amendment 2026-12-08, seventh entry): ``plan`` has no retired kind's flag
  (argparse's exit 2, nothing written), and ``size`` and ``compose`` refuse a plan of a retired
  kind, whatever engine it names or none, and a probe's plan naming another engine (exit 1,
  nothing written); mirror: the probe's own plan, sized and composed by the module's fixture.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import re
import shutil
import sys
from collections.abc import Mapping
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
from gcpsig.controls.runners.aggregator import KNOWN_CONTROL_IDS
from tests.controls import era_records as er

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_e_calibration.py"
HEAD = "c" * 40
PENDING, REFUSED, USAGE = 4, 1, 2
SPLIT = date(2001, 4, 1)
#: The pilot's seed (``MEASUREMENT_SEED`` at ``f4801d6a``), removed from the code with its kind.
PILOT_SEED = 2026120621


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


def _until_done(step: str, out: Path) -> None:
    for _ in range(10):
        rc = drv.main([step, "--out", str(out)])
        if rc == 0:
            return
        assert rc == PENDING, f"{step} exited {rc}"
    raise AssertionError(f"{step} never finished")


def _plan(out: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((out / drv.PLAN_FILE).read_text(encoding="utf-8"))
    return doc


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


def _code(argv: list[str]) -> int:
    """``main``'s status as the job reads it: a ``SystemExit`` (argparse's usage error) included."""
    try:
        return int(drv.main(argv))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else REFUSED


#: The probe's replicates at the small main set: four, its shape's 400 cut down.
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
    """The probe's refusals met by stand-ins: the small span as the main set, the stand-in
    registry's hash as the pinned snapshot's; its shape's 400 replicates cut to
    :data:`PROBE_REPLICATES`, the rest of the shape the probe's; and the egg-host snapshot read
    under the real draft mapping with its pin moved to the stand-in's bytes (so the driver's sha
    check runs as written), its periods the small set's."""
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
        """Different from every other seed §9.5 drew from: the retired real run's and the pilot's
        (2026120621, at ``f4801d6a``), and no dated seed written anywhere else in ``src/`` or
        ``scripts/`` (the sizing-engine bench's 2026120634 draws the same sizing streams)."""
        assert ec.PROBE_SEED not in {RNG_SEED, PILOT_SEED}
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
        # Its plan and its record, and no other file: never a calibration's verdict.
        assert sorted(q.name for q in probe.glob("*.json")) == sorted(
            [drv.PLAN_FILE, drv.PROBE_RESULT_FILE]
        )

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

    def test_nothing_at_lock_in_reads_it(self) -> None:
        """The gate knows neither the probe's id nor §9.5's (amendment 2026-12-08, seventh entry),
        so either record in a verdict directory is refused as any unknown id is
        (``test_aggregator.py``'s ``TestSection95IsRetired`` reads that through the gate)."""
        assert ec.SIZING_PROBE_ID not in KNOWN_CONTROL_IDS
        assert ec.E_CALIBRATION_ID not in KNOWN_CONTROL_IDS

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
        plan is written: since §9.5's retirement ``plan`` has none of them (argparse's usage
        error, exit 2). Mirror: ``test_the_plan_is_the_probe_s``, the bare plan written."""
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert _code(_probe_args(out, registry, snapshot, *extra)) == USAGE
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
            assert _code(args) == USAGE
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

    def test_it_never_reads_the_lock_state(self, probe: Path) -> None:
        """A dated measurement before R, as the pilot was: its plan records no lock state, and the
        driver no longer names the reader (the retired real run's, ``read_lock_state``)."""
        assert _plan(probe)["lock_state"] is None
        assert "read_lock_state" not in _SCRIPT.read_text(encoding="utf-8")


#: Each retired kind's plan as it was written before §9.5's retirement, with the engine it named
#: (Q12: the sum engine for a real run and a stand-in, production's for the pilot), and the same
#: kind with no engine recorded.
RETIRED_PLANS = [
    ("real", ec.SIZING_ENGINE_SUM),
    ("synthetic_stand_in", ec.SIZING_ENGINE_SUM),
    ("pilot", ec.SIZING_ENGINE_PRODUCTION),
    ("real", None),
    ("pilot", None),
]


def _rewritten(probe: Path, out: Path, *, with_records: bool, **change: Any) -> None:
    """A copy of the probe's run under ``out``, its plan rewritten (``None`` drops a field)."""
    if with_records:
        shutil.copytree(probe, out)
        (out / drv.PROBE_RESULT_FILE).unlink()
    else:
        out.mkdir(parents=True)
        shutil.copy(probe / drv.PLAN_FILE, out / drv.PLAN_FILE)
    plan = _plan(out)
    for field, value in change.items():
        if value is None:
            plan.pop(field, None)
        else:
            plan[field] = value
    (out / drv.PLAN_FILE).write_text(json.dumps(plan), encoding="utf-8")


class TestSection95IsRetired:
    """§9.5's real run, pilot and stand-in are retired (amendment 2026-12-08, seventh entry), so the
    driver plans none of them and resumes none: ``plan`` has no flag for a retired kind, and
    ``size`` and ``compose`` refuse a plan of one, written before the retirement, through
    :func:`study1_e_calibration.sizing_engine`, exit 1 and nothing written. Mirror: the probe's own
    plan, sized and composed by the module fixture (``probe``), and its untouched copy composed
    (``test_compose_refuses_a_record_that_cannot_vouch[mirror]``)."""

    def test_the_retired_kinds_are_the_ones_its_plans_named(self) -> None:
        assert drv.RETIRED_KINDS == ("real", "pilot", "synthetic_stand_in")
        assert drv.PROBE not in drv.RETIRED_KINDS
        assert drv.SIZING_ENGINE == {drv.PROBE: ec.SIZING_ENGINE_SUM}

    @pytest.mark.parametrize("flag", ["--real", "--pilot", "--synthetic-stand-in"])
    def test_plan_has_no_retired_kind(self, tmp_path: Path, flag: str) -> None:
        out = tmp_path / "out"
        registry, snapshot = _probe_inputs(tmp_path)
        args = _probe_args(out, registry, snapshot)
        args[args.index("--sizing-probe")] = flag
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            _as_probe(mp, registry, snapshot)
            assert _code(args) == USAGE
            assert _code([*args, "--sizing-probe"]) == USAGE
        assert not out.exists()

    @pytest.mark.parametrize(("kind", "engine"), RETIRED_PLANS)
    def test_size_refuses_a_retired_kind_s_plan(
        self, probe: Path, tmp_path: Path, kind: str, engine: str | None
    ) -> None:
        out = tmp_path / "out"
        _rewritten(probe, out, with_records=False, kind=kind, sizing_engine=engine)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            assert drv.main(["size", "--out", str(out)]) == REFUSED
        assert sorted(q.name for q in out.iterdir()) == [drv.PLAN_FILE]

    @pytest.mark.parametrize(("kind", "engine"), RETIRED_PLANS)
    def test_compose_refuses_a_retired_kind_s_plan(
        self, probe: Path, tmp_path: Path, kind: str, engine: str | None
    ) -> None:
        out = tmp_path / "out"
        _rewritten(probe, out, with_records=True, kind=kind, sizing_engine=engine)
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            assert drv.main(["compose", "--out", str(out)]) == REFUSED
        assert not (out / drv.PROBE_RESULT_FILE).exists()

    @pytest.mark.parametrize("step", ["size", "compose"])
    def test_a_probe_s_plan_naming_another_engine_is_refused(
        self, probe: Path, tmp_path: Path, step: str
    ) -> None:
        out = tmp_path / "out"
        _rewritten(
            probe,
            out,
            with_records=step == "compose",
            sizing_engine=ec.SIZING_ENGINE_PRODUCTION,
        )
        with pytest.MonkeyPatch.context() as mp:
            _patch(mp)
            assert drv.main([step, "--out", str(out)]) == REFUSED
        assert not (out / drv.PROBE_RESULT_FILE).exists()
        if step == "size":
            assert not (out / "sizing").exists()
