"""``scripts/study1_generator_routing.py`` and its lock-in job (``s1-generator-routing-at-zones``).

What is checked here is the run's plumbing, not the routing (``test_generator_routing.py``):

- **c is the event-set verdict's.** Oracle: the ``selected_c`` written into a stand-in verdict; the
  record ``task`` writes must carry it, and a verdict of another control, or one without a
  selection, must write nothing.
- **compose reads one run, the lock-in run's.** Records of two commits, two values of c across the
  generator arms, or a record the record audit fails, are refused before routing, and so is any
  record drawn at a measurement seed; the null arm at its own c = 1 beside the generators is one
  run.
- **The pre-R pilot's measurement mode** (design notes 2026-12-05, sixth entry): the seed written
  out by hand reaches the arms through ``main``; any other is refused; the lock-in task's spec and
  record are what they were; ``audit`` reads cost and no p.
- **The job** (``scripts/hpc/lockin/study1_generator_routing.pbs``) at a stand-in R: an interpreter
  that records each call it gets is the oracle for what the job runs, and for what it refuses to.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.runners.event_set_calibration import CONTROL_ID
from gcpsig.paths.polynomial_feature import POLYNOMIAL_FEATURE_DIGEST
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_generator_routing.py"
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_generator_routing.pbs"
SELECTED_C = 1.5


def _driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_generator_routing", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _verdict(path: Path, *, control_id: str = CONTROL_ID, result: Any = None) -> Path:
    body = {"selection": {"selected_c": SELECTED_C}} if result is None else result
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "control_id": control_id,
                "timestamp": "2026-12-05T00:00:00+00:00",
                "git_commit": "0" * 40,
                "notes": "",
                "result": body,
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def drawn() -> list[Any]:
    """The specs the stubbed replicate was given, in order."""
    return []


@pytest.fixture
def driver(monkeypatch: pytest.MonkeyPatch, drawn: list[Any]) -> ModuleType:
    """The driver with the replicate stubbed to echo its spec's c, and the code-state reads off."""
    module = _driver()

    def replicate(
        spec: Any, *, label: str, timings: dict[str, float] | None = None
    ) -> dict[str, Any]:
        drawn.append(spec)
        if timings is not None:
            timings["draws"] = 0.25
        return {"arm": label, "replicate": spec.replicate, "c_phi": spec.c_phi}

    monkeypatch.setattr(module.gr, "routing_replicate", replicate)
    monkeypatch.setattr(module, "start_state", lambda driver: "a" * 40)
    monkeypatch.setattr(module, "unmoved", lambda commit, driver: None)
    return module


class TestTheSelectedC:
    def test_a_task_runs_at_the_verdict_s_c(self, driver: ModuleType, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path / "event_set.json")
        out = tmp_path / "records"
        argv = ["task", "--index", "900", "--event-set-verdict", str(verdict), "--out", str(out)]
        assert driver.main(argv) == 0
        (record,) = out.glob("routing_*.json")
        doc = json.loads(record.read_text(encoding="utf-8"))
        assert doc["record"]["c_phi"] == SELECTED_C
        assert doc["record"]["arm"] == "ii"  # task 900: the null arm's 800, then (ii)'s

    @pytest.mark.parametrize(
        ("control_id", "result"),
        [
            ("§6.8.2 (shuffled-event)", None),
            (CONTROL_ID, {"selection": {}}),
            (CONTROL_ID, {"rows": []}),
        ],
    )
    def test_another_verdict_writes_nothing(
        self, driver: ModuleType, tmp_path: Path, control_id: str, result: Any
    ) -> None:
        verdict = _verdict(tmp_path / "v.json", control_id=control_id, result=result)
        out = tmp_path / "records"
        argv = ["task", "--index", "0", "--event-set-verdict", str(verdict), "--out", str(out)]
        with pytest.raises(SystemExit) as refused:
            driver.main(argv)
        assert refused.value.code not in (0, None)
        assert not out.exists()

    def test_a_task_needs_a_c(self, driver: ModuleType, tmp_path: Path) -> None:
        with pytest.raises(SystemExit) as refused:
            driver.main(["task", "--index", "0", "--out", str(tmp_path / "r")])
        assert refused.value.code == 2  # argparse: one of the two is required

    def test_the_plan_reads_the_verdict_too(
        self, driver: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        seen: list[float] = []
        real = driver.gr.arm_specs

        def arm_specs(label: str, **kw: Any) -> Any:
            seen.append(kw["c_phi"])
            return real(label, **kw)

        driver.gr.arm_specs = arm_specs
        try:
            verdict = _verdict(tmp_path / "v.json")
            assert driver.main(["plan", "--event-set-verdict", str(verdict)]) == 0
        finally:
            driver.gr.arm_specs = real
        assert set(seen) == {SELECTED_C}
        assert capsys.readouterr().out.splitlines()[-1] == "3400 tasks"


#: The two master seeds, written out by hand: the pilot's, and RNG_SEED's (gcpsig.config).
PILOT_SEED = 2026120503
LOCK_IN_SEED = 20_260_506
COMMIT = "a" * 40
#: The form a lock-in record states and the map's digest (amendment 2026-12-10, sixth entry),
#: typed from the amendment; the digest is the map's identity, pinned by
#: tests/paths/test_polynomial_feature.py.
POLYNOMIAL: dict[str, Any] = {
    "feature_form": "polynomial",
    "feature_digest": POLYNOMIAL_FEATURE_DIGEST,
}


def _null_record(replicate: int) -> dict[str, Any]:
    """A null record as the producer writes it: ρ = 0, c = 1, five outer-fold AUCs."""
    aucs = [0.45, 0.5, 0.55, 0.5, 0.5] if replicate % 2 else [0.5, 0.52, 0.48, 0.5, 0.5]
    return {
        "arm": "null",
        "replicate": replicate,
        "rho": 0.0,
        "c_phi": 1.0,
        "test_c_fold_aucs": aucs,
        **POLYNOMIAL,
    }


def _generator_record(replicate: int, *, arm: str = "ii", c: float = 0.5) -> dict[str, Any]:
    """A generator record every test rejects cleanly, the locus run, as the producer writes it."""
    return {
        "arm": arm,
        "replicate": replicate,
        "rho": 4e-4,
        "c_phi": c,
        "test_c_fold_aucs": [0.62, 0.60, 0.61, 0.63, 0.59],
        "test_a_p": 1e-4,
        "test_a_mmd": 1e-3,
        "level_mmds": [1e-4] * 5,
        "test_b_p_unadjusted": [0.5, 1e-4, 0.5, 0.5, 0.5],
        "test_b_p_fwer": [0.6, 2e-4, 0.6, 0.6, 0.6],
        "effect_interval": [5e-4, 2e-3],
        "p5_joint_p": 1e-4,
        "p5_joint_mmd": 5e-3,
        "p5_summary_ps": [0.5, 0.5, 0.5],
        "p5_interval": [1e-3, 9e-3],
        "locus": "correlation",
        **POLYNOMIAL,
    }


def _provenance(commit: str = COMMIT, wall_s: float = 300.0) -> dict[str, Any]:
    return {
        "git_head": commit,
        "host": "cn-001",
        "started": "2026-12-05T00:00:00+00:00",
        "wall_s": wall_s,
        "workers": 1,
        "peak_rss_self_gb": 1.1,
        "peak_rss_worker_gb": 0.0,
        "cpu_s": wall_s - 1.0,
        "piece_wall_s": {"draws": 60.0, "test_c": 150.0},
    }


def _write(
    records: Path,
    record: dict[str, Any],
    *,
    commit: str = COMMIT,
    seed: int | None = None,
    wall_s: float = 300.0,
    stated_form: bool = False,
) -> None:
    records.mkdir(exist_ok=True)
    if seed is not None:
        # A pilot's records were written before amendment 2026-12-10 (sixth entry) and state no
        # feature form, as its real records on Vanda do, unless ``stated_form``.
        if not stated_form:
            record = {k: v for k, v in record.items() if k not in POLYNOMIAL}
        record = {**record, "measurement_seed": seed}
    name = f"routing_{record['arm']}_{record['replicate']:04d}.json"
    doc = {"record": record, "provenance": _provenance(commit, wall_s)}
    (records / name).write_text(json.dumps(doc), encoding="utf-8")


def _one_run(tmp_path: Path, *, seed: int | None = None) -> Path:
    """Two null and two (ii) records of one run, at one commit and one seed."""
    records = tmp_path / "records"
    for r in (0, 1):
        _write(records, _null_record(r), seed=seed, wall_s=100.0 + r)
        _write(records, _generator_record(r), seed=seed, wall_s=300.0 + r)
    return records


def _zones(tmp_path: Path) -> Path:
    zones = tmp_path / "zones.json"
    zones.write_text(
        json.dumps({"effect_threshold": 1e-4, "auc_floor": 0.55, "phase5_floor": None})
    )
    return zones


def _compose(driver: ModuleType, records: Path, tmp_path: Path) -> tuple[int | str | None, Path]:
    """Run ``compose``; return its exit code (0 when it returns) and where it writes."""
    out = tmp_path / "routing.json"
    argv = [
        "compose",
        "--records",
        str(records),
        "--zones",
        str(_zones(tmp_path)),
        "--out",
        str(out),
    ]
    try:
        return driver.main(argv), out
    except SystemExit as refused:
        return refused.code, out


class TestCompose:
    """Oracle: the producer's record shapes (``generator_routing.record_failures`` passes each
    helper's record, checked below) and the run the lock-in routing reads, one commit, one c across
    the generator arms, the null arm at its own c = 1, and ``RNG_SEED``."""

    def test_the_helpers_records_are_well_formed(self, driver: ModuleType) -> None:
        assert driver.gr.record_failures(_null_record(0)) == []
        assert driver.gr.record_failures(_generator_record(0)) == []

    def test_records_of_one_run_compose(self, driver: ModuleType, tmp_path: Path) -> None:
        """The null arm at c = 1 beside the generators at c = 0.5 is one run. Until 2026-12-05 the c
        check read the null records too and refused it, as it would every lock-in run at c != 1."""
        code, out = _compose(driver, _one_run(tmp_path), tmp_path)
        assert code == 0
        doc = json.loads(out.read_text())
        assert doc["n_null"] == 2 and set(doc["arms"]) == {"ii"}
        assert doc["arms"]["ii"]["n"] == 2

    @pytest.mark.parametrize("fault", ["two values of c", "two commits"])
    def test_records_of_two_runs_are_refused(
        self, driver: ModuleType, tmp_path: Path, fault: str
    ) -> None:
        records = _one_run(tmp_path)
        if fault == "two values of c":
            _write(records, _generator_record(1, c=1.0))
        else:
            _write(records, _generator_record(1), commit="b" * 40)
        code, out = _compose(driver, records, tmp_path)
        assert code not in (0, None)
        assert not out.exists()

    @pytest.mark.parametrize("where", ["alone", "among the lock-in run's"])
    def test_a_measurement_record_is_refused(
        self, driver: ModuleType, tmp_path: Path, where: str
    ) -> None:
        """A pilot's records never enter the lock-in routing: alone, or one of them mixed in."""
        if where == "alone":
            records = _one_run(tmp_path, seed=PILOT_SEED)
        else:
            records = _one_run(tmp_path)
            _write(records, _generator_record(1), seed=PILOT_SEED)
        code, out = _compose(driver, records, tmp_path)
        assert code not in (0, None)
        assert not out.exists()

    def test_a_pilots_records_alone_raise_on_their_seed(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        """The run audit passes a pilot's records (one run, one seed); the lock-in rule refuses
        them. Oracle: the audit's verdict on the same records, read first."""
        records = _one_run(tmp_path, seed=PILOT_SEED)
        assert driver.run_failures(driver.read_records(records)) == []
        with pytest.raises(ValueError):
            driver.compose(records, _zones(tmp_path))

    @pytest.mark.parametrize(
        ("arm", "change"),
        [
            ("ii", {"feature_form": None, "feature_digest": None}),
            ("null", {"feature_form": None, "feature_digest": None}),
            ("ii", {"feature_digest": "0" * 64}),
            ("null", {"feature_form": "iisignature"}),
            ("ii", {"feature_form": "iisignature", "feature_digest": None}),
        ],
    )
    def test_a_lock_in_record_off_the_controls_form_is_refused(
        self, driver: ModuleType, tmp_path: Path, arm: str, change: dict[str, Any]
    ) -> None:
        """Amendment 2026-12-10, sixth entry: the routing reads the controls' own draws and Test A's
        p, so its records are in the controls' form, the polynomial one, and state it with the map's
        digest. A record stating none (as before the amendment; ``None`` drops the key), another
        digest, a form whose digest it does not carry, or every field of the other form is refused
        by ``compose``, beside records of one run that compose (above). Oracle: the amendment's
        text."""
        records = _one_run(tmp_path)
        base = _null_record(1) if arm == "null" else _generator_record(1)
        record = {k: v for k, v in {**base, **change}.items() if v is not None}
        _write(records, record)
        code, out = _compose(driver, records, tmp_path)
        assert code not in (0, None)
        assert not out.exists()

    def test_a_whole_run_in_the_other_form_is_refused(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        """Every record well formed in iisignature, one run at one commit, seed and form: the run
        audit passes it, and ``compose`` refuses it, since the controls compute in the polynomial
        form (amendment 2026-12-10, sixth entry). Oracle: the audit's verdict on the same records,
        read first, and the amendment's text."""
        records = tmp_path / "records"
        other = {"feature_form": "iisignature", "feature_digest": None}
        for r in (0, 1):
            _write(records, {**_null_record(r), **other})
            _write(records, {**_generator_record(r), **other})
        assert driver.run_failures(driver.read_records(records)) == []
        code, out = _compose(driver, records, tmp_path)
        assert code not in (0, None)
        assert not out.exists()

    def test_a_record_the_audit_fails_is_refused(self, driver: ModuleType, tmp_path: Path) -> None:
        """A locus present at Test A's p = 0.3, which the routing would read past without a word."""
        records = _one_run(tmp_path)
        _write(records, {**_generator_record(1), "test_a_p": 0.3})
        code, out = _compose(driver, records, tmp_path)
        assert code not in (0, None)
        assert not out.exists()


# ------------------------------------------------------------- the pre-R pilot's measurement mode


class TestTheMeasurementMode:
    """``--measurement-seed`` through the driver's own ``main``, the replicate stubbed. Oracle: the
    seed written out by hand, which the spec handed to the replicate must carry, and the lock-in
    task's spec built independently at ``RNG_SEED``'s value."""

    def _task(self, tmp_path: Path, index: int, *seed: str) -> list[str]:
        out = str(tmp_path / "records")
        return ["task", "--index", str(index), "--c-phi", "0.5", *seed, "--out", out]

    def test_a_task_draws_at_the_pilots_seed_and_records_it(
        self, driver: ModuleType, drawn: list[Any], tmp_path: Path
    ) -> None:
        argv = self._task(tmp_path, 800, "--measurement-seed", str(PILOT_SEED))
        assert driver.main(argv) == 0
        (spec,) = drawn
        assert spec.master_seed == PILOT_SEED
        doc = json.loads((tmp_path / "records" / "routing_ii_0000.json").read_text())
        assert doc["record"] == {
            "arm": "ii",
            "replicate": 0,
            "c_phi": 0.5,
            "measurement_seed": PILOT_SEED,
        }
        assert doc["provenance"]["piece_wall_s"] == {"draws": 0.25}
        assert doc["provenance"]["cpu_s"] >= 0.0

    def test_the_lock_in_task_draws_and_records_as_before(
        self, driver: ModuleType, drawn: list[Any], tmp_path: Path
    ) -> None:
        """Without the option: the spec at ``RNG_SEED``, and the record the replicate returned,
        byte for byte, with no seed in it."""
        assert driver.main(self._task(tmp_path, 900)) == 0
        (spec,) = drawn
        assert spec.master_seed == LOCK_IN_SEED
        assert (
            spec == driver.gr.arm_specs("ii", c_phi=0.5, seed=LOCK_IN_SEED, n_replicates=101)[100]
        )
        text = (tmp_path / "records" / "routing_ii_0100.json").read_text()
        doc = json.loads(text)
        assert set(doc) == {"record", "provenance"}
        record = json.dumps({"arm": "ii", "replicate": 100, "c_phi": 0.5})
        assert text.startswith('{"record": ' + record + ', "provenance": ')

    def test_the_plan_draws_at_the_pilots_seed(
        self, driver: ModuleType, capsys: pytest.CaptureFixture[str]
    ) -> None:
        seen: list[Any] = []
        real = driver.gr.arm_specs

        def arm_specs(label: str, **kw: Any) -> Any:
            seen.append(kw.get("seed"))
            return real(label, **kw)

        driver.gr.arm_specs = arm_specs
        try:
            assert driver.main(["plan", "--measurement-seed", str(PILOT_SEED)]) == 0
            assert driver.main(["plan"]) == 0
        finally:
            driver.gr.arm_specs = real
        assert seen == [PILOT_SEED] * 4 + [None] * 4
        assert capsys.readouterr().out.splitlines()[-1] == "3400 tasks"

    @pytest.mark.parametrize("step", ["plan", "task"])
    @pytest.mark.parametrize("seed", [LOCK_IN_SEED, 2026120502, 0])
    def test_another_seed_draws_nothing(
        self, driver: ModuleType, drawn: list[Any], tmp_path: Path, step: str, seed: int
    ) -> None:
        """The seed is the one fixed in code before any replicate; ``RNG_SEED`` is not a
        measurement's."""
        called: list[str] = []
        real = driver.gr.arm_specs

        def arm_specs(label: str, **kw: Any) -> Any:
            called.append(label)
            return real(label, **kw)

        driver.gr.arm_specs = arm_specs
        argv = (
            ["plan", "--measurement-seed", str(seed)]
            if step == "plan"
            else self._task(tmp_path, 800, "--measurement-seed", str(seed))
        )
        try:
            with pytest.raises(SystemExit) as refused:
                driver.main(argv)
        finally:
            driver.gr.arm_specs = real
        assert refused.value.code not in (0, None)
        assert called == [] and drawn == []
        assert not (tmp_path / "records").exists()

    @pytest.mark.parametrize(
        ("held", "seed"), [(None, PILOT_SEED), (PILOT_SEED, None)], ids=["lock-in", "pilot"]
    )
    def test_a_task_held_at_another_seed_is_refused_not_skipped(
        self,
        driver: ModuleType,
        drawn: list[Any],
        tmp_path: Path,
        held: int | None,
        seed: int | None,
    ) -> None:
        """A lock-in record in a pilot's directory is not the pilot's task done, nor the reverse."""
        records = tmp_path / "records"
        _write(records, _generator_record(0), seed=held)
        before = (records / "routing_ii_0000.json").read_bytes()
        option = [] if seed is None else ["--measurement-seed", str(seed)]
        with pytest.raises(SystemExit) as refused:
            driver.main(self._task(tmp_path, 800, *option))
        assert refused.value.code not in (0, None)
        assert drawn == []
        assert (records / "routing_ii_0000.json").read_bytes() == before

    @pytest.mark.parametrize("seed", [None, PILOT_SEED], ids=["lock-in", "pilot"])
    def test_a_task_held_at_its_own_seed_is_skipped(
        self, driver: ModuleType, drawn: list[Any], tmp_path: Path, seed: int | None
    ) -> None:
        """The control for the refusal above."""
        _write(tmp_path / "records", _generator_record(0), seed=seed)
        option = [] if seed is None else ["--measurement-seed", str(seed)]
        assert driver.main(self._task(tmp_path, 800, *option)) == 0
        assert drawn == []

    def test_an_unreadable_held_task_is_refused(
        self, driver: ModuleType, drawn: list[Any], tmp_path: Path
    ) -> None:
        records = tmp_path / "records"
        records.mkdir()
        (records / "routing_ii_0000.json").write_text("{not json")
        with pytest.raises(SystemExit) as refused:
            driver.main(self._task(tmp_path, 800))
        assert refused.value.code not in (0, None)
        assert drawn == []


def _keys(node: Any) -> set[str]:
    """Every key anywhere in a JSON tree."""
    if isinstance(node, dict):
        return set(node).union(*(_keys(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(_keys(v) for v in node))
    return set()


class TestTheAudit:
    """The pilot's reading: the record audit's failures and each arm's cost. Oracle: the planted
    provenance, and the design note's rule that no p, effect, interval or routing count is read."""

    def _audit(self, driver: ModuleType, records: Path, tmp_path: Path) -> tuple[int, Any]:
        out = tmp_path / "pilot_audit.json"
        code = driver.main(["audit", "--records", str(records), "--out", str(out)])
        return code, json.loads(out.read_text())

    def test_the_audit_reads_the_cost_and_no_p(self, driver: ModuleType, tmp_path: Path) -> None:
        code, doc = self._audit(driver, _one_run(tmp_path, seed=PILOT_SEED), tmp_path)
        assert code == 0
        assert doc["kind"] == driver.AUDIT_KIND
        assert doc["record_failures"] == []
        assert doc["records"] == 4 and doc["seeds"] == [PILOT_SEED] and doc["commits"] == [COMMIT]
        assert set(doc["arms"]) == {"null", "ii"}
        ii = doc["arms"]["ii"]
        assert ii["replicates"] == [0, 1]
        assert ii["cost"]["tasks"] == 2
        assert ii["cost"]["wall_s"] == {"min": 300.0, "median": 300.5, "max": 301.0}
        assert ii["cpu_s"] == {"n": 2, "min": 299.0, "median": 299.5, "max": 300.0}
        assert ii["piece_wall_s"]["test_c"] == {"n": 2, "min": 150.0, "median": 150.0, "max": 150.0}
        read = driver.gr.GENERATOR_RECORD_KEYS - {"arm", "replicate"}
        assert _keys(doc).isdisjoint(read)

    def test_the_audit_names_two_seeds(self, driver: ModuleType, tmp_path: Path) -> None:
        """Every record well formed, one commit and one form: the mix of seeds alone is the
        failure. The pilot's record states the lock-in records' form here, so that the form is not
        a second failure (the test below)."""
        records = _one_run(tmp_path)
        _write(records, _generator_record(1, arm="v"), seed=PILOT_SEED, stated_form=True)
        code, doc = self._audit(driver, records, tmp_path)
        assert code == 1
        assert len(doc["record_failures"]) == 1
        assert sorted(doc["seeds"], key=str) == [PILOT_SEED, "RNG_SEED"]

    def test_the_audit_names_two_feature_forms(self, driver: ModuleType, tmp_path: Path) -> None:
        """Amendment 2026-12-10, sixth entry: one run computes its features in one form. Every
        record well formed (an iisignature record's digest is ``None``), one commit and one seed:
        the mix of forms alone is the failure, through the audit's entry point."""
        records = _one_run(tmp_path)
        iisignature = {
            **_generator_record(1, arm="v"),
            "feature_form": "iisignature",
            "feature_digest": None,
        }
        assert driver.gr.record_failures(iisignature) == []
        _write(records, iisignature)
        code, doc = self._audit(driver, records, tmp_path)
        assert code == 1
        assert len(doc["record_failures"]) == 1
        assert doc["seeds"] == ["RNG_SEED"] and doc["commits"] == [COMMIT]

    def test_the_audit_names_a_malformed_record(self, driver: ModuleType, tmp_path: Path) -> None:
        records = _one_run(tmp_path, seed=PILOT_SEED)
        _write(records, {**_generator_record(1), "p5_interval": [None, None]}, seed=PILOT_SEED)
        code, doc = self._audit(driver, records, tmp_path)
        assert code == 1 and len(doc["record_failures"]) == 1

    def test_the_audit_is_written_once(self, driver: ModuleType, tmp_path: Path) -> None:
        records = _one_run(tmp_path, seed=PILOT_SEED)
        self._audit(driver, records, tmp_path)
        out = tmp_path / "pilot_audit.json"
        before = out.read_bytes()
        with pytest.raises(SystemExit) as refused:
            driver.main(["audit", "--records", str(records), "--out", str(out)])
        assert refused.value.code not in (0, None)
        assert out.read_bytes() == before


# ------------------------------------------------------------------------------------ the job file


def _job_code() -> str:
    return "\n".join(
        line for line in _JOB.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    )


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding the driver's path, ``PRECOMMIT_SHA`` set to
    its commit, and an interpreter that records each script call (one line a call) and answers
    ``plan`` with the plan's last line."""

    job: Path
    calls: Path
    tmp: Path
    repo: Path

    def env(self, **extra: str) -> dict[str, str]:
        return {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "REPO": str(self.repo),
            "OUTDIR": str(self.tmp / "out"),
            "CAL_VENV": str(self.tmp / "venv"),
            "WORKERS": "4",
            **extra,
        }

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        done = subprocess.run(
            ["bash", str(self.job)],
            env=self.env(**env),
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        text = self.calls.read_text() if self.calls.exists() else ""
        return done.returncode, [line.split(" ") for line in text.splitlines() if line]


def _git(repo: Path, tmp: Path, *args: str) -> str:
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp), "GIT_CONFIG_NOSYSTEM": "1"}
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    return subprocess.run(
        [*git, *args], env=env, check=True, capture_output=True, text=True, timeout=60
    ).stdout.strip()


@pytest.fixture
def pinned(tmp_path: Path) -> Iterator[PinnedJob]:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_generator_routing.py").write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job = tmp_path / "job.pbs"
    job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$*\" >> {calls}\n"
        # The plan's last line, unless PLAN_ANSWER replaces the whole answer.
        'if [ "$2" = "plan" ]; then printf "${PLAN_ANSWER-null 800\\n3400 tasks\\n}"; fi\n'
    )
    (venv / "python").chmod(0o755)
    (tmp_path / "event_set.json").write_text("{}")
    yield PinnedJob(job=job, calls=calls, tmp=tmp_path, repo=repo)


def _tasks(calls: list[list[str]]) -> list[list[str]]:
    return [c for c in calls if c[1] == "task"]


class TestTheJob:
    def test_an_unpinned_job_runs_nothing(self, tmp_path: Path) -> None:
        """``PRECOMMIT_SHA`` is set by editing the file at R; until then the job exits 3 before it
        starts the interpreter. Oracle: a stand-in interpreter that records any call."""
        venv = tmp_path / "venv" / "bin"
        venv.mkdir(parents=True)
        marker = tmp_path / "python_ran"
        (venv / "python").write_text(f"#!/bin/sh\ntouch {marker}\n")
        (venv / "python").chmod(0o755)
        (tmp_path / "repo").mkdir()
        done = subprocess.run(
            ["bash", str(_JOB)],
            env={
                "PATH": SYSTEM_PATH,
                "HOME": str(tmp_path),
                "REPO": str(tmp_path / "repo"),
                "OUTDIR": str(tmp_path / "out"),
                "CAL_VENV": str(tmp_path / "venv"),
                "STEP": "check",
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The post-lock jobs' pattern (``scripts/hpc/lockin/study1_period_floors.pbs``)."""
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'PRECOMMIT_SHA="set-at-R"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER"' in code
        assert 'git diff --quiet HEAD -- src "$DRIVER"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$DRIVER"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert "DRIVER=scripts/study1_generator_routing.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")
        assert "--c-phi" not in code  # c is read from the verdict, never typed
        # The lock-in run draws at RNG_SEED: no measurement seed reaches its tasks.
        assert "--measurement-seed" not in code

    def test_a_pack_runs_its_tasks_at_the_verdict(self, pinned: PinnedJob) -> None:
        """The last pack, 3,240 .. 3,399: each task once, each passed the verdict."""
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="9", EVENT_SET_VERDICT=verdict)
        assert code == 0
        tasks = _tasks(calls)
        assert sorted(int(c[c.index("--index") + 1]) for c in tasks) == list(range(3240, 3400))
        assert all(c[c.index("--event-set-verdict") + 1] == verdict for c in tasks)
        plan = [c for c in calls if c[1] == "plan"]
        assert plan == [
            ["scripts/study1_generator_routing.py", "plan", "--event-set-verdict", verdict]
        ]

    def test_the_pilot_runs_its_indices_alone(self, pinned: PinnedJob) -> None:
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(
            STEP="task", PACK="0", INDICES="0 1 800 2501", EVENT_SET_VERDICT=verdict
        )
        assert code == 0
        assert sorted(int(c[c.index("--index") + 1]) for c in _tasks(calls)) == [0, 1, 800, 2501]

    @pytest.mark.parametrize("verdict", [None, "missing.json"])
    def test_a_task_without_the_verdict_runs_nothing(
        self, pinned: PinnedJob, verdict: str | None
    ) -> None:
        env = {"STEP": "task", "PBS_ARRAY_INDEX": "0"}
        if verdict is not None:
            env["EVENT_SET_VERDICT"] = str(pinned.tmp / verdict)
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    def test_a_pack_past_the_plan_runs_nothing(self, pinned: PinnedJob) -> None:
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="10", EVENT_SET_VERDICT=verdict)
        assert code == 2 and _tasks(calls) == []

    @pytest.mark.parametrize("answer", ["", "no plan\\n"])
    def test_a_plan_without_a_count_runs_nothing(self, pinned: PinnedJob, answer: str) -> None:
        """A plan step that exits 0 without its count: the pack is not guessed."""
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(
            STEP="task", PBS_ARRAY_INDEX="0", EVENT_SET_VERDICT=verdict, PLAN_ANSWER=answer
        )
        assert code == 2 and _tasks(calls) == []

    def test_a_pin_that_is_not_a_commit_runs_nothing(self, pinned: PinnedJob) -> None:
        """``HEAD`` passes every git guard trivially (R is HEAD, so nothing differs from it); the
        pin must be a commit's hash."""
        text = pinned.job.read_text(encoding="utf-8")
        start = text.index('PRECOMMIT_SHA="') + len('PRECOMMIT_SHA="')
        pinned.job.write_text(text[:start] + "HEAD" + text[text.index('"', start) :])
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="0", EVENT_SET_VERDICT=verdict)
        assert code == 3 and calls == []

    @pytest.mark.parametrize("change", ["tracked", "untracked", "committed"])
    def test_code_that_moved_since_r_runs_nothing(self, pinned: PinnedJob, change: str) -> None:
        """Through the job: src/ changed in the tree, beside it, or in a commit after R."""
        verdict = str(pinned.tmp / "event_set.json")
        if change == "untracked":
            (pinned.repo / "src" / "gcpsig" / "shadow.py").write_text("")
        else:
            (pinned.repo / "src" / "gcpsig" / "__init__.py").write_text("x = 1\n")
        if change == "committed":
            _git(pinned.repo, pinned.tmp, "commit", "-q", "-am", "after R")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="0", EVENT_SET_VERDICT=verdict)
        assert code == 3 and calls == []

    def test_compose_reads_the_records_and_the_zones(self, pinned: PinnedJob) -> None:
        zones = str(pinned.tmp / "zones.json")
        Path(zones).write_text("{}")
        code, calls = pinned.run(STEP="compose", ZONES=zones)
        out = pinned.tmp / "out"
        assert code == 0
        assert calls == [
            [
                "scripts/study1_generator_routing.py",
                "compose",
                "--records",
                str(out / "records"),
                "--zones",
                zones,
                "--out",
                str(out / "routing.json"),
            ]
        ]

    @pytest.mark.parametrize("zones", [None, "", "missing.json"])
    def test_compose_without_zones_runs_nothing(self, pinned: PinnedJob, zones: str | None) -> None:
        env = {"STEP": "compose"}
        if zones is not None:
            env["ZONES"] = str(pinned.tmp / zones) if zones else ""
        code, calls = pinned.run(**env)
        assert code == 2 and calls == []

    def test_another_step_runs_nothing(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="fetch")
        assert code == 2 and calls == []


# ------------------------------------------------------------------------------- the pilot's job

_PILOT_JOB = _ROOT / "scripts" / "hpc" / "calibration" / "study1_generator_routing_pilot.pbs"
_PIN = re.compile(r'^PRECOMMIT_SHA="([0-9a-f]{7,40})"$', re.M)
#: The design note's eight tasks (2026-12-05, sixth entry), written out by hand.
PILOT_TASKS = [0, 1, 800, 801, 1600, 1601, 2500, 2501]


def _pilot_code() -> str:
    return "\n".join(
        line
        for line in _PILOT_JOB.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )


def _stand_in_pilot(
    tmp_path: Path, *, package: bool = True, real_import: bool = False
) -> PinnedJob:
    """The pilot's job at a stand-in clone, its pin replaced by the clone's commit.

    The stand-in interpreter records each call, and fails a task when ``FAIL_TASK`` is set. It
    answers the import-root check with 0, or, with ``real_import``, hands it to this test's own
    interpreter, which imports ``gcpsig`` from the job's ``PYTHONPATH`` first. ``package=False``
    leaves the clone's ``src/gcpsig`` without an ``__init__.py``, so ``gcpsig`` resolves elsewhere.
    """
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / ("__init__.py" if package else "README")).write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_generator_routing.py").write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "pin"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")
    text = _PILOT_JOB.read_text(encoding="utf-8")
    (pin,) = _PIN.finditer(text)
    job = tmp_path / "job.pbs"
    job.write_text(text.replace(pin.group(0), f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    check = f'exec {sys.executable} "$@"' if real_import else "exit 0"
    (venv / "python").write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "-c" ]; then {check}; fi\n'
        f"printf '%s\\n' \"$*\" >> {calls}\n"
        'if [ "$2" = "task" ] && [ -n "${FAIL_TASK:-}" ]; then exit 1; fi\n'
    )
    (venv / "python").chmod(0o755)
    return PinnedJob(job=job, calls=calls, tmp=tmp_path, repo=repo)


@pytest.fixture
def pilot(tmp_path: Path) -> PinnedJob:
    return _stand_in_pilot(tmp_path)


def _option(call: list[str], name: str) -> str:
    return call[call.index(name) + 1]


class TestThePilotsJob:
    """``scripts/hpc/calibration/study1_generator_routing_pilot.pbs``: the design note's eight tasks
    at its seed and c, then the audit, under the calibration jobs' guards, at a stand-in clone.
    Oracle: the arguments a stand-in interpreter is given, the pinned commit's own files, and the
    real driver's task table."""

    def test_the_job_carries_the_guards(self) -> None:
        code = _pilot_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER"' in code
        assert 'git diff --quiet HEAD -- src "$DRIVER"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$DRIVER"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert "DRIVER=scripts/study1_generator_routing.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")
        assert '/usr/bin/time -v "$PY" "$DRIVER" task' in code

    def test_the_header_asks_what_the_owner_set(self) -> None:
        """The personal allocation; one task a core, as many workers as cores; and a walltime of
        minutes, not a flat day (a Vanda job killed at its walltime can keep its last debit)."""
        text = _PILOT_JOB.read_text(encoding="utf-8")
        assert "#PBS -P personal-e1353371" in text.splitlines()
        (cores,) = re.findall(r"^#PBS -l select=1:ncpus=(\d+):mem=\d+gb$", text, re.M)
        assert int(cores) == len(PILOT_TASKS)
        assert re.search(rf"xargs -P {cores} ", _pilot_code())
        (hours, minutes) = re.findall(r"^#PBS -l walltime=(\d\d):(\d\d):00$", text, re.M)[0]
        assert 0 < 60 * int(hours) + int(minutes) <= 60

    def test_the_pin_holds_the_measurement_mode(self) -> None:
        """The pinned commit's runner carries the pilot's seed and its driver the pilot's steps."""
        (pin,) = _PIN.finditer(_PILOT_JOB.read_text(encoding="utf-8"))

        def at_pin(path: str) -> str:
            done = subprocess.run(
                ["git", "-C", str(_ROOT), "show", f"{pin.group(1)}:{path}"],
                capture_output=True,
                text=True,
                check=False,
            )
            if done.returncode != 0:
                pytest.skip(f"the pin {pin.group(1)} is not in this checkout's history")
            return done.stdout

        runner = at_pin("src/gcpsig/controls/runners/generator_routing.py")
        assert "MEASUREMENT_SEED: Final[int] = 2026120503" in runner
        driver = at_pin("scripts/study1_generator_routing.py")
        assert '"--measurement-seed"' in driver and '"audit"' in driver

    def test_the_tasks_are_two_replicates_of_each_arm(self) -> None:
        """Through the real driver's task table at the pilot's seed: the job's INDICES are the
        design note's eight, replicates 0 and 1 of the null arm, (ii), (iii) and (v)."""
        (indices,) = re.findall(r'^INDICES="([0-9 ]+)"$', _pilot_code(), re.M)
        assert [int(i) for i in indices.split()] == PILOT_TASKS
        table = _driver().tasks(0.5, 2026120503)
        assert [table[i] for i in PILOT_TASKS] == [
            (arm, r) for arm in ("null", "ii", "iii", "v") for r in (0, 1)
        ]

    def test_the_task_step_runs_the_eight_at_the_pilots_seed_then_audits(
        self, pilot: PinnedJob
    ) -> None:
        code, calls = pilot.run(STEP="task")
        out = pilot.tmp / "out"
        assert code == 0
        tasks = [c for c in calls if c[1] == "task"]
        assert sorted(int(_option(c, "--index")) for c in tasks) == PILOT_TASKS
        for call in tasks:
            assert _option(call, "--c-phi") == "0.5"
            assert _option(call, "--measurement-seed") == "2026120503"
            assert _option(call, "--out") == str(out / "records")
        assert calls[-1] == [
            "scripts/study1_generator_routing.py",
            "audit",
            "--records",
            str(out / "records"),
            "--out",
            str(out / "pilot_audit.json"),
        ]
        assert len(calls) == len(PILOT_TASKS) + 1

    def test_a_failed_task_leaves_the_audit_unrun(self, pilot: PinnedJob) -> None:
        code, calls = pilot.run(STEP="task", FAIL_TASK="1")
        assert code != 0
        assert [c[1] for c in calls] == ["task"] * len(PILOT_TASKS)

    def test_the_audit_step_audits_alone(self, pilot: PinnedJob) -> None:
        code, calls = pilot.run(STEP="audit")
        assert code == 0 and [c[1] for c in calls] == ["audit"]

    @pytest.mark.parametrize("step", ["compose", "check", "plan", None])
    def test_another_step_runs_nothing(self, pilot: PinnedJob, step: str | None) -> None:
        code, calls = pilot.run(**({} if step is None else {"STEP": step}))
        assert code != 0 and calls == []

    def test_a_pin_that_is_not_a_commit_runs_nothing(self, pilot: PinnedJob) -> None:
        text = pilot.job.read_text(encoding="utf-8")
        (pin,) = _PIN.finditer(text)
        pilot.job.write_text(text.replace(pin.group(0), 'PRECOMMIT_SHA="HEAD"'))
        code, calls = pilot.run(STEP="task")
        assert code == 3 and calls == []

    @pytest.mark.parametrize("package", [True, False], ids=["this-clone", "another-tree"])
    def test_the_import_root_is_read_by_a_real_interpreter(
        self, tmp_path: Path, package: bool
    ) -> None:
        """The check run for real: the clone's ``gcpsig`` passes it and the job runs; a clone
        whose ``src/gcpsig`` is no package leaves ``gcpsig`` to another tree, or to none, and the
        job stops before any task."""
        job = _stand_in_pilot(tmp_path, package=package, real_import=True)
        code, calls = job.run(STEP="task")
        if package:
            assert code == 0 and len(calls) == len(PILOT_TASKS) + 1
        else:
            assert code == 3 and calls == []

    def test_a_clone_not_descended_from_the_pin_runs_nothing(self, pilot: PinnedJob) -> None:
        """HEAD on another line whose tree is the pin's: src/ and the driver equal and clean, so
        only the ancestry guard refuses it."""
        _git(pilot.repo, pilot.tmp, "checkout", "-q", "--orphan", "elsewhere")
        _git(pilot.repo, pilot.tmp, "commit", "-q", "-m", "the pin's tree, not its history")
        code, calls = pilot.run(STEP="task")
        assert code == 3 and calls == []

    @pytest.mark.parametrize("change", ["tracked", "untracked", "committed"])
    def test_code_that_moved_since_the_pin_runs_nothing(
        self, pilot: PinnedJob, change: str
    ) -> None:
        if change == "untracked":
            (pilot.repo / "src" / "gcpsig" / "shadow.py").write_text("")
        else:
            (pilot.repo / "scripts" / "study1_generator_routing.py").write_text("# moved\n")
        if change == "committed":
            _git(pilot.repo, pilot.tmp, "commit", "-q", "-am", "after the pin")
        code, calls = pilot.run(STEP="task")
        assert code == 3 and calls == []
