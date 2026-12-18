"""Tests for ``scripts/study1_shuffled_event_control.py`` — §6.8.2's lock-in run, end to end.

The placement itself (:func:`gcpsig.controls.runners.shuffled_event.read_placement`) is tested in
``test_shuffled_event.py`` and shown to be the replicate study's in
``test_shuffled_event_study_driver.py``; here it is replaced at the driver's call site by planted
replicates (``null_records``), so the driver's own steps run to a verdict quickly. Oracles:

- the gate itself (:func:`gcpsig.controls.runners.aggregator.aggregate_verdicts`) on its all-pass
  directory with the driver's verdict in §6.8.2's place, and the verdict's re-derivation
  (:func:`gcpsig.controls.runners.null_control_verdict.null_control_verdict_failures`);
- the reader's arguments against production's own: the tuning plan of
  :func:`gcpsig.eventset.plan.plan_event_windows` at T = 900, the seeds of
  :func:`~gcpsig.controls.runners.shuffled_event.lock_in_seeds`, B = 10,000 and the registered
  null draws, the whole tuning span;
- the Lock-in clause's order (:func:`gcpsig.acquisition.phase1_run.contact_failures`) on stated
  lock states;
- Phase 1's own fetch and cleaning of tuning days
  (``tests.acquisition.phase1_days.clean_tuning_span``), for the tuning archive a real run reads
  (:class:`TestTheTuningArchive`, the guard production calls; elsewhere a recorder stands in it).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.acquisition.phase1_run import LockState
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import TUNING_SET
from gcpsig.controls.runners import shuffled_event as se
from gcpsig.controls.runners._verdict import read_verdict_envelope
from gcpsig.controls.runners.aggregator import aggregate_verdicts
from gcpsig.controls.runners.null_control_verdict import null_control_verdict_failures
from gcpsig.controls.runners.uniformity import SHUFFLED_EVENT_CONTROL_ID
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.phase5 import NULL_DRAWS
from tests.acquisition.phase1_days import clean_tuning_span
from tests.conftest import PolynomialPin
from tests.controls.runners import null_records
from tests.controls.runners.test_aggregator import build_verdict_dir, config_path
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


__all__ = ["config_path"]  # the gate's fixture, used here

_SCRIPT = Path(__file__).parents[3] / "scripts" / "study1_shuffled_event_control.py"
COMMIT = "a" * 40
R = "b" * 40


def _driver() -> ModuleType:
    sys.modules.pop("study1_shuffled_event_control", None)
    spec = importlib.util.spec_from_file_location("study1_shuffled_event_control", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_shuffled_event_control"] = module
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


class Seen:
    """What the stand-ins were called with."""

    def __init__(self) -> None:
        self.reads: list[dict[str, Any]] = []
        self.indexes: list[tuple[Any, ...]] = []
        self.states = 0
        #: The tuning archives the guard was asked about, with the commit: (processed, commit).
        self.archives: list[tuple[str, str]] = []
        #: The real guard, kept as the module had it before the fixture's stand-in.
        self.admit: Any = None


INDEX = object()


@pytest.fixture
def seen() -> Seen:
    return Seen()


@pytest.fixture
def driver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seen: Seen) -> ModuleType:
    module = _driver()
    planted = {r.replicate: r for r in null_records.replicates()}

    def read(registry: Any, planned: Any, **kw: Any) -> se.ShuffledReplicate:
        seen.reads.append({"registry": registry, "planned": planned, **kw})
        return planted[kw["replicate"]]

    def index(processed: Any, first: Any, last: Any) -> object:
        seen.indexes.append((processed, first, last))
        return INDEX

    def lock_state(repo: Path, *, driver: Path) -> LockState:
        seen.states += 1
        return _state(registered=True)

    monkeypatch.setattr(module, "start_state", lambda driver: COMMIT)
    monkeypatch.setattr(module, "unmoved", lambda commit, driver: None)
    monkeypatch.setattr(module, "load_event_registry", lambda path: _registry())
    monkeypatch.setattr(module, "build_archive_index", index)
    monkeypatch.setattr(module, "read_lock_state", lock_state)
    monkeypatch.setattr(se, "read_placement", read)
    seen.admit = module.admit_tuning_archive
    monkeypatch.setattr(
        module,
        "admit_tuning_archive",
        lambda plan, commit: seen.archives.append((plan["processed"], commit)),
    )
    (tmp_path / "registry.html").write_text("a planted registry", encoding="utf-8")
    (tmp_path / "processed").mkdir()
    return module


def _main(module: ModuleType, *argv: str) -> int:
    return int(module.main(list(argv)))


def _plan(module: ModuleType, tmp_path: Path, *extra: str, out: str = "run") -> int:
    return _main(
        module,
        "plan",
        "--registry",
        str(tmp_path / "registry.html"),
        "--processed",
        str(tmp_path / "processed"),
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
    return _plan(module, tmp_path, "--real", "--event-set-verdict", str(event_set))


def _run_all(module: ModuleType, out: Path, tasks: int = 2) -> None:
    for task in range(tasks):
        assert (
            _main(module, "run", "--task", str(task), "--tasks", str(tasks), "--out", str(out)) == 0
        )


#: Two tuning days Phase 1 fetches and cleans for :class:`TestTheTuningArchive`.
TUNING_DAYS = (date(1999, 2, 10), date(1999, 2, 11))


class TestTheTuningArchive:
    """A real run reads the tuning archive only as Phase 1's cleaning of the tuning set (review
    round 11, O-S2 = F-S-C), by the guard production calls before the archive's index is built
    (``admit_tuning_archive``, the real one here). A directory with no Phase-1 record, and Phase
    1's cleaning made at another commit, exit 1 before any read; the mirror, the cleaning Phase 1
    made at the run's commit, is indexed and read."""

    @pytest.mark.parametrize("cell", ["phase1s", "no_record", "a_cleaning_at_another_commit"])
    def test_only_phase_1s_tuning_cleaning_is_read(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        seen: Seen,
        cell: str,
    ) -> None:
        monkeypatch.setattr(driver, "admit_tuning_archive", seen.admit)
        if cell != "no_record":
            made_at = "f" * 40 if cell == "a_cleaning_at_another_commit" else COMMIT
            _, cleaned = clean_tuning_span(tmp_path / "phase1", days=TUNING_DAYS, git_head=made_at)
            shutil.copytree(cleaned, tmp_path / "processed", dirs_exist_ok=True)
        out = tmp_path / "run"
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        status = _main(driver, "run", "--out", str(out), "--pilot", "1")
        if cell == "phase1s":
            assert status == 0 and len(seen.indexes) == 1 and len(seen.reads) == 1
        else:
            assert status == 1 and seen.indexes == [] and seen.reads == []


class TestARecordIsItsPlans:
    """A record names the plan it was read under, and the run refuses another plan's.

    A dry run takes the provisional c at the same commit as a real one, so with its ``plan.json``
    deleted and a real plan written in its place the commit alone cannot tell the two apart. Until
    2026-12-15 the real run resumed past the dry run's placements and composed them as its own.
    Oracle: the sequence, driven through ``plan``, ``run`` and ``compose``; the mirror is the same
    run resumed and composed under its own plan.
    """

    def test_a_dry_runs_records_are_not_resumed_or_composed_by_a_real_plan(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        seen: Seen,
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        assert len(seen.reads) == 200
        (out / driver.PLAN_FILE).unlink()
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        assert _main(driver, "run", "--out", str(out)) == 1
        assert _main(driver, "compose", "--out", str(out)) == 1
        assert len(seen.reads) == 200 and not (out / driver.VERDICT_FILE).exists()

    def test_a_record_that_names_no_plan_is_refused(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        """A record written before 2026-12-15 has no digest: nothing says which plan it is of."""
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        path = driver.record_path(out, 7)
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc.pop("plan_sha256") == driver._sha256(out / driver.PLAN_FILE)
        path.write_text(json.dumps(doc), encoding="utf-8")
        assert _main(driver, "run", "--out", str(out)) == 1
        assert _main(driver, "compose", "--out", str(out)) == 1

    def test_a_run_resumes_and_composes_its_own(
        self, driver: ModuleType, tmp_path: Path, seen: Seen
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        assert _main(driver, "run", "--out", str(out), "--pilot", "3") == 0
        assert _main(driver, "run", "--out", str(out)) == 0
        assert [r["replicate"] for r in seen.reads] == list(range(200))
        assert _main(driver, "compose", "--out", str(out)) == 0
        assert (out / driver.VERDICT_FILE).exists()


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
        assert null_control_verdict_failures(envelope, control_id=SHUFFLED_EVENT_CONTROL_ID) == []
        echo = envelope["result"]["config_echo"]
        assert echo["synthetic_stand_in"] is False and echo["n_replicates"] == 200
        assert echo["window_sharing"] == {"read_once": [], "partial_overlaps": []}
        assert echo["event_dates"] == {
            "start": TUNING_SET[0].isoformat(),
            "end": TUNING_SET[1].isoformat(),
        }
        (verdict_dir / "shuffled_event.json").write_bytes((out / driver.VERDICT_FILE).read_bytes())
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert not [r for r in verdict.lock_in_failure_reasons if SHUFFLED_EVENT_CONTROL_ID in r]
        assert seen_contact(out)

    def test_the_reader_is_called_as_production_reads_a_placement(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        seen: Seen,
    ) -> None:
        out = tmp_path / "run"
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        assert _main(driver, "run", "--out", str(out), "--pilot", "3") == 0
        want_planned = list(
            plan_event_windows(_registry(), durations=LOCKED_DURATIONS).of("tuning", 900)
        )
        assert seen.indexes == [(str((tmp_path / "processed").resolve()), *TUNING_SET)]
        assert seen.archives == [(str((tmp_path / "processed").resolve()), COMMIT)]
        assert [r["replicate"] for r in seen.reads] == [0, 1, 2]
        for call in seen.reads:
            p = call["replicate"]
            assert call["planned"] == want_planned and call["registry"] == _registry()
            assert call["index"] is INDEX
            assert call["processed_dir"] == str((tmp_path / "processed").resolve())
            assert (call["first_day"], call["last_day"]) == TUNING_SET
            assert call["n_permutations"] == B_PREREG and call["exploratory_reason"] is None
            assert call["phase5_null_draws"] == NULL_DRAWS and call["c_phi"] == 0.5
            for code in (se.PLACE, se.TEST_A_DRAW, se.PERIOD_DRAW, se.P5_DRAW, se.P5_PERIOD_DRAW):
                got, want = call["seed_of"](code), se.lock_in_seeds(p)(code)
                assert (got.entropy, got.spawn_key) == (want.entropy, want.spawn_key)

    def test_before_r_it_is_refused_by_the_order_and_reads_nothing(
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        verdict_dir: Path,
        seen: Seen,
    ) -> None:
        out = tmp_path / "run"
        assert _real_plan(driver, tmp_path, monkeypatch, verdict_dir / "event_set.json") == 0
        monkeypatch.setattr(
            driver, "read_lock_state", lambda repo, *, driver: _state(registered=False)
        )
        with pytest.raises(SystemExit) as refused:
            _main(driver, "run", "--out", str(out))
        assert refused.value.code == driver.ORDER_REFUSED
        assert seen.indexes == [] and seen.reads == [] and seen.archives == []
        assert not (out / driver.RECORDS).exists()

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
        self,
        driver: ModuleType,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        extra: tuple[str, ...],
    ) -> None:
        monkeypatch.setattr(
            driver, "REGISTRY_SNAPSHOT_SHA256", driver._sha256(tmp_path / "registry.html")
        )
        argv = ["--real", *extra]
        if "--provisional" not in extra:
            argv += ["--event-set-verdict", str(tmp_path / "missing.json")]
        assert _plan(driver, tmp_path, *argv) == 1
        assert not (tmp_path / "run" / driver.PLAN_FILE).exists()

    def test_a_real_plan_reads_only_the_pinned_registry(
        self, driver: ModuleType, tmp_path: Path, verdict_dir: Path
    ) -> None:
        argv = ("--real", "--event-set-verdict", str(verdict_dir / "event_set.json"))
        assert _plan(driver, tmp_path, *argv) == 1
        assert not (tmp_path / "run" / driver.PLAN_FILE).exists()


def seen_contact(out: Path) -> bool:
    """Every record of a real run carries the lock state it was admitted under."""
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in (out / "placements").glob("*.json")]
    return bool(docs) and all(d["contact"]["registration_commit"] == R for d in docs)


class TestADryRun:
    def test_it_takes_no_contact_and_its_verdict_says_so_and_the_gate_refuses_it(
        self,
        driver: ModuleType,
        tmp_path: Path,
        verdict_dir: Path,
        config_path: Path,
        seen: Seen,
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out, tasks=3)
        assert seen.states == 0
        assert _main(driver, "compose", "--out", str(out)) == 0
        envelope = read_verdict_envelope(out / driver.VERDICT_FILE)
        assert envelope["result"]["config_echo"]["synthetic_stand_in"] is True
        (verdict_dir / "shuffled_event.json").write_bytes((out / driver.VERDICT_FILE).read_bytes())
        assert not aggregate_verdicts(verdict_dir, config_path).lock_in_permitted

    def test_fewer_permutations_need_a_reason_and_are_echoed(
        self, driver: ModuleType, tmp_path: Path, seen: Seen
    ) -> None:
        base = ("--synthetic-stand-in", "--provisional", "--permutations", "999")
        assert _plan(driver, tmp_path, *base) == 1
        assert _plan(driver, tmp_path, *base, "--exploratory-reason", "a pilot") == 0
        out = tmp_path / "run"
        assert _main(driver, "run", "--out", str(out), "--pilot", "1") == 0
        assert seen.reads[0]["n_permutations"] == 999
        assert seen.reads[0]["exploratory_reason"] == "a pilot"

    def test_a_span_outside_the_tuning_set_is_refused(
        self, driver: ModuleType, tmp_path: Path
    ) -> None:
        assert (
            _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional", "--last", "2000-01-02")
            == 1
        )


def _with_a_copy() -> EventRegistry:
    """The fixture's registry and a fourth event registering the first's window."""
    from dataclasses import replace

    events = _registry().events
    return EventRegistry(events=(*events, replace(events[0], id=4, description="e4")))


class TestAWindowTwoEventsRegisterIsPlacedOnce:
    """§4.2 as the owner decided on 2026-12-08 (item 25 (a), amendment 2026-12-08, sixteenth entry):
    "A window two events register identically is read once ... in the null controls of §6.8.1 and
    §6.8.2 ... The first event in registry order keeps the window, and the other is reported by id
    and read nowhere." Through the driver's plan, run and compose. Oracle: that text; event 4
    registers event 1's window. Until then the placement drew it beside event 1 and redrew it off it
    as a collision. The mirror is the fixture's registry, which states nothing read once."""

    def test_the_plan_places_the_window_once_and_states_it(
        self, driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seen: Seen
    ) -> None:
        monkeypatch.setattr(driver, "load_event_registry", lambda path: _with_a_copy())
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        out = tmp_path / "run"
        plan = json.loads((out / driver.PLAN_FILE).read_text(encoding="utf-8"))
        assert plan["n_events"] == 3
        assert plan["window_sharing"] == {
            "read_once": [{"event": 4, "read_by": 1}],
            "partial_overlaps": [],
        }
        assert _main(driver, "run", "--out", str(out), "--pilot", "1") == 0
        assert [w.event_id for w in seen.reads[0]["planned"]] == [1, 2, 3]
        assert lock_in_echo_of(driver, out)["window_sharing"] == plan["window_sharing"]

    def test_with_no_copy_nothing_is_stated_read_once(
        self, driver: ModuleType, tmp_path: Path, seen: Seen
    ) -> None:
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        plan = json.loads((tmp_path / "run" / driver.PLAN_FILE).read_text(encoding="utf-8"))
        assert plan["n_events"] == 3
        assert plan["window_sharing"] == {"read_once": [], "partial_overlaps": []}


def lock_in_echo_of(driver: ModuleType, out: Path) -> dict[str, Any]:
    """The verdict's echo of the plan under ``out``, as ``compose`` writes it."""
    echo: dict[str, Any] = driver.lock_in_echo(driver._plan(out))
    return echo


class TestTheRecords:
    def test_a_rerun_reads_only_what_is_unrecorded_and_any_split_gives_one_verdict(
        self, driver: ModuleType, tmp_path: Path, seen: Seen
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        assert (
            _main(driver, "run", "--task", "1", "--tasks", "4", "--out", str(out), "--pilot", "5")
            == 0
        )
        assert [r["replicate"] for r in seen.reads] == [1, 5, 9, 13, 17]
        seen.reads.clear()
        _run_all(driver, out, tasks=1)
        assert len(seen.reads) == 195 and {1, 5, 9, 13, 17}.isdisjoint(
            r["replicate"] for r in seen.reads
        )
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
        path = out / "placements" / "007.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**doc, "git_commit": "c" * 40}), encoding="utf-8")
        assert _main(driver, "run", "--out", str(out)) == 1
        assert _main(driver, "compose", "--out", str(out)) == 1

    @pytest.mark.parametrize("fault", ["missing", "stray", "misnamed"])
    def test_compose_refuses_records_that_are_not_the_plans_placements(
        self, driver: ModuleType, tmp_path: Path, fault: str
    ) -> None:
        out = tmp_path / "run"
        assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
        _run_all(driver, out)
        records = out / "placements"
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
        planted = {r.replicate: r for r in null_records.replicates(excess={"keep_p": 12})}
        monkeypatch.setattr(se, "read_placement", lambda *a, **kw: planted[kw["replicate"]])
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
        assert _main(driver, "run", "--out", str(one), "--pilot", "6") == 0
        assert _main(driver, "run", "--out", str(pool), "--pilot", "6", "--workers", "2") == 0
        for p in range(6):
            a = json.loads((one / "placements" / f"{p:03d}.json").read_text(encoding="utf-8"))
            b = json.loads((pool / "placements" / f"{p:03d}.json").read_text(encoding="utf-8"))
            assert a == b


class TestWhatADryRunMayChange:
    def test_a_narrower_span_and_fewer_null_draws_reach_the_reader_the_index_and_the_echo(
        self, driver: ModuleType, tmp_path: Path, seen: Seen
    ) -> None:
        argv = [
            *("--synthetic-stand-in", "--provisional", "--first", "1999-01-01", "--last"),
            *("1999-06-30", "--null-draws", "100", "--exploratory-reason", "a pilot"),
        ]
        assert _plan(driver, tmp_path, *argv) == 0
        out = tmp_path / "run"
        _run_all(driver, out, tasks=1)
        first, last = date(1999, 1, 1), date(1999, 6, 30)
        assert [i[1:] for i in seen.indexes] == [(first, last)]
        assert {(r["first_day"], r["last_day"], r["phase5_null_draws"]) for r in seen.reads} == {
            (first, last, 100)
        }
        assert _main(driver, "compose", "--out", str(out)) == 0
        echo = read_verdict_envelope(out / driver.VERDICT_FILE)["result"]["config_echo"]
        assert echo["event_dates"] == {"start": "1999-01-01", "end": "1999-06-30"}
        assert (echo["phase5_null_draws"], echo["exploratory_reason"]) == (100, "a pilot")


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
    assert _main(driver, "run", "--out", str(out), "--pilot", "5") == 1
    assert sorted(p.name for p in (out / "placements").glob("*.json")) == ["000.json", "001.json"]


@pytest.mark.parametrize("workers", ["1", "2"])
def test_a_failed_placement_does_not_cost_the_task_its_others(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, workers: str
) -> None:
    """Amendment 2026-12-18 (first entry): a placement that fails does not stop the others. Each
    that finishes is recorded, the step exits as a refusal (1), and a resumed run reads only the
    failed one. Before it, the one-process run stopped at the failure and the pool discarded every
    placement still being read (job 1772358, ``docs/phase6_diagnostics.md`` 2026-12-18). Placement
    2 of six is planted as one that cannot be drawn. The mirror, a record that cannot be written
    stopping the step at once, is :func:`test_a_record_whose_code_moved_is_not_written`. The others
    take half a second each, so in the pool the failure arrives while placements 3 to 5 are still
    being read, the case job 1772358 met."""
    planted = {r.replicate: r for r in null_records.replicates()}

    def read(*args: Any, **kw: Any) -> se.ShuffledReplicate:
        if kw["replicate"] == 2:
            raise se.PlacementNotDrawnError("planted: placement 2 cannot be drawn")
        time.sleep(0.5)
        return planted[kw["replicate"]]

    monkeypatch.setattr(se, "read_placement", read)
    assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
    out = tmp_path / "run"
    run = ("run", "--out", str(out), "--pilot", "6", "--workers", workers)
    assert _main(driver, *run) == 1
    recorded = sorted(p.name for p in (out / "placements").glob("*.json"))
    assert recorded == [f"{p:03d}.json" for p in (0, 1, 3, 4, 5)]
    seen: list[int] = []

    def again(*args: Any, **kw: Any) -> se.ShuffledReplicate:
        seen.append(kw["replicate"])
        return planted[kw["replicate"]]

    monkeypatch.setattr(se, "read_placement", again)
    assert _main(driver, "run", "--out", str(out), "--pilot", "1") == 0
    assert seen == [2]


def test_a_missing_placement_is_refused_even_where_the_rest_clear_the_floor(
    driver: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With 201 planned, 200 recorded clear §6.8's floor, so only the plan's count can refuse."""
    planted = {r.replicate: r for r in null_records.replicates(201)}
    monkeypatch.setattr(se, "read_placement", lambda *a, **kw: planted[kw["replicate"]])
    monkeypatch.setattr(driver, "PLACEMENTS", 201)
    assert _plan(driver, tmp_path, "--synthetic-stand-in", "--provisional") == 0
    out = tmp_path / "run"
    _run_all(driver, out)
    (out / "placements" / "003.json").unlink()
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


def test_the_job_runs_this_driver_behind_the_lock_in_guards() -> None:
    """Static: the job pins R, guards src/ and this driver, imports gcpsig from its clone, and
    passes its task, task count and pilot to the run step."""
    job = (_SCRIPT.parents[0] / "hpc" / "lockin" / "study1_shuffled_event_control.pbs").read_text(
        encoding="utf-8"
    )
    assert "set -euo pipefail" in job and 'PRECOMMIT_SHA="set-at-R"' in job
    assert "SCRIPT=scripts/study1_shuffled_event_control.py" in job
    assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in job
    assert "gcpsig.__file__" in job and 'PYTHONPATH="$REPO/src"' in job
    assert 'run --task "$TASK" --tasks "$TASKS"' in job and '--pilot "$PILOT"' in job
    assert "plan --real --event-set-verdict" in job


def test_the_event_set_id_it_reads_is_the_calibration_s_own() -> None:
    """The driver types the id, to stay off the anchor (§7.8-D3); this pins it to the source."""
    from gcpsig.controls.runners.event_set_calibration import CONTROL_ID

    assert _driver().EVENT_SET_CONTROL_ID == CONTROL_ID
