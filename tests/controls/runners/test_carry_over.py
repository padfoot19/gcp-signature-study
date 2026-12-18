"""The lock-in gate's carry-over reading at a later registration commit R′, and K′'s record of it.

Oracle: the Lock-in clause, "How R′ is made, recorded and checked" (amendment 2026-12-10, seventh
entry, item 6, clarifying amendment 2026-12-08, sixth entry):

- a verdict file that K's lock record names by its SHA-256 carries over when the import tie, read
  against R′, passes for it and the fix changes no file of R's under ``configs/``;
- a verdict written at R′ or after it is a re-run;
- any other verdict is refused;
- K′'s lock record states, for each verdict, whether it carried over, and for each re-run one the
  files the fix changes among its imported modules, its driver and R's files under ``configs/``.

The history is built along the route (:mod:`tests.audit.rprime_history`): R, H1, K (whose lock
record names the verdicts written at H1), F, R′ (the fix to one module), H2. Two verdicts were
written at H1: ``keep``, importing the module the fix leaves alone, and ``hit``, importing the one
it changes; ``hit`` is re-run at H2. Each cell moves one thing. The reading is exercised through
its real entry points (``docs/testing_instructions.md`` §2.5): the gate,
:func:`~gcpsig.controls.runners.aggregator.aggregate_verdicts`, reading the header and the
repository as it does in production (its two module-level sources pointed at the scratch
repository), and the K step, ``scripts/study1_lock_k.py``'s ``stage_k``, which writes K′'s record.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from gcpsig.audit.post_lock_freeze import CALIBRATION_RECORD_REL, REGISTERED_REL
from gcpsig.controls.runners import aggregator
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION, read_verdict_directory
from gcpsig.controls.runners.aggregator import (
    SEVERITY_REFUSAL,
    aggregate_verdicts,
    carry_over_reading,
)
from gcpsig.controls.runners.lock_record import (
    CarryOver,
    build_lock_record,
    load_lock_record,
    lock_record_text,
    with_carry_over,
    write_lock_record,
)
from tests.audit.rprime_history import (
    CONFIG,
    DRIVER,
    FIX_ENTRY,
    FIXED,
    UNTOUCHED,
    History,
    load_script,
)

_CARRY_OVER = f"{SEVERITY_REFUSAL}: carry-over:"
_LOCK_RECORD = f"{SEVERITY_REFUSAL}: lock record:"

#: The file a second fix changes, which no verdict here imports.
SECOND_FIX = "src/gcpsig/c.py"


def _envelope(history: History, control_id: str, *, at: str, code: str, module: str) -> str:
    """A verdict written at ``at`` by a process that imported ``module`` as ``code`` holds it."""
    manifest = {
        "files": {module: history.blob(code, module), DRIVER: history.blob(code, DRIVER)},
        "driver": DRIVER,
        "clean": True,
    }
    return json.dumps(
        {
            "schema_version": VERDICT_SCHEMA_VERSION,
            "control_id": control_id,
            "timestamp": "2027-01-20T00:00:00+00:00",
            "git_commit": at,
            "notes": "",
            "result": {"passed": True},
            "import_manifest": manifest,
        },
        indent=2,
    )


@dataclass
class World:
    history: History
    verdicts: Path

    def write(self, name: str, *, at: str, code: str, module: str) -> None:
        text = _envelope(self.history, name, at=at, code=code, module=module)
        (self.verdicts / f"{name}.json").write_text(text, encoding="utf-8")

    def rerun_hit(self) -> None:
        self.write("hit", at=self.history.h2, code=self.history.r_prime, module=FIXED)

    def reading(self, registration: str | None = None) -> tuple[CarryOver | None, list[str]]:
        h = self.history
        return carry_over_reading(
            read_verdict_directory(self.verdicts),
            h.r_prime if registration is None else registration,
            prereg_text=h.prereg_text(),
            repo=h.root,
        )


def _world(
    tmp_path: Path,
    *,
    fix: dict[str, str | None] | None = None,
    declared: tuple[str, ...] = (FIXED,),
    record: str | None = None,
) -> World:
    history = History(tmp_path / "repo").register()
    verdicts = tmp_path / "verdicts"
    verdicts.mkdir()
    world = World(history, verdicts)
    world.write("keep", at=history.h1, code=history.r, module=UNTOUCHED)
    world.write("hit", at=history.h1, code=history.r, module=FIXED)
    k_record = lock_record_text(build_lock_record(verdicts, registration=history.r))
    history.to_failure(record=k_record if record is None else record)
    history.make_r_prime(fix=fix, declared=declared)
    history.record_r_prime()
    return world


@pytest.fixture
def world(tmp_path: Path) -> World:
    return _world(tmp_path)


# ----------------------------------------------------------------------------- the reading


class TestTheReading:
    def test_the_untouched_verdict_carries_over_and_the_touched_one_is_a_rerun(
        self, world: World
    ) -> None:
        world.rerun_hit()
        reading, failures = world.reading()
        assert failures == []
        assert reading == CarryOver(
            previous_registration=world.history.r,
            carried={"keep.json": True, "hit.json": False},
            changed={"hit.json": (FIXED,)},
        )

    def test_r_alone_reads_no_carry_over(self, tmp_path: Path) -> None:
        history = History(tmp_path / "repo").register()
        reading = carry_over_reading([], history.r, prereg_text=history.prereg_text())
        assert reading == (None, [])

    def test_a_touched_verdict_not_rerun_is_refused_by_its_tie(self, world: World) -> None:
        _, failures = world.reading()
        (failure,) = failures
        assert failure.startswith("carry-over:") and "'hit'" in failure and "tie" in failure

    def test_a_verdict_neither_named_nor_rerun_is_refused(self, world: World) -> None:
        world.rerun_hit()
        world.write("stray", at=world.history.h1, code=world.history.r, module=UNTOUCHED)
        _, failures = world.reading()
        (failure,) = failures
        assert "'stray'" in failure and "neither named" in failure

    def test_a_verdict_changed_since_k_named_it_is_not_carried(self, world: World) -> None:
        world.rerun_hit()
        keep = world.verdicts / "keep.json"
        keep.write_text(keep.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        _, failures = world.reading()
        (failure,) = failures
        assert "'keep'" in failure and "neither named" in failure

    def test_a_rerun_before_r_prime_is_not_a_rerun(self, world: World) -> None:
        h = world.history
        world.write("hit", at=h.f, code=h.r_prime, module=FIXED)
        reading, failures = world.reading()
        (failure,) = failures
        assert "'hit'" in failure and "neither named" in failure
        assert reading is not None and reading.carried["hit.json"] is False

    def test_a_rerun_after_r_prime_is_a_rerun(self, world: World) -> None:
        h = world.history
        later = h.calibrate()
        world.write("hit", at=later, code=h.r_prime, module=FIXED)
        assert world.reading()[1] == []

    def test_the_gate_must_tie_to_the_registration_commit_in_force(self, world: World) -> None:
        world.rerun_hit()
        _, failures = world.reading(registration=world.history.r)
        (failure,) = failures
        assert world.history.r_prime[:12] in failure

    def test_a_fix_beyond_its_declaration_refuses(self, tmp_path: Path) -> None:
        world = _world(tmp_path, fix={FIXED: "B = 2\n", "scripts/other.py": "x\n"})
        world.rerun_hit()
        _, failures = world.reading()
        (failure,) = failures
        assert failure.startswith("carry-over:") and "scripts/other.py" in failure

    def test_k_s_record_unreadable_carries_nothing(self, tmp_path: Path) -> None:
        world = _world(tmp_path, record="not a record\n")
        world.rerun_hit()
        reading, failures = world.reading()
        assert len(failures) == 2
        assert any("lock record cannot be read" in f for f in failures)
        assert any("'keep'" in f and "neither named" in f for f in failures)
        assert reading is not None and not any(reading.carried.values())


class TestAFixUnderConfigs:
    """ "The tie reads code only, so if the fix changes a file of R's under ``configs/``, no
    verdict carries over" (the sixth entry); each re-run lists R's files the fix changed there."""

    def test_no_verdict_carries_over(self, tmp_path: Path) -> None:
        world = _world(
            tmp_path, fix={FIXED: "B = 2\n", CONFIG: "edited\n"}, declared=(FIXED, CONFIG)
        )
        world.rerun_hit()
        reading, failures = world.reading()
        (failure,) = failures
        assert "'keep'" in failure and CONFIG in failure
        assert reading is not None and reading.changed["hit.json"] == (CONFIG, FIXED)

    def test_every_verdict_rerun_passes_each_listing_r_s_file(self, tmp_path: Path) -> None:
        world = _world(
            tmp_path, fix={FIXED: "B = 2\n", CONFIG: "edited\n"}, declared=(FIXED, CONFIG)
        )
        world.rerun_hit()
        h = world.history
        world.write("keep", at=h.h2, code=h.r_prime, module=UNTOUCHED)
        reading, failures = world.reading()
        assert failures == []
        assert reading is not None
        assert reading.carried == {"keep.json": False, "hit.json": False}
        assert reading.changed == {"keep.json": (CONFIG,), "hit.json": (CONFIG, FIXED)}

    def test_a_file_the_fix_adds_under_configs_is_not_r_s(self, tmp_path: Path) -> None:
        added = "configs/added.json"
        world = _world(tmp_path, fix={FIXED: "B = 2\n", added: "{}\n"}, declared=(FIXED, added))
        world.rerun_hit()
        reading, failures = world.reading()
        assert failures == []
        assert reading is not None and reading.carried["keep.json"] is True
        assert reading.changed["hit.json"] == (FIXED,)


class TestASecondFailure:
    """ "A second such failure needs its own new registration commit, under the same rule, with R′
    in R's place" (the seventh entry). With R, R′ and R″ recorded, the carry-over to R″ reads K′,
    the calibration commit made from R′, whose lock record names the verdicts written for it; K's
    record, made from R, no longer counts. The route's other tests record R and R′ alone, where K
    is the calibration commit either way.

    The history: R, H1, K (naming ``keep``, written at H1 with R's code), F, R′ (a fix to
    ``FIXED``), H2, K′ (naming ``late``, written at H2 with R′'s code), the commit at which check 2
    fails again, R″ (a second fix to ``FIXED``, K′'s two files removed), and the header recording
    all three. Neither verdict imports ``FIXED``, so each passes its tie against R″, and only the
    record read decides which carries over."""

    def test_k_prime_s_record_is_read_and_k_s_is_not(self, tmp_path: Path) -> None:
        history = History(tmp_path / "repo").register()
        early, late = tmp_path / "early", tmp_path / "late"
        early.mkdir()
        late.mkdir()
        keep = _envelope(history, "keep", at=history.h1, code=history.r, module=UNTOUCHED)
        (early / "keep.json").write_text(keep, encoding="utf-8")
        history.to_failure(
            record=lock_record_text(build_lock_record(early, registration=history.r))
        )
        r_prime = history.make_r_prime()
        history.record_r_prime()
        written = _envelope(history, "late", at=history.h2, code=r_prime, module=UNTOUCHED)
        (late / "late.json").write_text(written, encoding="utf-8")
        history.calibrate(record=lock_record_text(build_lock_record(late, registration=r_prime)))
        history.commit("check 2 fails again")
        second = "2027-02-15"
        r_double = history.make_r_prime(
            fix={FIXED: "B = 3\n"},
            declared=(FIXED,),
            heading=second,
            remove=(REGISTERED_REL, CALIBRATION_RECORD_REL),
        )
        history.record((history.r, None), (r_prime, FIX_ENTRY), (r_double, f"amendment {second}"))

        def reading(directory: Path) -> tuple[CarryOver | None, list[str]]:
            return carry_over_reading(
                read_verdict_directory(directory),
                r_double,
                prereg_text=history.prereg_text(),
                repo=history.root,
            )

        assert reading(late) == (
            CarryOver(previous_registration=r_prime, carried={"late.json": True}, changed={}),
            [],
        )
        refused, failures = reading(early)
        assert refused is not None and refused.carried == {"keep.json": False}
        assert len(failures) == 1


# ------------------------------------------------------------------- through the gate (§2.5)


@pytest.fixture
def at_the_gate(world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """The gate reading the scratch repository's header and git, as it reads the project's; the
    registered-values audit after K, not under test here, stood in. Returns ``config_path``."""
    return _point_the_gate(world, monkeypatch, tmp_path)


def _point_the_gate(world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(aggregator, "_PREREG_PATH", world.history.prereg)
    monkeypatch.setattr(aggregator, "code_repository", lambda *_a, **_k: world.history.root)
    monkeypatch.setattr(aggregator, "load_registered", lambda _path: None)
    monkeypatch.setattr(aggregator, "check_registered", lambda *_a, **_k: [])
    config = tmp_path / "registered.yaml"
    config.write_text("# stand-in\n", encoding="utf-8")
    return config


def _carry_over_findings(verdict: Any, prefix: str = _CARRY_OVER) -> list[str]:
    return [f for f in verdict.lock_in_failure_reasons if f.startswith(prefix)]


class TestTheGate:
    def test_the_gate_reports_the_reading(self, world: World, at_the_gate: Path) -> None:
        world.rerun_hit()
        verdict = aggregate_verdicts(world.verdicts, at_the_gate)
        assert verdict.carry_over == world.reading()[0]
        assert verdict.carry_over is not None and verdict.carry_over.carried["keep.json"]
        assert _carry_over_findings(verdict) == []

    def test_the_gate_refuses_what_does_not_carry_over(
        self, world: World, at_the_gate: Path
    ) -> None:
        verdict = aggregate_verdicts(world.verdicts, at_the_gate)
        (finding,) = _carry_over_findings(verdict)
        assert "'hit'" in finding
        assert not verdict.lock_in_permitted

    def test_k_prime_s_record_stating_the_reading_passes(
        self, world: World, at_the_gate: Path, tmp_path: Path
    ) -> None:
        world.rerun_hit()
        reading, _ = world.reading()
        assert reading is not None
        record = tmp_path / "k_prime_record.yaml"
        built = build_lock_record(world.verdicts, registration=world.history.r_prime)
        write_lock_record(with_carry_over(built, reading), record)
        verdict = aggregate_verdicts(world.verdicts, at_the_gate, lock_record=record)
        assert _carry_over_findings(verdict, _LOCK_RECORD) == []

    @pytest.mark.parametrize("defect", ["no-carry-over", "previous", "flipped", "files"])
    def test_k_prime_s_record_stating_another_is_refused(
        self, world: World, at_the_gate: Path, tmp_path: Path, defect: str
    ) -> None:
        world.rerun_hit()
        reading, _ = world.reading()
        assert reading is not None
        built = build_lock_record(world.verdicts, registration=world.history.r_prime)
        if defect == "previous":
            reading = dataclasses.replace(reading, previous_registration="d" * 40)
        elif defect == "flipped":
            reading = dataclasses.replace(reading, carried={"keep.json": False, "hit.json": False})
        elif defect == "files":
            reading = dataclasses.replace(reading, changed={"hit.json": (FIXED, UNTOUCHED)})
        stated = built if defect == "no-carry-over" else with_carry_over(built, reading)
        record = tmp_path / "k_prime_record.yaml"
        write_lock_record(stated, record)
        verdict = aggregate_verdicts(world.verdicts, at_the_gate, lock_record=record)
        findings = _carry_over_findings(verdict, _LOCK_RECORD)
        expected = {
            "no-carry-over": [
                "registration commit before",
                "keep.json: carried_over",
                "hit.json: changed_files",
            ],
            "previous": ["registration commit before"],
            "flipped": ["keep.json: carried_over"],
            "files": ["hit.json: changed_files"],
        }[defect]
        assert len(findings) == len(expected)
        assert all(any(e in f for f in findings) for e in expected)
        assert not verdict.lock_in_permitted

    def test_a_registration_commit_git_cannot_read_is_refused_not_raised(
        self, world: World, at_the_gate: Path
    ) -> None:
        """The header records R and then a hash no commit of the repository has: the reading is
        ``None`` with its one refusal (``carry_over_reading``'s Returns: "``None`` if R or R′
        cannot be read"), and the gate refuses lock-in rather than raising out of the composition.
        Oracle: that Returns section."""
        world.rerun_hit()
        h = world.history
        h.record((h.r, None), ("e" * 40, FIX_ENTRY))
        verdict = aggregate_verdicts(world.verdicts, at_the_gate)
        assert verdict.carry_over is None
        assert len(_carry_over_findings(verdict)) == 1
        assert not verdict.lock_in_permitted

    @pytest.mark.parametrize("unread", ["fix_changed_paths", "files_at"])
    def test_a_comparison_git_cannot_make_is_refused_not_raised(
        self,
        world: World,
        at_the_gate: Path,
        monkeypatch: pytest.MonkeyPatch,
        unread: str,
    ) -> None:
        """Where git cannot list the files the fix changes, or R's files under ``configs/``, the
        comparison is one refusal and the reading goes on without it: every refusal is returned,
        prefixed "carry-over: " (``carry_over_reading``'s Returns), and the gate refuses lock-in
        rather than raising out of the composition. Each git read is stood in by its ``None``, the
        value it returns when git fails (a transient failure on a resolved commit). Mirror: with
        both read, the same world has no carry-over finding
        (:meth:`test_the_gate_reports_the_reading`)."""
        world.rerun_hit()
        monkeypatch.setattr(aggregator, unread, lambda *_a, **_k: None)
        verdict = aggregate_verdicts(world.verdicts, at_the_gate)
        assert verdict.carry_over is not None
        assert len(_carry_over_findings(verdict)) == 1
        assert not verdict.lock_in_permitted


# ----------------------------------------------------------------- through the K step (§2.5)


@pytest.fixture(scope="module")
def kstep() -> ModuleType:
    return load_script("scripts/study1_lock_k.py", "study1_lock_k_rprime")


class TestTheKStep:
    def test_k_prime_s_record_states_the_carry_over_the_gate_reads(
        self,
        world: World,
        at_the_gate: Path,
        kstep: ModuleType,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """``stage_k`` composes K′'s record and hands it to the gate; the gate here only captures
        it and refuses, so nothing is written."""
        world.rerun_hit()
        seen: dict[str, Any] = {}

        def gate(_dir: Path, _config: Path, *, registration: str, lock_record: Path) -> Any:
            seen["record"] = load_lock_record(lock_record)
            return SimpleNamespace(lock_in_permitted=False, lock_in_failure_reasons=[])

        monkeypatch.setattr(kstep, "compose_registered", lambda *_a, **_k: {})
        monkeypatch.setattr(kstep, "write_registered", lambda _v, path: path.write_text("stub\n"))
        monkeypatch.setattr(kstep, "aggregate_verdicts", gate)
        out = tmp_path / "k"
        out.mkdir()
        with pytest.raises(kstep.KRefused):
            kstep.stage_k(world.verdicts, out, world.history.r_prime)
        record = seen["record"]
        assert record.previous_registration_commit == world.history.r
        stated = {e.path: (e.carried_over, e.changed_files) for e in record.verdicts}
        assert stated == {"keep.json": (True, ()), "hit.json": (False, (FIXED,))}
        assert not (out / Path(REGISTERED_REL).name).exists()

    def test_the_k_step_prints_the_carry_over(
        self, world: World, kstep: ModuleType, tmp_path: Path
    ) -> None:
        world.rerun_hit()
        reading, _ = world.reading()
        files = {}
        for name in ("registered", "record", "demotions", "drafts"):
            files[name] = tmp_path / f"{name}.txt"
            files[name].write_text(name, encoding="utf-8")
        verdict = SimpleNamespace(carry_over=reading, lock_in_failure_reasons=[])
        staged = kstep.StagedK(verdict=verdict, **files)
        text = kstep.k_instructions(staged, tmp_path, world.history.r_prime, world.verdicts)
        assert "  keep.json: carried over" in text
        assert f"  hit.json: re-run; the files the fix changed under it: ['{FIXED}']" in text


# ------------------------------------------------- R′ before K (amendment 2026-12-18, first entry)


def _world_before_k(
    tmp_path: Path,
    *,
    fix: dict[str, str | None] | None = None,
    declared: tuple[str, ...] = (FIXED,),
    side: bool = False,
) -> World:
    """R, H1 and R′, made from H1 with no K, and H2: R's code could not complete a lock-in control.
    ``keep`` and ``hit`` are written at H1 with R's code, as in :func:`_world`. With ``side``, a
    verdict ``side`` is written at a commit made from H1 on a branch of its own, which R′ does not
    descend from."""
    history = History(tmp_path / "repo").register()
    verdicts = tmp_path / "verdicts"
    verdicts.mkdir()
    world = World(history, verdicts)
    world.write("keep", at=history.h1, code=history.r, module=UNTOUCHED)
    world.write("hit", at=history.h1, code=history.r, module=FIXED)
    if side:
        line = history.git("rev-parse", "--abbrev-ref", "HEAD")
        history.git("checkout", "-q", "-b", "side")
        aside = history.commit("a commit R-prime does not descend from")
        history.git("checkout", "-q", line)
        world.write("side", at=aside, code=history.r, module=UNTOUCHED)
    history.make_r_prime(fix=fix, declared=declared, remove=())
    history.record_r_prime()
    return world


class TestBeforeK:
    """The Lock-in clause, "A new registration commit R′ before K, when R's code cannot complete a
    lock-in control" (amendment 2026-12-18, first entry): "Before K, no lock record names a
    verdict. A verdict written at R or after it, and before the registration commit in force,
    therefore carries over when two conditions hold: its import tie, read against the registration
    commit in force, passes, and no fix since R changes a file of R's under ``configs/``. Every
    other lock-in verdict is re-run at R′'s code."

    The history (:func:`_world_before_k`): R, H1, R′ (the fix to ``FIXED``, made from H1), H2. The
    first test is every other's mirror; each moves one thing. Before the amendment no verdict
    written before R′ could carry over without K: every one was refused as named by no lock record.
    """

    def test_the_untouched_verdict_carries_over_and_the_touched_one_is_a_rerun(
        self, tmp_path: Path
    ) -> None:
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        reading, failures = world.reading()
        assert failures == []
        assert reading == CarryOver(
            previous_registration=world.history.r,
            carried={"keep.json": True, "hit.json": False},
            changed={"hit.json": (FIXED,)},
        )

    def test_a_verdict_written_at_r_itself_carries_over(self, tmp_path: Path) -> None:
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        world.write("at_r", at=world.history.r, code=world.history.r, module=UNTOUCHED)
        reading, failures = world.reading()
        assert failures == []
        assert reading is not None and reading.carried["at_r.json"] is True

    def test_a_touched_verdict_not_rerun_is_refused_by_its_tie(self, tmp_path: Path) -> None:
        world = _world_before_k(tmp_path)
        reading, failures = world.reading()
        (failure,) = failures
        assert failure.startswith("carry-over:") and "'hit'" in failure and "tie" in failure
        assert reading is not None and reading.carried == {"keep.json": True, "hit.json": False}

    def test_a_verdict_off_r_prime_s_history_is_refused(self, tmp_path: Path) -> None:
        """Written after R but not before R′: R′ does not descend from its commit."""
        world = _world_before_k(tmp_path, side=True)
        world.rerun_hit()
        reading, failures = world.reading()
        (failure,) = failures
        assert failure.startswith("carry-over:") and "'side'" in failure
        assert reading is not None and reading.carried["side.json"] is False

    def test_a_verdict_written_before_r_is_refused(self, tmp_path: Path) -> None:
        """R′ descends from its commit, but R does not: it was not written at R or after it."""
        history = History(tmp_path / "repo")
        before = history.commit("a commit before R")
        history.register()
        verdicts = tmp_path / "verdicts"
        verdicts.mkdir()
        world = World(history, verdicts)
        world.write("keep", at=history.h1, code=history.r, module=UNTOUCHED)
        world.write("early", at=before, code=history.r, module=UNTOUCHED)
        history.make_r_prime(remove=())
        history.record_r_prime()
        reading, failures = world.reading()
        (failure,) = failures
        assert failure.startswith("carry-over:") and "'early'" in failure
        assert reading is not None and reading.carried == {"keep.json": True, "early.json": False}

    def test_a_verdict_whose_commit_git_cannot_read_is_refused(self, tmp_path: Path) -> None:
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        world.write("unknown", at="0" * 40, code=world.history.r, module=UNTOUCHED)
        _, failures = world.reading()
        (failure,) = failures
        assert failure.startswith("carry-over:") and "'unknown'" in failure

    def test_a_fix_under_configs_carries_nothing_over(self, tmp_path: Path) -> None:
        world = _world_before_k(
            tmp_path, fix={FIXED: "B = 2\n", CONFIG: "edited\n"}, declared=(FIXED, CONFIG)
        )
        world.rerun_hit()
        reading, failures = world.reading()
        (failure,) = failures
        assert "'keep'" in failure and CONFIG in failure
        assert reading is not None and reading.carried["keep.json"] is False

    def test_k_made_after_r_prime_leaves_the_reading_as_it_was(self, tmp_path: Path) -> None:
        """K′, the first commit after R′ to add ``registered.yaml``, is the first commit of HEAD's
        history to add it, where the reading looks for R's K; it is read as made after R′, not as
        K. Its lock record here is a stand-in no reader can read, so reading it as K would refuse
        every verdict."""
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        before = world.reading()
        world.history.calibrate()
        assert world.reading() == before

    @staticmethod
    def _second_fix(world: World) -> str:
        """R″, made before K from the header recording R′, with a fix of its own to a file no
        verdict imports, and the header recording all three. Returns R″."""
        h = world.history
        r_prime = h.r_prime
        second = "2027-02-15"
        r_double = h.make_r_prime(
            fix={SECOND_FIX: "C = 1\n"}, declared=(SECOND_FIX,), heading=second, remove=()
        )
        h.record((h.r, None), (r_prime, FIX_ENTRY), (r_double, f"amendment {second}"))
        return r_double

    def test_a_second_fix_before_k_carries_over_what_the_first_carried(
        self, tmp_path: Path
    ) -> None:
        """The sentence counts from R: "A verdict written at R or after it, and before the
        registration commit in force, therefore carries over". ``keep`` (written at H1, before R′)
        and the re-run ``hit`` (at H2, after R′) both carry over to R″, whose fix neither imports.
        Read one link back, from R′, ``keep`` would be re-run though none of its code changed."""
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        r_prime = world.history.r_prime
        self._second_fix(world)
        reading, failures = world.reading()
        assert failures == []
        assert reading == CarryOver(
            previous_registration=r_prime,
            carried={"keep.json": True, "hit.json": True},
            changed={},
        )

    def test_a_first_fix_under_configs_still_holds_at_the_second(self, tmp_path: Path) -> None:
        """ "No fix since R changes a file of R's under ``configs/``": R′ changed one, and R″ did
        not. ``keep``, written at H1 under R's configuration, does not carry over to R″."""
        world = _world_before_k(
            tmp_path, fix={FIXED: "B = 2\n", CONFIG: "edited\n"}, declared=(FIXED, CONFIG)
        )
        (world.verdicts / "hit.json").unlink()
        self._second_fix(world)
        reading, failures = world.reading()
        (failure,) = failures
        assert "'keep'" in failure and CONFIG in failure
        assert reading is not None and reading.carried == {"keep.json": False}

    def test_the_gate_reads_it(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        config = _point_the_gate(world, monkeypatch, tmp_path)
        verdict = aggregate_verdicts(world.verdicts, config)
        assert verdict.carry_over == world.reading()[0]
        assert verdict.carry_over is not None and verdict.carry_over.carried["keep.json"]
        assert _carry_over_findings(verdict) == []

    def test_the_gate_refuses_what_does_not_carry_over(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        world = _world_before_k(tmp_path)
        config = _point_the_gate(world, monkeypatch, tmp_path)
        verdict = aggregate_verdicts(world.verdicts, config)
        (finding,) = _carry_over_findings(verdict)
        assert "'hit'" in finding
        assert not verdict.lock_in_permitted

    def test_k_prime_s_record_states_it(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        kstep: ModuleType,
    ) -> None:
        """``stage_k`` composes K′'s record from the gate's reading; the gate here only captures it
        and refuses, so nothing is written (as :class:`TestTheKStep`)."""
        world = _world_before_k(tmp_path)
        world.rerun_hit()
        _point_the_gate(world, monkeypatch, tmp_path)
        seen: dict[str, Any] = {}

        def gate(_dir: Path, _config: Path, *, registration: str, lock_record: Path) -> Any:
            seen["record"] = load_lock_record(lock_record)
            return SimpleNamespace(lock_in_permitted=False, lock_in_failure_reasons=[])

        monkeypatch.setattr(kstep, "compose_registered", lambda *_a, **_k: {})
        monkeypatch.setattr(kstep, "write_registered", lambda _v, path: path.write_text("stub\n"))
        monkeypatch.setattr(kstep, "aggregate_verdicts", gate)
        out = tmp_path / "k"
        out.mkdir()
        with pytest.raises(kstep.KRefused):
            kstep.stage_k(world.verdicts, out, world.history.r_prime)
        record = seen["record"]
        assert record.previous_registration_commit == world.history.r
        stated = {e.path: (e.carried_over, e.changed_files) for e in record.verdicts}
        assert stated == {"keep.json": (True, ()), "hit.json": (False, (FIXED,))}
