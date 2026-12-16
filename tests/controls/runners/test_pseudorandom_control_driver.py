"""Tests for ``scripts/study1_pseudorandom_control.py`` — §6.8.1's lock-in run, end to end.

The replicate itself (:func:`gcpsig.controls.runners.pseudorandom_substrate.pseudorandom_replicate`)
is tested in ``test_pseudorandom_substrate.py``; here it is replaced at the driver's call site by
planted replicates (``null_records.substrate_replicates``), so the driver's own steps run to a
verdict quickly, and one dry run reads two replicates through the real one. Oracles:

- the gate itself (:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts`) on its all-pass
  directory with the driver's verdict in §6.8.1's place, and the verdict's re-derivation
  (:func:`gcpsig.controls.runners.null_control_verdict.null_control_verdict_failures`);
- the replicate's arguments against production's construction: the raw directory, the replicate
  number its seeds are drawn on, B = 10,000, the registered null draws, the whole tuning span, and
  §4.2's error list (the reader's default, never passed);
- the real replicate called directly with the same arguments, for the dry run through it;
- the Lock-in clause's order (:func:`gcpsig.acquisition.phase1_run.contact_failures`) on stated
  lock states;
- Phase 1's own fetch and cleaning of tuning days
  (``tests.acquisition.phase1_days.clean_tuning_span``), for the raw files a real run clones
  (:class:`TestTheTuningFiles`, the guard production calls; elsewhere a recorder stands in it).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.acquisition.phase1_run import FETCH_MANIFEST, LockState
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import TUNING_SET
from gcpsig.controls.runners import pseudorandom_substrate as ps
from gcpsig.controls.runners._verdict import read_verdict_envelope
from gcpsig.controls.runners.aggregator import aggregate_verdicts
from gcpsig.controls.runners.null_control_verdict import null_control_verdict_failures
from gcpsig.controls.runners.null_stream import PSEUDORANDOM_CONTROL_ID
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import NULL_DRAWS
from tests.acquisition.phase1_days import clean_tuning_span, day_bytes
from tests.conftest import PolynomialPin
from tests.controls.runners import null_records
from tests.controls.runners.test_aggregator import build_verdict_dir, config_path
from tests.controls.runners.test_pseudorandom_substrate import raw
from tests.controls.runners.test_shuffled_event_study_driver import _event

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``). The gate's all-pass directory is built with
# the pin suspended (:func:`verdict_dir`, below): its in-memory calibrations compute in the
# polynomial form, as at the lock.
pytestmark = pytest.mark.usefixtures("iisignature_only", "gate_before_r")


@pytest.fixture
def verdict_dir(tmp_path: Path, iisignature_only: PolynomialPin) -> Path:
    """The aggregator suite's all-pass directory (``build_verdict_dir``), built with the pin
    suspended for that build alone; this module's run, in the test body, is held."""
    with iisignature_only.suspended():
        return build_verdict_dir(tmp_path)


__all__ = ["config_path", "raw"]  # the gate's and the substrate's fixtures

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_pseudorandom_control.py"
COMMIT = "a" * 40
R = "b" * 40


def _driver() -> ModuleType:
    sys.modules.pop("study1_pseudorandom_control", None)
    spec = importlib.util.spec_from_file_location("study1_pseudorandom_control", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_pseudorandom_control"] = module
    spec.loader.exec_module(module)
    return module


def _registry() -> EventRegistry:
    return EventRegistry(
        events=(
            _event(1, datetime(1999, 2, 10, 9, tzinfo=UTC), 1),
            _event(2, datetime(1999, 3, 17, 20, tzinfo=UTC), 1),
            _event(3, datetime(1999, 5, 5, 3, tzinfo=UTC), 2),
        )
    )


def _state(*, registered: bool) -> LockState:
    return LockState(
        head=COMMIT,
        registration_commit=R if registered else None,
        registration_unreadable=False,
        head_contains_r=registered,
        code_at_r=registered,
        calibration_commit=None,
        k_descends_from_r=False,
        configs_moved_since_k=(),
    )


@pytest.fixture
def reads() -> list[dict[str, Any]]:
    return []


#: The real guard on a real run's raw files, kept as the module had it before a test's stand-in.
REAL_ADMIT: dict[str, Any] = {}


@pytest.fixture
def driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reads: list[dict[str, Any]]
) -> ModuleType:
    module = _driver()
    planted = {r.replicate: r for r in null_records.substrate_replicates()}

    def read(raw_dir: Any, work_dir: Any, registry: Any, **kw: Any) -> ps.SubstrateReplicate:
        reads.append({"raw_dir": raw_dir, "work_dir": Path(work_dir), "registry": registry, **kw})
        assert Path(work_dir).is_dir()  # the attempt's own directory exists while it reads
        return planted[kw["replicate"]]

    monkeypatch.setattr(module, "start_state", lambda driver: COMMIT)
    monkeypatch.setattr(module, "unmoved", lambda commit, driver: None)
    monkeypatch.setattr(module, "load_event_registry", lambda path: _registry())
    monkeypatch.setattr(module, "read_lock_state", lambda repo, *, driver: _state(registered=True))
    monkeypatch.setattr(ps, "pseudorandom_replicate", read)
    REAL_ADMIT["admit_tuning_files"] = module.admit_tuning_files
    monkeypatch.setattr(module, "admit_tuning_files", lambda plan, commit: None)
    (tmp_path / "registry.html").write_text("a planted registry", encoding="utf-8")
    (tmp_path / "raw").mkdir()
    (tmp_path / "work").mkdir()
    return module


def _main(module: ModuleType, *argv: str) -> int:
    return int(module.main(list(argv)))


def _plan(module: ModuleType, tmp_path: Path, *extra: str, out: str = "run") -> int:
    return _main(
        module,
        "plan",
        "--registry",
        str(tmp_path / "registry.html"),
        "--raw",
        str(tmp_path / "raw"),
        "--out",
        str(tmp_path / out),
        *extra,
    )


def _real_plan(
    module: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, event_set: Path
) -> int:
    monkeypatch.setattr(
        module, "REGISTRY_SNAPSHOT_SHA256", module._sha256(tmp_path / "registry.html")
    )
    real = ("--real", "--event-set-verdict", str(event_set))
    return _plan(module, tmp_path, *real, "--tuning-archive", str(tmp_path / "tuning"))


def _run(module: ModuleType, out: Path, *extra: str) -> int:
    work = out.parent / "work"
    return _main(module, "run", "--out", str(out), "--work", str(work), *extra)


def _run_all(module: ModuleType, out: Path, tasks: int = 2) -> None:
    for task in range(tasks):
        assert _run(module, out, "--task", str(task), "--tasks", str(tasks)) == 0


def _contact_seen(out: Path) -> bool:
    doc = json.loads((out / "replicates" / "000.json").read_text(encoding="utf-8"))
    return bool(doc["contact"]) and doc["contact"]["registration_commit"] == R


class TestARecordIsItsPlans:
    """As §6.8.2's (``test_shuffled_event_control_driver.py``): the two drivers share the store."""

    def test_a_dry_runs_records_are_not_resumed_or_composed_by_a_real_plan(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        reads: list[dict[str, Any]],
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        assert len(reads) == 200
        (out / driver.PLAN_FILE).unlink()
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        assert _run(driver, out) == 1
        assert _main(driver, "compose", "--out", str(out)) == 1
        assert len(reads) == 200 and not (out / driver.VERDICT_FILE).exists()


class TestAWindowTwoEventsRegisterIsReadOnce:
    """§4.2 as the owner decided on 2026-12-08 (item 25 (a), amendment 2026-12-08, sixteenth entry):
    "A window two events register identically is read once ... in the null controls of §6.8.1 and
    §6.8.2 ... The first event in registry order keeps the window, and the other is reported by id
    and read nowhere." Through the driver's plan: the events it counts and what it states, which the
    verdict's echo carries (:meth:`TestTheRealRun.test_its_verdict_in_the_gates_directory_permits_
    lock_in` reads the echo); the replicate's own read is ``test_pseudorandom_substrate.py``'s.
    Oracle: that text; event 4 registers event 1's window. The mirror: the fixture's registry."""

    def test_the_plan_counts_the_window_once_and_states_it(
        self, driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from dataclasses import replace

        events = _registry().events
        copy = EventRegistry(events=(*events, replace(events[0], id=4, description="e4")))
        monkeypatch.setattr(driver, "load_event_registry", lambda path: copy)
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        plan = json.loads((tmp_path / "run" / driver.PLAN_FILE).read_text(encoding="utf-8"))
        assert plan["n_events"] == 3
        assert plan["window_sharing"] == {
            "read_once": [{"event": 4, "read_by": 1}],
            "partial_overlaps": [],
        }
        assert driver.lock_in_echo(plan)["window_sharing"] == plan["window_sharing"]

    def test_with_no_copy_nothing_is_stated_read_once(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        plan = json.loads((tmp_path / "run" / driver.PLAN_FILE).read_text(encoding="utf-8"))
        assert plan["n_events"] == 3
        assert plan["window_sharing"] == {"read_once": [], "partial_overlaps": []}


class TestTheRealRun:
    def test_its_verdict_in_the_gates_directory_permits_lock_in(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        config_path: Path,
    ) -> None:
        out = tmp_path / "run"
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        _run_all(driver, out)
        assert _main(driver, "compose", "--out", str(out)) == 0
        envelope = read_verdict_envelope(out / driver.VERDICT_FILE)
        assert null_control_verdict_failures(envelope, control_id=PSEUDORANDOM_CONTROL_ID) == []
        echo = envelope["result"]["config_echo"]
        assert echo["synthetic_stand_in"] is False and echo["n_replicates"] == 200
        assert echo["window_sharing"] == {"read_once": [], "partial_overlaps": []}
        assert echo["span"] == {
            "start": TUNING_SET[0].isoformat(),
            "end": TUNING_SET[1].isoformat(),
        }
        # §6.8.1 reports each replicate's clone: its mean and its χ² against Binomial(200, ½).
        clones = [r["clone"] for r in envelope["result"]["replicates"]]
        assert [c["mean"] for c in clones] == [100.0 + r / 1_000 for r in range(200)]
        (verdict_dir / driver.VERDICT_FILE).write_bytes((out / driver.VERDICT_FILE).read_bytes())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert not [r for r in verdict.lock_in_failure_reasons if PSEUDORANDOM_CONTROL_ID in r]
        assert _contact_seen(out)

    def test_the_replicate_is_called_as_production_draws_one(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        reads: list[dict[str, Any]],
    ) -> None:
        out = tmp_path / "run"
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        assert _run(driver, out, "--pilot", "3") == 0
        assert [r["replicate"] for r in reads] == [0, 1, 2]
        for call in reads:
            assert call["raw_dir"] == str((tmp_path / "raw").resolve())
            assert call["registry"] == _registry()
            assert (call["first_day"], call["last_day"]) == TUNING_SET
            assert call["n_permutations"] == B_PREREG and call["exploratory_reason"] is None
            assert call["phase5_null_draws"] == NULL_DRAWS and call["c_phi"] == 0.5
            # §4.2's error list is the reader's default, and the clone's files are not kept.
            assert "rotten_egg_spec" not in call and "keep_files" not in call
            assert call["work_dir"].parent == tmp_path / "work"
        # Each attempt draws its clone in a directory of its own, removed once it is read.
        assert len({c["work_dir"] for c in reads}) == 3
        assert not any((tmp_path / "work").iterdir())

    def test_before_r_it_is_refused_by_the_order_and_reads_nothing(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        reads: list[dict[str, Any]],
    ) -> None:
        out = tmp_path / "run"
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        monkeypatch.setattr(
            driver, "read_lock_state", lambda repo, *, driver: _state(registered=False)
        )
        with pytest.raises(SystemExit) as refused:
            _run(driver, out)
        assert refused.value.code == driver.ORDER_REFUSED
        assert reads == [] and not (out / driver.RECORDS).exists()

    @pytest.mark.parametrize(
        "extra",
        [
            ("--provisional",),
            ("--first", "1999-01-01"),
            ("--permutations", "999", "--exploratory-reason", "x"),
            ("--null-draws", "100", "--exploratory-reason", "x"),
        ],
    )
    def test_a_real_plan_takes_only_the_registered_construction(
        self, driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra: tuple[str]
    ) -> None:
        monkeypatch.setattr(
            driver, "REGISTRY_SNAPSHOT_SHA256", driver._sha256(tmp_path / "registry.html")
        )
        argv = ["--real", *extra]
        if "--provisional" not in extra:
            argv += ["--event-set-verdict", str(tmp_path / "unread.json")]
        assert _plan(driver, tmp_path, *argv) == 1
        assert not (tmp_path / "run" / driver.PLAN_FILE).exists()

    def test_a_real_plan_reads_only_the_pinned_registry(
        self, driver: ModuleType, tmp_path: Path, verdict_dir: Path
    ) -> None:
        argv = ("--real", "--event-set-verdict", str(verdict_dir / "event_set.json"))
        assert _plan(driver, tmp_path, *argv) == 1
        assert not (tmp_path / "run" / driver.PLAN_FILE).exists()

    def test_a_real_plan_names_phase_1s_tuning_cleaning(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
    ) -> None:
        """The cleaning whose record vouches for the raw files (review round 11, O-S2 = F-S-C):
        a real plan without it is refused and written nowhere."""
        monkeypatch.setattr(
            driver, "REGISTRY_SNAPSHOT_SHA256", driver._sha256(tmp_path / "registry.html")
        )
        argv = ("--real", "--event-set-verdict", str(verdict_dir / "event_set.json"))
        assert _plan(driver, tmp_path, *argv) == 1
        assert not (tmp_path / "run" / driver.PLAN_FILE).exists()


#: Two tuning days Phase 1 fetches and cleans for :class:`TestTheTuningFiles`.
TUNING_DAYS = (date(1999, 2, 10), date(1999, 2, 11))


class TestTheTuningFiles:
    """A real run clones only Phase 1's tuning-set files (review round 11, O-S2 = F-S-C), by the
    guard production calls before the first clone (``admit_tuning_files``, the real one here):
    the raw files the clone builder lists must be the ones Phase 1's cleaning of the tuning set
    read, by its record, and its fetch manifest's. Each refusal exits 1 and draws no replicate;
    the mirror, Phase 1's raw directory and cleaning as made, reaches the replicate."""

    @pytest.mark.parametrize(
        "cell",
        [
            "phase1s",
            "no_cleaning",
            "a_cleaning_at_another_commit",
            "a_file_changed",
            "a_day_added",
            "a_day_the_manifest_now_fails",
        ],
    )
    def test_only_phase_1s_tuning_files_are_cloned(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        reads: list[dict[str, Any]],
        cell: str,
    ) -> None:
        monkeypatch.setattr(driver, "admit_tuning_files", REAL_ADMIT["admit_tuning_files"])
        made_at = "f" * 40 if cell == "a_cleaning_at_another_commit" else COMMIT
        raw, cleaned = clean_tuning_span(tmp_path / "phase1", days=TUNING_DAYS, git_head=made_at)
        first = raw / f"basketdata-{TUNING_DAYS[0].isoformat()}.csv.gz"
        if cell == "no_cleaning":
            cleaned = tmp_path / "not_a_cleaning"
            cleaned.mkdir()
        elif cell == "a_file_changed":
            data = bytearray(first.read_bytes())
            data[-9] ^= 0xFF  # the deflate stream's last byte, before the 8-byte trailer: same size
            first.write_bytes(bytes(data))
        elif cell == "a_day_added":
            stray = date(1999, 2, 12)
            (raw / f"basketdata-{stray.isoformat()}.csv.gz").write_bytes(
                day_bytes(stray, range(60), seed=1)
            )
        elif cell == "a_day_the_manifest_now_fails":
            line = {"kind": "day", "day": TUNING_DAYS[0].isoformat(), "status": "failed"}
            with (raw / FETCH_MANIFEST).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line) + "\n")
        monkeypatch.setattr(
            driver, "REGISTRY_SNAPSHOT_SHA256", driver._sha256(tmp_path / "registry.html")
        )
        plan = ["plan", "--real", "--event-set-verdict", str(verdict_dir / "event_set.json")]
        plan += ["--registry", str(tmp_path / "registry.html"), "--raw", str(raw)]
        plan += ["--tuning-archive", str(cleaned), "--out", str(tmp_path / "run")]
        assert _main(driver, *plan) == 0
        status = _run(driver, tmp_path / "run", "--pilot", "1")
        if cell == "phase1s":
            assert status == 0 and [r["replicate"] for r in reads] == [0]
        else:
            assert status == 1 and reads == []


class TestADryRun:
    def test_it_takes_no_contact_and_its_verdict_says_so_and_the_gate_refuses_it(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        config_path: Path,
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0

        def unread(*a: Any, **kw: Any) -> Any:
            pytest.fail("a dry run read the lock state")

        monkeypatch.setattr(driver, "read_lock_state", unread)
        _run_all(driver, out)
        assert _main(driver, "compose", "--out", str(out)) == 0
        envelope = read_verdict_envelope(out / driver.VERDICT_FILE)
        assert envelope["result"]["config_echo"]["synthetic_stand_in"] is True
        doc = json.loads((out / "replicates" / "000.json").read_text(encoding="utf-8"))
        assert doc["contact"] is None
        (verdict_dir / driver.VERDICT_FILE).write_bytes((out / driver.VERDICT_FILE).read_bytes())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted

    def test_fewer_permutations_need_a_reason_and_are_echoed(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        dry = ("--synthetic-stand-in", "--provisional", "--permutations", "999")
        assert _plan(driver, tmp_path, *dry) == 1
        assert _plan(driver, tmp_path, *dry, "--exploratory-reason", "a pilot") == 0
        out = tmp_path / "run"
        _run_all(driver, out, tasks=1)
        assert _main(driver, "compose", "--out", str(out)) == 0
        echo = read_verdict_envelope(out / driver.VERDICT_FILE)["result"]["config_echo"]
        assert (echo["B"], echo["exploratory_reason"]) == (999, "a pilot")

    def test_a_span_outside_the_tuning_set_is_refused(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        dry = ("--synthetic-stand-in", "--provisional", "--last", "2000-01-01")
        assert _plan(driver, tmp_path, *dry) == 1

    def test_a_narrower_span_and_fewer_null_draws_reach_the_reader_and_the_echo(
        self, driver: ModuleType, tmp_path: Path, reads: list[dict[str, Any]]
    ) -> None:
        argv = [
            *("--synthetic-stand-in", "--provisional", "--first", "1999-01-01", "--last"),
            *("1999-06-30", "--null-draws", "100", "--exploratory-reason", "a pilot"),
        ]
        assert _plan(driver, tmp_path, *argv) == 0
        out = tmp_path / "run"
        _run_all(driver, out, tasks=1)
        first, last = date(1999, 1, 1), date(1999, 6, 30)
        assert {(r["first_day"], r["last_day"], r["phase5_null_draws"]) for r in reads} == {
            (first, last, 100)
        }
        assert _main(driver, "compose", "--out", str(out)) == 0
        echo = read_verdict_envelope(out / driver.VERDICT_FILE)["result"]["config_echo"]
        assert echo["span"] == {"start": "1999-01-01", "end": "1999-06-30"}
        assert (echo["phase5_null_draws"], echo["exploratory_reason"]) == (100, "a pilot")


class TestTheRecords:
    def test_a_rerun_reads_only_what_is_unrecorded_and_any_split_gives_one_verdict(
        self, driver: ModuleType, tmp_path: Path, reads: list[dict[str, Any]]
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        assert _run(driver, out, "--task", "1", "--tasks", "4", "--pilot", "5") == 0
        assert [r["replicate"] for r in reads] == [1, 5, 9, 13, 17]
        reads.clear()
        _run_all(driver, out, tasks=1)
        assert len(reads) == 195 and {1, 5, 9, 13, 17}.isdisjoint(r["replicate"] for r in reads)
        assert _main(driver, "compose", "--out", str(out)) == 0
        once = read_verdict_envelope(out / driver.VERDICT_FILE)["result"]
        other = tmp_path / "run2"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional", out="run2") == 0
        _run_all(driver, other, tasks=7)
        assert _main(driver, "compose", "--out", str(other)) == 0
        again = read_verdict_envelope(other / driver.VERDICT_FILE)["result"]
        for key in ("replicates", "test_a_arm", "phase5_arm", "passed", "phase5_passed"):
            assert once[key] == again[key]

    def test_a_record_of_another_commit_is_refused_by_run_and_compose(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        path = out / "replicates" / "007.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**doc, "git_commit": "c" * 40}), encoding="utf-8")
        assert _run(driver, out) == 1
        assert _main(driver, "compose", "--out", str(out)) == 1

    @pytest.mark.parametrize("fault", ["missing", "stray", "misnamed"])
    def test_compose_refuses_records_that_are_not_the_plans_replicates(
        self, driver: ModuleType, tmp_path: Path, fault: str
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        records = out / "replicates"
        if fault == "missing":
            (records / "199.json").unlink()
        elif fault == "stray":
            (records / "200.json").write_bytes((records / "000.json").read_bytes())
        else:
            (records / "003.json").write_bytes((records / "004.json").read_bytes())
        assert _main(driver, "compose", "--out", str(out)) == 1
        assert not (out / driver.VERDICT_FILE).exists()

    def test_a_failing_arm_is_written_as_measured(
        self, driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        planted = {r.replicate: r for r in null_records.substrate_replicates(excess={"keep_p": 12})}
        monkeypatch.setattr(ps, "pseudorandom_replicate", lambda *a, **kw: planted[kw["replicate"]])
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        assert _main(driver, "compose", "--out", str(out)) == 0
        result = read_verdict_envelope(out / driver.VERDICT_FILE)["result"]
        assert result["passed"] is False and result["phase5_passed"] is True

    def test_the_fork_pool_records_what_the_one_process_run_does(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        one, pool = tmp_path / "one", tmp_path / "pool"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional", out="one") == 0
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional", out="pool") == 0
        assert _run(driver, one, "--pilot", "6") == 0
        assert _run(driver, pool, "--pilot", "6", "--workers", "2") == 0
        for r in range(6):
            a = json.loads((one / "replicates" / f"{r:03d}.json").read_text(encoding="utf-8"))
            b = json.loads((pool / "replicates" / f"{r:03d}.json").read_text(encoding="utf-8"))
            assert a == b

    def test_a_replicate_that_fails_leaves_no_clone_behind(
        self, driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fail(raw_dir: Any, work_dir: Any, registry: Any, **kw: Any) -> Any:
            (Path(work_dir) / "clone_0000").mkdir()
            raise ValueError("planted")

        monkeypatch.setattr(ps, "pseudorandom_replicate", fail)
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        assert _run(driver, out, "--pilot", "1") == 1
        assert not any((tmp_path / "work").iterdir())
        assert not (out / "replicates").exists()


def test_a_registry_that_changed_after_the_plan_is_refused_before_any_replicate(
    driver: ModuleType, tmp_path: Path, reads: list[dict[str, Any]]
) -> None:
    assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
    (tmp_path / "registry.html").write_text("another registry", encoding="utf-8")
    out = tmp_path / "run"
    assert _run(driver, out) == 1
    assert reads == [] and not (out / "replicates").exists()


def test_a_record_whose_code_moved_is_not_written(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``unmoved`` stands before every write: the third record's check fails, and it is not written."""
    calls: list[str] = []

    def unmoved(commit: str, driver_path: Path) -> None:
        calls.append(commit)
        if len(calls) == 3:
            raise RuntimeError("the code moved")

    monkeypatch.setattr(driver, "unmoved", unmoved)
    assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
    out = tmp_path / "run"
    assert _run(driver, out, "--pilot", "5") == 1
    assert sorted(p.name for p in (out / "replicates").glob("*.json")) == ["000.json", "001.json"]


def test_a_missing_replicate_is_refused_even_where_the_rest_clear_the_floor(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With 201 planned, 200 recorded clear §6.8's floor, so only the plan's count can refuse."""
    planted = {r.replicate: r for r in null_records.substrate_replicates(201)}
    monkeypatch.setattr(ps, "pseudorandom_replicate", lambda *a, **kw: planted[kw["replicate"]])
    monkeypatch.setattr(driver, "REPLICATES", 201)
    assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
    out = tmp_path / "run"
    _run_all(driver, out)
    (out / "replicates" / "003.json").unlink()
    assert _main(driver, "compose", "--out", str(out)) == 1
    assert not (out / driver.VERDICT_FILE).exists()


def test_a_verdict_that_does_not_read_back_fails_the_step(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "null_control_verdict_failures", lambda envelope, **kw: ["planted"])
    assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
    out = tmp_path / "run"
    _run_all(driver, out)
    assert _main(driver, "compose", "--out", str(out)) == 1


def test_a_dry_run_through_the_real_replicate_records_what_the_replicate_returns(
    raw: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two replicates through the real reader, on the substrate tests' synthetic raw days: each
    record is ``pseudorandom_replicate`` called directly with the plan's values, and no clone is
    left in the work directory."""
    module = _driver()
    monkeypatch.setattr(module, "start_state", lambda driver: COMMIT)
    monkeypatch.setattr(module, "unmoved", lambda commit, driver: None)
    monkeypatch.setattr(module, "load_event_registry", lambda path: raw["registry"])
    (tmp_path / "registry.html").write_text("a planted registry", encoding="utf-8")
    first, last = date(1999, 4, 1), date(1999, 9, 30)
    argv = [
        *("plan", "--synthetic-stand-in", "--provisional", "--registry"),
        *(str(tmp_path / "registry.html"), "--raw", str(raw["dir"]), "--out", str(tmp_path / "o")),
        *("--first", first.isoformat(), "--last", last.isoformat(), "--permutations", "99"),
        *("--null-draws", "20", "--exploratory-reason", "a driver test"),
    ]
    assert _main(module, *argv) == 0
    work = tmp_path / "work"
    run = ["run", "--out", str(tmp_path / "o"), "--work", str(work), "--pilot", "2"]
    assert _main(module, *run) == 0
    assert not any(work.iterdir())
    for r in (0, 1):
        doc = json.loads((tmp_path / "o" / "replicates" / f"{r:03d}.json").read_text("utf-8"))
        direct = ps.pseudorandom_replicate(
            raw["dir"],
            tmp_path / f"direct{r}",
            raw["registry"],
            replicate=r,
            c_phi=0.5,
            n_permutations=99,
            first_day=first,
            last_day=last,
            exploratory_reason="a driver test",
            phase5_null_draws=20,
        )
        assert doc["record"] == json.loads(json.dumps(asdict(direct)))


def test_the_job_runs_this_driver_behind_the_lock_in_guards() -> None:
    """Static: the job pins R, guards src/ and this driver, imports gcpsig from its clone, and
    passes its task, task count, pilot and work directory to the run step."""
    job = (_SCRIPT.parents[0] / "hpc" / "lockin" / "study1_pseudorandom_control.pbs").read_text(
        encoding="utf-8"
    )
    assert "set -euo pipefail" in job and 'PRECOMMIT_SHA="set-at-R"' in job
    assert "SCRIPT=scripts/study1_pseudorandom_control.py" in job
    assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in job
    assert "gcpsig.__file__" in job and 'PYTHONPATH="$REPO/src"' in job
    assert 'run --task "$TASK" --tasks "$TASKS"' in job and '--pilot "$PILOT"' in job
    assert '--work "$WORK"' in job
    assert "plan --real --event-set-verdict" in job and '--raw "$RAW"' in job
    assert '--tuning-archive "$TUNING_ARCHIVE"' in job


def test_the_event_set_id_it_reads_is_the_calibration_s_own() -> None:
    """The driver types the id, to stay off the anchor (§7.8-D3); this pins it to the source."""
    from gcpsig.controls.runners.event_set_calibration import CONTROL_ID

    assert _driver().EVENT_SET_CONTROL_ID == CONTROL_ID


def test_the_gate_reads_section_681_from_the_file_this_driver_writes(verdict_dir: Path) -> None:
    """The gate's all-pass directory holds §6.8.1's verdict under this driver's file name."""
    envelope = read_verdict_envelope(verdict_dir / _driver().VERDICT_FILE)
    assert envelope["control_id"] == PSEUDORANDOM_CONTROL_ID
