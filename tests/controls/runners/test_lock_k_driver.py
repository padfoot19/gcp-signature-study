"""The K step's driver (``scripts/study1_lock_k.py``): K's two files, the gate on them, the commit.

Oracles, by part:

- **R and the freeze**: the Lock-in clause and :mod:`gcpsig.audit.post_lock_freeze`'s rules, on a
  scratch git repository built here one commit at a time (R; Study 1's code moved; Study 2's
  moved; a K file committed; a branch off R), as ``tests/audit/test_post_lock_freeze.py`` builds
  its own.
- **The whole step**: this repository's HEAD as R, the lock-in gate's all-pass directory tied to
  HEAD's blobs (``test_aggregator.py``'s import-tie helpers), and the committed header read as
  recording that R (the driver's :func:`~gcpsig.audit.post_lock_freeze.committed_registration`
  answering HEAD, since this repository's own header is a draft; how the driver reads the header
  is tested on the scratch repository). The files K writes go under ``tmp_path`` too: the
  repository's ``configs/`` is never written (CLAUDE.md: absent pre-lock). The values are read
  back with the loader and compared with the writer's composition of the same directory.
- **Never commits**: HEAD and ``git status`` of this repository before and after, and the source:
  the one subprocess call sits behind the read-only allow-list.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.audit.post_lock_freeze import CALIBRATION_RECORD_REL, PREREG_REL, REGISTERED_REL
from gcpsig.controls.runners.lock_record import load_lock_record
from gcpsig.controls.runners.registered_writer import compose_registered
from gcpsig.registered import PROVISIONAL_MINIMUMS as PROVISIONAL
from gcpsig.registered import Battery, BatteryMinimums, load_registered
from tests.controls.runners import battery_records, e_calibration_records, mask_family_records
from tests.controls.runners import test_aggregator as _aggregator_suite
from tests.controls.runners.cells_records import passing_envelope as passing_cells_envelope
from tests.controls.runners.test_aggregator import stand_in_unbuilt_producers
from tests.controls.runners.test_battery_rederive import ALL as ALL_TESTS
from tests.controls.runners.test_battery_rederive import STATED

verdict_dir = _aggregator_suite.verdict_dir

_ROOT = Path(__file__).resolve().parents[3]
_PATH = _ROOT / "scripts" / "study1_lock_k.py"


def _load() -> ModuleType:
    sys.modules.pop("study1_lock_k", None)
    spec = importlib.util.spec_from_file_location("study1_lock_k", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_lock_k"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _header(sha: str | None) -> str:
    """A pre-registration whose header records ``sha`` as R, or none (a draft)."""
    code = f"the registration commit R `{sha}`" if sha else "_R to be recorded at registration_"
    return f"# Pre-Registration\n\n**Companion code:** {code}\n\n---\n\n## 9.\n"


# ---------------------------------------------------------------------------
# R and the freeze, on a scratch repository
# ---------------------------------------------------------------------------


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def scratch(tmp_path: Path) -> tuple[Path, str]:
    """A scratch repository with Study 1 and Study 2 code and a config, committed as R."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    _write(repo, "src/gcpsig/a.py", "x = 1\n")
    _write(repo, "src/gcpsig/study2/b.py", "y = 1\n")
    _write(repo, "configs/rotten.txt", "1\n")
    _write(repo, "docs/notes.md", "n\n")
    return repo, _commit(repo, "R")


def stand_in_the_start(monkeypatch: pytest.MonkeyPatch, commit: str = "c" * 40) -> None:
    """Stand in the step's start and end checks (``start_state``, ``unmoved``, and the ``--repo``
    tie), as the verdict drivers' tests do: they read the checkout this suite runs from, which a
    working tree under edit fails. :class:`TestTheCodeThatRuns` drives the real ones."""
    monkeypatch.setattr(driver, "start_state", lambda _driver: commit)
    monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)
    monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: None)


class TestRAndTheFreeze:
    def test_r_itself_is_clean(self, scratch: tuple[Path, str]) -> None:
        repo, r = scratch
        assert driver.freeze_failures(repo, r) == []

    @pytest.mark.parametrize(
        ("rel", "fails"),
        [
            ("src/gcpsig/a.py", True),  # Study 1's code
            ("configs/rotten.txt", True),  # its configuration
            ("src/gcpsig/study2/b.py", False),  # Study 2 may move
            ("docs/notes.md", False),  # a document is not frozen here
        ],
    )
    def test_a_change_after_r_is_refused_only_in_study_1_s_code(
        self, scratch: tuple[Path, str], rel: str, fails: bool
    ) -> None:
        repo, r = scratch
        _write(repo, rel, "changed\n")
        _commit(repo, "after R")
        assert bool(driver.freeze_failures(repo, r)) is fails

    @pytest.mark.parametrize("rel", sorted({REGISTERED_REL, CALIBRATION_RECORD_REL}))
    def test_a_file_of_k_already_committed_is_refused(
        self, scratch: tuple[Path, str], rel: str
    ) -> None:
        repo, r = scratch
        _write(repo, rel, "x: 1\n")
        _commit(repo, "a K file before K")
        assert any(rel in f for f in driver.freeze_failures(repo, r))

    def test_a_head_that_does_not_descend_from_r_is_refused(
        self, scratch: tuple[Path, str]
    ) -> None:
        repo, r = scratch
        _write(repo, "docs/notes.md", "m\n")
        later = _commit(repo, "later")
        _git(repo, "checkout", "-q", r)
        assert driver.freeze_failures(repo, later) != []

    def test_r_is_read_from_the_header_and_resolved_in_full(
        self, scratch: tuple[Path, str]
    ) -> None:
        repo, r = scratch
        _write(repo, PREREG_REL, _header(r[:12]))
        _commit(repo, "record R")
        assert driver.resolve_registration(repo) == r
        assert driver.resolve_registration(repo, given=r) == r

    @pytest.mark.parametrize(
        ("case", "cause"),
        [
            ("draft", "unregistered"),
            ("disagrees", "registration-disagrees"),
            ("not-a-commit", "registration-unresolved"),
        ],
    )
    def test_r_is_refused(
        self, scratch: tuple[Path, str], tmp_path: Path, case: str, cause: str
    ) -> None:
        """Each by its own guard: a draft would also fail to resolve, at the same status."""
        repo, r = scratch
        sha = {"draft": None, "disagrees": r, "not-a-commit": "f" * 40}[case]
        _write(repo, PREREG_REL, _header(sha))
        _commit(repo, "a header")
        given = "e" * 40 if case == "disagrees" else None
        with pytest.raises(driver.KRefused) as refused:
            driver.resolve_registration(repo, given=given)
        assert (refused.value.code, refused.value.cause) == (2, cause)

    def test_a_repository_with_no_pre_registration_is_refused(
        self, scratch: tuple[Path, str]
    ) -> None:
        repo, _ = scratch
        with pytest.raises(driver.KRefused) as refused:
            driver.resolve_registration(repo)
        assert (refused.value.code, refused.value.cause) == (2, "registration-unread")

    @pytest.mark.parametrize("committed", [False, True], ids=["in_the_working_tree", "committed"])
    def test_r_is_the_headers_as_committed(
        self,
        scratch: tuple[Path, str],
        verdict_dir: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        committed: bool,
    ) -> None:
        """Review round 11, wave 2: the driver read R from the working tree's file, the pattern
        F-I3 closed in the Phase-1 lock state (``348ea7ed``). Through ``main``, R stopped where
        it is first used (the freeze check, stubbed to record it): a header naming R edited into
        the working tree of a draft is refused (2, the freeze check unreached); committed, it is
        R. And with R committed, an uncommitted header naming another commit changes nothing.
        Mirrors ``tests/acquisition/test_phase1_run_driver.py``'s test of the same name."""
        repo, r = scratch
        stand_in_the_start(monkeypatch)
        _write(repo, "docs/notes.md", "a later commit\n")
        later = _commit(repo, "later")
        _write(repo, PREREG_REL, _header(None))
        _commit(repo, "the draft")
        seen: list[str] = []

        def freeze(_repo: Path, registration: str) -> list[str]:
            seen.append(registration)
            raise driver.KRefused(2, "reached", [])

        monkeypatch.setattr(driver, "freeze_failures", freeze)
        out = tmp_path / "configs"
        out.mkdir()
        argv = ["--verdicts", str(verdict_dir), "--repo", str(repo), "--out-dir", str(out)]
        _write(repo, PREREG_REL, _header(r))
        if committed:
            _commit(repo, "record R")
        assert driver.main(argv) == 2
        assert seen == ([r] if committed else [])
        if committed:
            _write(repo, PREREG_REL, _header(later))
            assert driver.main(argv) == 2
            assert seen == [r, r]

    def test_main_refuses_a_freeze_failure_before_composing(
        self,
        scratch: tuple[Path, str],
        verdict_dir: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Driven through ``main``: without the freeze check the step would go on to the gate,
        which refuses this R for its own reason (it is not a commit of the code), at status 1."""
        repo, r = scratch
        stand_in_the_start(monkeypatch)
        _write(repo, "src/gcpsig/a.py", "x = 2\n")
        _commit(repo, "Study 1's code moved after R")
        stand_in_unbuilt_producers(monkeypatch)
        out = tmp_path / "configs"
        out.mkdir()
        _write(repo, PREREG_REL, _header(r))
        _commit(repo, "record R")
        code = driver.main(
            ["--verdicts", str(verdict_dir), "--repo", str(repo), "--out-dir", str(out)]
        )
        assert code == 2 and list(out.iterdir()) == []


class TestTheDriverRunsGitReadOnly:
    def test_a_writing_subcommand_is_refused(self, scratch: tuple[Path, str]) -> None:
        repo, _ = scratch
        for sub in ("commit", "add", "reset", "checkout"):
            with pytest.raises(ValueError):
                driver._git(repo, sub)
        assert not {"commit", "add"} & driver.READ_ONLY_GIT

    def test_its_one_subprocess_call_is_behind_the_allow_list(self) -> None:
        tree = ast.parse(_PATH.read_text(encoding="utf-8"))
        calls = [
            (node, fn.name)
            for fn in ast.walk(tree)
            if isinstance(fn, ast.FunctionDef)
            for node in ast.walk(fn)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in ("subprocess", "os")
        ]
        assert [(c.func.attr, name) for c, name in calls] == [("run", "_git")]  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# The whole step, on this repository's HEAD
# ---------------------------------------------------------------------------


@pytest.fixture
def tied(verdict_dir: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """The all-pass directory tied to this repository's HEAD, which stands for R, the committed
    header read as recording it."""
    head, manifest = _aggregator_suite._tied_manifest()
    _aggregator_suite._tie_every_verdict(verdict_dir, manifest)
    monkeypatch.setattr(driver, "committed_registration", lambda _repo, commit="HEAD": head)
    stand_in_the_start(monkeypatch, head)
    return head


def _run(verdicts: Path, tmp_path: Path, head: str, *extra: str) -> tuple[int, Path]:
    """Run the step on this repository at ``head``, which the ``tied`` fixture's header names."""
    out = tmp_path / "configs"
    out.mkdir(exist_ok=True)
    code = driver.main(
        ["--verdicts", str(verdicts), "--repo", str(_ROOT), "--out-dir", str(out), *extra]
    )
    assert driver.committed_registration(_ROOT) == head
    return code, out


def _repo_state() -> tuple[str, str]:
    return _git(_ROOT, "rev-parse", "HEAD"), _git(_ROOT, "status", "--porcelain")


class TestTheWholeStep:
    def test_k_is_staged_and_printed(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        before = _repo_state()
        code, out = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        assert code == 0, printed
        registered, record = out / "registered.yaml", out / "calibration_lock_record.yaml"
        assert load_registered(registered) == compose_registered(verdict_dir, registration=tied)
        assert load_lock_record(record).registration_commit == tied
        # §11, check 1: the results page's snapshot "is fixed by its sha256 in the lock record";
        # the digest docs/phase1_diagnostics.md 2026-11-13 records for the page (review round 11).
        assert load_lock_record(record).published_snapshot_sha256 == (
            "e13d7abe3365296fc58679c2b7cf8635618e35f25e4632b91883fee2bd1cb064"
        )
        for path in (registered, record):
            assert hashlib.sha256(path.read_bytes()).hexdigest() in printed
        commits = [line for line in printed.splitlines() if "git commit" in line]
        assert len(commits) == 1 and str(registered) in commits[0] and str(record) in commits[0]
        assert _repo_state() == before  # nothing committed, nothing staged

    def test_without_the_battery_verdict_it_refuses_and_names_it(
        self, verdict_dir: Path, tied: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Every producer is built since 2026-12-05 (§9.4's battery the last): without the
        battery's lock-in verdict the step refuses at the composition, names it, and writes
        nothing."""
        (verdict_dir / "battery.json").unlink()
        code, out = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        assert code == 1
        assert list(out.iterdir()) == []
        assert "§9.4 battery (lock-in)" in printed

    def test_without_the_cells_verdict_it_refuses_and_writes_nothing(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§10's trigger reads §7.6's directional cells beside the curve: with every other value
        stood in, the step still refuses without their verdict, at the composition (status 1).
        Mirror: ``test_k_is_staged_and_printed``, the same directory with the verdict."""
        stand_in_unbuilt_producers(monkeypatch)
        (verdict_dir / "directional_cells_trigger.json").unlink()
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1 and list(out.iterdir()) == []

    def test_the_staged_file_registers_the_cells_reading(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A cell that fires (2⁻⁵ < 0.05) registers Bonferroni in K's file, through the step."""
        stand_in_unbuilt_producers(monkeypatch)
        path = verdict_dir / "directional_cells_trigger.json"
        manifest = json.loads(path.read_text())["import_manifest"]
        firing = passing_cells_envelope(firing={"push_0.1": 5})
        firing["import_manifest"] = manifest
        path.write_text(json.dumps(firing))
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0
        assert load_registered(out / "registered.yaml").test_b_family_wise == "bonferroni"

    def test_a_gate_that_blocks_refuses_and_writes_nothing(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.8.1's verdict missing blocks lock-in (§10); the values still compose."""
        stand_in_unbuilt_producers(monkeypatch)
        (verdict_dir / "pseudorandom.json").unlink()
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1
        assert list(out.iterdir()) == []

    def test_a_verdict_off_r_refuses(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The gate runs with R: a verdict whose manifest names other code is refused."""
        stand_in_unbuilt_producers(monkeypatch)
        path = verdict_dir / "xor_ablation.json"
        doc = json.loads(path.read_text())
        doc["import_manifest"]["clean"] = False
        path.write_text(json.dumps(doc))
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1 and list(out.iterdir()) == []

    def test_a_file_of_k_already_there_is_kept_and_refused(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        out = tmp_path / "configs"
        out.mkdir()
        (out / "calibration_lock_record.yaml").write_text("kept\n", encoding="utf-8")
        code, _ = _run(verdict_dir, tmp_path, tied)
        assert code == 2
        assert (out / "calibration_lock_record.yaml").read_text(encoding="utf-8") == "kept\n"
        assert not (out / "registered.yaml").exists()

    def test_a_draft_pre_registration_refuses(
        self, verdict_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The real one: until it records R, K cannot come."""
        stand_in_unbuilt_producers(monkeypatch)
        stand_in_the_start(monkeypatch)
        out = tmp_path / "configs"
        out.mkdir()
        code = driver.main(
            ["--verdicts", str(verdict_dir), "--repo", str(_ROOT), "--out-dir", str(out)]
        )
        assert code == 2 and list(out.iterdir()) == []


class TestTheEpochCountThroughTheStep:
    """§9.5's E through ``main`` with no stand-in (2026-12-07): the real producer reads the planted
    real verdict, tied to HEAD as R like every other verdict of the directory. Oracle: the E its
    checks select under §9.5's rule, worked out by hand (``e_calibration_records``: 3). Each refusal
    changes E's verdict alone, the passing step its control."""

    def _rewrite_e(self, verdict_dir: Path, change: Any) -> None:
        path = verdict_dir / e_calibration_records.FILE
        doc = json.loads(path.read_text())
        change(doc)
        path.write_text(json.dumps(doc))

    def test_k_registers_the_e_the_real_run_selects(
        self, verdict_dir: Path, tied: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0, capsys.readouterr().out
        registered = load_registered(out / "registered.yaml")
        assert registered.era_check.epoch_count == e_calibration_records.SELECTED == 3

    def test_a_pilot_s_verdict_refuses_and_writes_nothing(
        self, verdict_dir: Path, tied: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._rewrite_e(verdict_dir, lambda d: d["result"].update(kind="pilot"))
        code, out = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        assert code == 1 and list(out.iterdir()) == []
        assert "era_check.epoch_count: failing" in printed

    def test_a_verdict_off_r_refuses_and_writes_nothing(
        self, verdict_dir: Path, tied: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._rewrite_e(
            verdict_dir,
            lambda d: d["import_manifest"]["files"].update(
                {"src/gcpsig/supervised/test_b.py": "0" * 40}
            ),
        )
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1 and list(out.iterdir()) == []
        assert "era_check.epoch_count: failing" in capsys.readouterr().out

    def test_an_out_of_reach_plant_refuses_as_undecided(
        self, verdict_dir: Path, tied: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Q6's outcome goes back to the owner: the step names it undecided and writes no E."""
        manifest = json.loads((verdict_dir / e_calibration_records.FILE).read_text())
        doc = e_calibration_records.envelope(reachable=False)
        doc["import_manifest"] = manifest["import_manifest"]
        e_calibration_records.write(verdict_dir, doc)
        code, out = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        assert code == 1 and list(out.iterdir()) == []
        assert "era_check.epoch_count: undecided" in printed

    @pytest.mark.parametrize(
        ("adopting", "selection", "selected"),
        [
            (e_calibration_records.ADOPTING_NONE, e_calibration_records.SELECTION_NONE, None),
            (
                e_calibration_records.ADOPTING_SMALLEST,
                e_calibration_records.SELECTION_SMALLEST,
                6,
            ),
        ],
        ids=["the largest difference 0", "the largest 1/4, the smallest positive"],
    )
    def test_no_e_separating_the_archives_refuses_as_undecided(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        adopting: Any,
        selection: Any,
        selected: int | None,
    ) -> None:
        """§9.5 (amendment 2026-12-07, third entry): no E whose difference is above zero goes back
        to the owner, and the step writes no E. Its control, at the boundary, registers the E
        that the smallest positive difference the rates allow selects."""
        manifest = json.loads((verdict_dir / e_calibration_records.FILE).read_text())
        doc = e_calibration_records.envelope(adopting=adopting, selection=selection)
        doc["import_manifest"] = manifest["import_manifest"]
        e_calibration_records.write(verdict_dir, doc)
        code, out = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        if selected is None:
            assert code == 1 and list(out.iterdir()) == []
            assert "era_check.epoch_count: undecided" in printed
        else:
            assert code == 0, printed
            assert load_registered(out / "registered.yaml").era_check.epoch_count == selected


class TestTheGateReadsWhatIsStaged:
    """``stage_k`` runs the gate on the two files it wrote, so a file that differs from what the
    producers give, or a record that differs from the directory, is refused (cause ``"gate"``)."""

    def test_a_staged_registered_yaml_off_its_producers_is_refused(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        real = driver.write_registered

        def tampered(values: Any, path: Path) -> None:
            real(dataclasses.replace(values, c_phi=1.0), path)

        monkeypatch.setattr(driver, "write_registered", tampered)
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, tmp_path, tied)
        assert refused.value.cause == "gate"
        assert list(tmp_path.glob("*.yaml")) == []

    def test_a_staged_record_off_the_directory_is_refused(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        real = driver.build_lock_record

        def short(directory: Path, *, registration: str) -> Any:
            record = real(directory, registration=registration)
            return dataclasses.replace(record, verdicts=record.verdicts[1:])

        monkeypatch.setattr(driver, "build_lock_record", short)
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, tmp_path, tied)
        assert refused.value.cause == "gate"

    def test_a_file_of_k_present_is_refused_before_the_gate_runs(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        (tmp_path / "registered.yaml").write_text("kept\n", encoding="utf-8")

        def no_gate(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("the gate ran")

        monkeypatch.setattr(driver, "aggregate_verdicts", no_gate)
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, tmp_path, tied)
        assert refused.value.cause == "k-exists"
        assert (tmp_path / "registered.yaml").read_text(encoding="utf-8") == "kept\n"

    def test_a_file_that_appears_during_the_gate_is_kept_and_nothing_else_is_left(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        real = driver.aggregate_verdicts

        def racing(*args: Any, **kwargs: Any) -> Any:
            (tmp_path / "calibration_lock_record.yaml").write_text("raced\n", encoding="utf-8")
            return real(*args, **kwargs)

        monkeypatch.setattr(driver, "aggregate_verdicts", racing)
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, tmp_path, tied)
        assert refused.value.cause == "k-appeared"
        assert (tmp_path / "calibration_lock_record.yaml").read_text(encoding="utf-8") == "raced\n"
        assert not (tmp_path / "registered.yaml").exists()


# ---------------------------------------------------------------------------
# The gate's demotions, written beside K for the post-lock outcome report
# ---------------------------------------------------------------------------


def _demoting_directory(verdict_dir: Path) -> None:
    """§6.8.3's verdict deleted: a pass-through gate that demotes outcomes without blocking."""
    (verdict_dir / "xor_ablation.json").unlink()


def _rewrite_tied(path: Path, envelope: dict[str, Any]) -> None:
    """Replace a verdict of the tied directory, keeping the import manifest that ties it to R."""
    manifest = json.loads(path.read_text())["import_manifest"]
    path.write_text(json.dumps({**envelope, "import_manifest": manifest}))


def _failing_mask_validation(verdict_dir: Path, *, battery_agrees: bool) -> None:
    """§6.9.9's validation failing (the instrumental tier at 300 of 400 sets), with the battery
    verdict ``decide`` writes for it, its lock reading the new file (re-composed through the
    driver, its import manifest kept), or the passing one, whose lock read the file replaced."""
    _rewrite_tied(
        verdict_dir / "mask_family_validation.json",
        mask_family_records.envelope(instrumental=300),
    )
    if battery_agrees:
        battery_records.retie(verdict_dir)


class TestTheGatesDemotions:
    """Oracle: the lock-in gate itself, run here on the K files the step staged
    (:func:`aggregate_verdicts` with R and the record), whose four fields the file must carry; and
    the Lock-in clause's "K adds registered.yaml and the record, and nothing else"."""

    def test_the_file_carries_the_gates_four_fields_tied_to_r_and_the_record(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.controls.runners.aggregator import aggregate_verdicts
        from gcpsig.supervised.lock_in_demotions import read_lock_in_demotions

        stand_in_unbuilt_producers(monkeypatch)
        _demoting_directory(verdict_dir)
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0
        registered, record = out / "registered.yaml", out / "calibration_lock_record.yaml"
        gate = aggregate_verdicts(verdict_dir, registered, registration=tied, lock_record=record)
        assert gate.lock_in_permitted and gate.demoted_by  # the fixture demotes, and permits
        path = driver.default_demotions_path(verdict_dir)
        assert path == verdict_dir.resolve().parent / "lock_in_demotions.json"
        read = read_lock_in_demotions(path, registration=tied, lock_record=record)
        assert read.lock_in_permitted is True
        assert dict(read.reachable_outcomes) == gate.reachable_outcomes
        assert {o: list(r) for o, r in read.unreachable_outcomes.items()} == {
            o: list(r) for o, r in gate.unreachable_outcomes.items()
        }
        assert dict(read.demoted_by) == gate.demoted_by
        assert dict(read.demoted_tests) == gate.demoted_tests == {}
        # §6.8.3's row demotes no phase (§10: only a phase's own Type-I calibration does).
        assert dict(read.demoted_phases) == gate.demoted_phases == {}
        assert read.lock_record_sha256 == hashlib.sha256(record.read_bytes()).hexdigest()
        # Since 2026-12-06 the file states the gate's standing for 7, 9 and 10, which an outcome
        # §7.7's rules 1 to 3 attribute takes (fork B): §6.8.4's row names none of them, so each
        # is reachable; until then each was held with no control named.
        assert {7, 9, 10} <= set(read.reachable_outcomes)
        assert set(read.unreachable_outcomes) == set(read.demoted_by) == {1, 4, 6, 12}

    def test_a_failed_6_9_9_validation_is_carried_to_the_file(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§10 demotes §6.9.9 on its validation's shortfall, and lock-in proceeds: K is staged, and
        the file the composer and the drafter read carries the gate's test demotion. Mirror:
        ``test_the_file_carries_the_gates_four_fields_tied_to_r_and_the_record``, no test demoted."""
        from gcpsig.controls.runners.aggregator import aggregate_verdicts
        from gcpsig.controls.runners.mask_family_validation import CONTROL_ID
        from gcpsig.supervised.lock_in_demotions import read_lock_in_demotions

        stand_in_unbuilt_producers(monkeypatch)
        _failing_mask_validation(verdict_dir, battery_agrees=True)
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0
        registered, record = out / "registered.yaml", out / "calibration_lock_record.yaml"
        gate = aggregate_verdicts(verdict_dir, registered, registration=tied, lock_record=record)
        assert gate.demoted_tests == {"§6.9.9": (CONTROL_ID,)}
        read = read_lock_in_demotions(
            driver.default_demotions_path(verdict_dir), registration=tied, lock_record=record
        )
        assert dict(read.demoted_tests) == gate.demoted_tests
        assert {t: list(r) for t, r in read.demoted_test_reasons.items()} == (
            gate.demoted_test_reasons
        )
        assert "§6.9.9" not in load_registered(registered).battery.surviving_tests

    @pytest.mark.parametrize(
        ("change", "phase", "key"),
        [
            ("6.8.1-phase5", "Phase 5", "§6.8.1.phase5"),
            ("6.8.2-phase5", "Phase 5", "§6.8.2.phase5"),
            ("6.8.5a", "Phase 4", "phase4_enrichment_control.type_i"),
            ("6.8.5-missing", "Phase 4", "phase4_enrichment_control.type_i"),
        ],
    )
    def test_a_phase_the_gate_demotes_is_carried_to_the_file_and_drafted(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        change: str,
        phase: str,
        key: str,
    ) -> None:
        """§10: "the Phase-5 arms of §6.8.1 and §6.8.2 demote Phase 5 [...], and §6.8.5(a) does the
        same for Phase 4"; a missing §6.8.5 verdict is read as a failed one (amendment 2026-09-25,
        sixth entry). Lock-in proceeds, K is staged, the file carries the gate's phase demotion, and
        the drafts state it in the failing control's entry, which passes the log's two gates. Mirror:
        ``test_the_file_carries_the_gates_four_fields_tied_to_r_and_the_record`` (§6.8.3's row, no
        phase)."""
        from gcpsig.audit import amendments as amendments_gate
        from gcpsig.audit import measurement_cascade
        from gcpsig.controls.runners.aggregator import (
            PHASE4_ENRICHMENT_CONTROL_ID,
            aggregate_verdicts,
        )
        from gcpsig.controls.runners.null_stream import (
            PSEUDORANDOM_CONTROL_ID,
            SHUFFLED_EVENT_CONTROL_ID,
        )
        from gcpsig.supervised.lock_in_demotions import read_lock_in_demotions
        from tests.controls.runners import null_records
        from tests.supervised.test_demotion_drafts import _locked_prereg

        stand_in_unbuilt_producers(monkeypatch)
        if change == "6.8.1-phase5":
            failing = null_records.envelope(PSEUDORANDOM_CONTROL_ID, excess={"p5_period_p": 12})
            _rewrite_tied(verdict_dir / "pseudorandom.json", failing)
        elif change == "6.8.2-phase5":
            failing = null_records.envelope(
                SHUFFLED_EVENT_CONTROL_ID,
                echo=null_records.SHUFFLED_ECHO,
                excess={"p5_period_p": 12},
            )
            _rewrite_tied(verdict_dir / "shuffled_event.json", failing)
        elif change == "6.8.5a":
            failing = _aggregator_suite._envelope(
                PHASE4_ENRICHMENT_CONTROL_ID,
                _aggregator_suite._phase4_enrichment_result(type_i_passed=False),
            )
            _rewrite_tied(verdict_dir / "phase4_enrichment_control.json", failing)
        else:
            (verdict_dir / "phase4_enrichment_control.json").unlink()
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0
        registered, record = out / "registered.yaml", out / "calibration_lock_record.yaml"
        gate = aggregate_verdicts(verdict_dir, registered, registration=tied, lock_record=record)
        assert gate.lock_in_permitted and gate.demoted_phases == {phase: (key,)}
        read = read_lock_in_demotions(
            driver.default_demotions_path(verdict_dir), registration=tied, lock_record=record
        )
        assert dict(read.demoted_phases) == gate.demoted_phases
        assert {p: list(r) for p, r in read.demoted_phase_reasons.items()} == {
            p: list(r) for p, r in gate.demoted_phase_reasons.items()
        }
        drafts = TestTheDrafts._drafts(verdict_dir)
        entries = amendments_gate.load_entries(drafts)
        (entry,) = [e for e in entries if f"`{key}`" in e.heading]
        assert entry.heading.endswith(f"and {phase} is demoted")
        assert f"**Phase demoted:** {phase}, to exploratory supplementary analysis" in entry.body
        assert ("Phases 3 and 5" in entry.body) is (phase == "Phase 4")
        assert "whether the failure also demotes a phase" not in drafts.read_text()
        others = [e for e in entries if e is not entry]
        assert all("**Phase demoted:** none." in e.body for e in others)
        assert amendments_gate.check_all(drafts, _locked_prereg(tmp_path, "2026-01-01")) == []
        assert measurement_cascade.check_all(drafts) == []

    def test_a_battery_verdict_keeping_a_demoted_6_9_9_refuses_k(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """registered.yaml would lock §6.9.9 among the surviving tests while the gate demotes it:
        the step refuses at the gate (status 1) and writes nothing."""
        stand_in_unbuilt_producers(monkeypatch)
        _failing_mask_validation(verdict_dir, battery_agrees=False)
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1 and list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()

    def test_it_is_neither_a_file_of_k_nor_in_the_verdict_directory(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """K's directory holds its two files and nothing else, and the gate, re-run after the step
        with the record, still reads the verdict directory as the record pins it."""
        from gcpsig.controls.runners.aggregator import aggregate_verdicts

        stand_in_unbuilt_producers(monkeypatch)
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0
        assert sorted(p.name for p in out.iterdir()) == [
            "calibration_lock_record.yaml",
            "registered.yaml",
        ]
        assert driver.default_demotions_path(verdict_dir).is_file()
        assert not any(p.name == "lock_in_demotions.json" for p in verdict_dir.iterdir())
        again = aggregate_verdicts(
            verdict_dir,
            out / "registered.yaml",
            registration=tied,
            lock_record=out / "calibration_lock_record.yaml",
        )
        assert again.lock_in_permitted, again.lock_in_failure_reasons

    def test_it_goes_where_demotions_names_and_is_printed(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        elsewhere = tmp_path / "results" / "k.json"
        elsewhere.parent.mkdir()
        code, _ = _run(verdict_dir, tmp_path, tied, "--demotions", str(elsewhere))
        printed = capsys.readouterr().out
        assert code == 0 and elsewhere.is_file()
        assert not driver.default_demotions_path(verdict_dir).exists()
        assert hashlib.sha256(elsewhere.read_bytes()).hexdigest() in printed

    def test_a_demotions_file_already_there_is_kept_and_refused(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Refused before the gate runs, at status 2, with K's files unwritten. The mirror is
        ``test_the_file_carries_the_gates_four_fields_tied_to_r_and_the_record``."""
        stand_in_unbuilt_producers(monkeypatch)
        path = driver.default_demotions_path(verdict_dir)
        path.write_text("kept\n", encoding="utf-8")

        def no_gate(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("the gate ran")

        monkeypatch.setattr(driver, "aggregate_verdicts", no_gate)
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, tmp_path / "configs", tied)
        assert (refused.value.code, refused.value.cause) == (2, "demotions-exists")
        assert path.read_text(encoding="utf-8") == "kept\n"
        out = tmp_path / "configs"
        assert not out.exists() or list(out.iterdir()) == []

    def test_a_refused_gate_writes_no_demotions(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        (verdict_dir / "pseudorandom.json").unlink()
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1 and list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()

    def test_a_demotions_file_appearing_during_the_gate_leaves_nothing_of_the_step(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        real = driver.aggregate_verdicts
        path = driver.default_demotions_path(verdict_dir)

        def racing(*args: Any, **kwargs: Any) -> Any:
            path.write_text("raced\n", encoding="utf-8")
            return real(*args, **kwargs)

        monkeypatch.setattr(driver, "aggregate_verdicts", racing)
        out = tmp_path / "configs"
        out.mkdir()
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, out, tied)
        assert refused.value.cause == "k-appeared"
        assert path.read_text(encoding="utf-8") == "raced\n"
        assert list(out.iterdir()) == []


# ---------------------------------------------------------------------------
# The drafts: §10 records each demotion in docs/amendments.md (2026-12-06)
# ---------------------------------------------------------------------------


class TestTheDrafts:
    """The K step drafts the log entries for the gate's demotions beside the demotions file, and
    never writes the log. Oracles: §10's bullets (each demotion "is recorded in
    ``docs/amendments.md``"), the drafter's unit (one entry per failing control or demoted test),
    and the log's two gates, run on the file K wrote. Each guard through ``stage_k`` or ``main``.
    """

    DATE = "2026-12-06"

    @staticmethod
    def _drafts(verdict_dir: Path) -> Path:
        return Path(
            driver.default_demotions_path(verdict_dir).parent / driver.LOCK_IN_DEMOTION_DRAFTS_FILE
        )

    def test_k_writes_one_draft_a_demotion_and_names_it(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """§6.8.3's verdict deleted and §6.9.9's validation failing: one control and one test, so two
        drafts, each passing the log's two gates, and the file is named with its sha256."""
        from gcpsig.audit import amendments as amendments_gate
        from gcpsig.audit import measurement_cascade
        from tests.supervised.test_demotion_drafts import _locked_prereg

        stand_in_unbuilt_producers(monkeypatch)
        _demoting_directory(verdict_dir)
        _failing_mask_validation(verdict_dir, battery_agrees=True)
        before = hashlib.sha256((_ROOT / "docs" / "amendments.md").read_bytes()).hexdigest()
        code, _ = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        assert code == 0, printed
        drafts = self._drafts(verdict_dir)
        entries = amendments_gate.load_entries(drafts)
        assert len(entries) == 2
        assert "§6.9.9" in entries[1].heading and "§6.9.9" not in entries[0].heading
        assert amendments_gate.check_all(drafts, _locked_prereg(tmp_path, "2026-01-01")) == []
        assert measurement_cascade.check_all(drafts) == []
        assert hashlib.sha256(drafts.read_bytes()).hexdigest() in printed
        after = hashlib.sha256((_ROOT / "docs" / "amendments.md").read_bytes()).hexdigest()
        assert after == before

    def test_with_nothing_demoted_the_drafts_say_so(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.audit import amendments as amendments_gate

        stand_in_unbuilt_producers(monkeypatch)
        staged = driver.stage_k(verdict_dir, tmp_path, tied, drafted_on=self.DATE)
        assert staged.drafts == self._drafts(verdict_dir)
        assert amendments_gate.load_entries(staged.drafts) == []

    def test_a_drafts_file_already_there_is_kept_and_refused(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Refused before the gate, at status 2, nothing written."""
        stand_in_unbuilt_producers(monkeypatch)
        drafts = self._drafts(verdict_dir)
        drafts.write_text("kept\n", encoding="utf-8")

        def no_gate(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("the gate ran")

        monkeypatch.setattr(driver, "aggregate_verdicts", no_gate)
        out = tmp_path / "configs"
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, out, tied)
        assert (refused.value.code, refused.value.cause) == (2, "drafts-exists")
        assert drafts.read_text(encoding="utf-8") == "kept\n"
        assert not out.exists() or list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()

    def test_the_log_named_as_the_drafts_is_refused_and_unchanged(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Through ``main`` with the repository's own log, and through ``stage_k`` with a log that
        does not exist yet, which only the path comparison can refuse: without it the step would
        fail later, at drafting, with another cause."""
        stand_in_unbuilt_producers(monkeypatch)
        log = _ROOT / "docs" / "amendments.md"
        before = hashlib.sha256(log.read_bytes()).hexdigest()
        code, out = _run(verdict_dir, tmp_path, tied, "--drafts", str(log))
        assert code == 2 and list(out.iterdir()) == []
        assert hashlib.sha256(log.read_bytes()).hexdigest() == before
        fresh = tmp_path / "fresh_log.md"
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, tmp_path / "k", tied, drafts=fresh, amendments=fresh)
        assert (refused.value.code, refused.value.cause) == (2, "drafts-exists")
        assert not fresh.exists()

    def test_a_log_the_drafter_cannot_number_refuses_and_leaves_nothing(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An ordinal the drafter does not know on the drafts' date: refused at status 2, after the
        gate, with none of the four files left."""
        stand_in_unbuilt_producers(monkeypatch)
        log = tmp_path / "log.md"
        log.write_text(f"## {self.DATE} (zillionth entry) — x\n", encoding="utf-8")
        out = tmp_path / "configs"
        out.mkdir()
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, out, tied, drafted_on=self.DATE, amendments=log)
        assert (refused.value.code, refused.value.cause) == (2, "drafts")
        assert list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()
        assert not self._drafts(verdict_dir).exists()

    def test_a_drafts_file_appearing_during_the_gate_leaves_nothing_of_the_step(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        real = driver.aggregate_verdicts
        drafts = self._drafts(verdict_dir)

        def racing(*args: Any, **kwargs: Any) -> Any:
            drafts.write_text("raced\n", encoding="utf-8")
            return real(*args, **kwargs)

        monkeypatch.setattr(driver, "aggregate_verdicts", racing)
        out = tmp_path / "configs"
        out.mkdir()
        with pytest.raises(driver.KRefused) as refused:
            driver.stage_k(verdict_dir, out, tied)
        assert refused.value.cause == "k-appeared"
        assert drafts.read_text(encoding="utf-8") == "raced\n"
        assert list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()

    def test_a_battery_test_demoted_for_power_reaches_the_file_and_the_drafts(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§9.4's battery verdict demoting §6.9.2, composed through its driver from rows (below 80%,
        and one ladder step asks more contributing eggs than the geometry holds): K's
        registered.yaml leaves §6.9.2 out, the demotions file carries it under its own key, and one
        draft names it."""
        from gcpsig.audit import amendments as amendments_gate
        from gcpsig.controls.runners.aggregator import battery_test_key
        from gcpsig.supervised.lock_in_demotions import read_lock_in_demotions

        stand_in_unbuilt_producers(monkeypatch)
        manifest = json.loads((verdict_dir / "battery.json").read_text())["import_manifest"]
        battery_records.write(verdict_dir, "§6.9.2", manifest=manifest)
        out = tmp_path / "configs"
        out.mkdir()
        staged = driver.stage_k(verdict_dir, out, tied, drafted_on=self.DATE)
        assert "§6.9.2" not in load_registered(staged.registered).battery.surviving_tests
        read = read_lock_in_demotions(
            staged.demotions, registration=tied, lock_record=staged.record
        )
        assert dict(read.demoted_tests) == {"§6.9.2": (battery_test_key("§6.9.2"),)}
        (entry,) = amendments_gate.load_entries(staged.drafts)
        assert "§6.9.2" in entry.heading


# ---------------------------------------------------------------------------
# §9.4's four keys, through the step, on battery verdicts the gate re-derives (2026-12-06)
# ---------------------------------------------------------------------------


class TestTheBatteryKeysThroughTheStep:
    """K's registered.yaml locks §9.4's four battery keys from the battery verdict. The deposit and
    its re-derivation (2026-12-06) change what the gate checks, not what K writes: for the same
    verdict, the four keys are the verdict's four fields, as the writer read them before.

    Oracles: each record set's outcome as §9.4 gives it (``test_battery_rederive.STATED``, stated
    from the protocol on counts chosen by hand), and the verdict's own four fields, which the
    writer copies unchanged. Every case runs ``main``, the step's entry point, on the all-pass
    directory tied to HEAD with the battery verdict replaced by the record set's, composed through
    its driver and tied to the same R (its manifest kept). Mirror: a tampered verdict, which the
    gate refuses and K does not write (below).
    """

    @staticmethod
    def _install(verdict_dir: Path, spec: str) -> dict[str, Any]:
        manifest = json.loads((verdict_dir / "battery.json").read_text())["import_manifest"]
        result: dict[str, Any] = battery_records.write(verdict_dir, spec, manifest=manifest)[
            "result"
        ]
        return result

    @pytest.mark.parametrize("spec", ["passing", *sorted(STATED)])
    def test_the_four_keys_are_the_stated_verdict_s(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        spec: str,
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        result = self._install(verdict_dir, spec)
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 0, capsys.readouterr().out
        battery = load_registered(out / "registered.yaml").battery
        if spec == "passing":
            # The all-pass directory's values, as the writer's stand-ins gave them before the
            # producers were built (2026-12-05): unchanged by the deposit.
            fallback, rate, surviving, minimums = False, 0.078, ALL_TESTS, dict(PROVISIONAL)
        else:
            fallback, rate, surviving, minimums, _ = STATED[spec]
        assert battery == Battery(
            fallback_adopted=fallback,
            joint_false_positive_rate=rate,
            surviving_tests=tuple(surviving),
            minimums=BatteryMinimums(**minimums),
        )
        assert dataclasses.asdict(battery) == {
            "fallback_adopted": result["fallback_adopted"],
            "joint_false_positive_rate": result["joint_false_positive_rate"],
            "surviving_tests": tuple(result["surviving_tests"]),
            "minimums": result["minimums"],
        }

    @pytest.mark.parametrize("tamper", ["outcome", "rules"])
    def test_a_battery_verdict_that_does_not_re_derive_refuses_and_writes_nothing(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        tamper: str,
    ) -> None:
        """§6.9.4 demoted for power, set surviving by hand in its outcomes and surviving tests
        alike (refused at the gate), or the echoed power target edited (refused at the writer
        first): the step exits 1 and writes neither file of K."""
        stand_in_unbuilt_producers(monkeypatch)
        self._install(verdict_dir, "§6.9.4")
        path = verdict_dir / "battery.json"
        doc = json.loads(path.read_text())
        if tamper == "outcome":
            doc["result"]["outcomes"]["§6.9.4"] = "survives"
            doc["result"]["surviving_tests"] = list(ALL_TESTS)
        else:
            doc["result"]["rules"]["power_target"] = 0.75
        path.write_text(json.dumps(doc))
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 1
        assert list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()

    @pytest.mark.parametrize(
        ("field", "value"), [("threshold", 4e-4), ("keep_floor", 2e-6), ("flip_floor", 2e-6)]
    )
    def test_a_battery_sized_at_another_reference_refuses_and_writes_nothing(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        field: str,
        value: float,
    ) -> None:
        """Review round 4, I1, the lens's probe through ``main``: the battery planned at the §9.2
        threshold or keep floor the fixture's lock once carried, 4e-4 and 2e-6, neither of which
        the directory's verdicts give, re-derives from its deposit and is tied to R. The step
        exited 0 and registered 2.5866e-4 and 4.53e-6 beside the battery's four values; it now
        exits 1 at the writer, naming each battery key, and writes neither file of K. Mirror:
        ``test_the_four_keys_are_the_stated_verdict_s[passing]``, the battery sized at them."""
        stand_in_unbuilt_producers(monkeypatch)
        manifest = json.loads((verdict_dir / "battery.json").read_text())["import_manifest"]
        read = battery_records.validation_read(verdict_dir)
        lock = battery_records.spec_lock(
            "passing", {**read, "path": battery_records.VALIDATION_FILE}, {field: value}
        )
        battery_records.install(
            verdict_dir,
            battery_records.compose(battery_records.spec_records("passing")[0], lock),
            manifest=manifest,
        )
        code, out = _run(verdict_dir, tmp_path, tied)
        printed = capsys.readouterr().out
        assert code == 1
        assert list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()
        for key in ("fallback_adopted", "joint_false_positive_rate", "surviving_tests", "minimums"):
            assert f"battery.{key}" in printed


# ---------------------------------------------------------------------------
# The code that runs: the start and end checks (review round 4, K2)
# ---------------------------------------------------------------------------


def _scratch_driver(repo: Path) -> Path:
    """The scratch repository with this step's script committed in it, as a checkout holds it."""
    _write(repo, "scripts/study1_lock_k.py", "# the K step\n")
    _commit(repo, "the K step")
    return repo / "scripts" / "study1_lock_k.py"


class TestTheCodeThatRuns:
    """The Lock-in clause: R "holds this document and all the analysis code", and K may differ
    from it "in nothing but those two files". The step's freeze check compares R with HEAD as
    committed, but the gate and the writer that decide K are the ``gcpsig`` the step imported. An
    uncommitted or untracked edit to ``src/`` or ``configs/`` passed the freeze check and ran, and
    a run whose ``gcpsig`` came from another checkout read one tree's commits and ran another's
    gate (review round 4, K2). The step now has the lock-time drivers' start and end checks.

    Oracles: git itself, on the scratch repository (:func:`scratch`) standing for the checkout the
    step runs from, with the real ``start_state`` and the real ``--repo`` tie pointed at it (this
    script and the ``gcpsig`` imported, both in it); whether the step reached R
    (``resolve_registration``, stubbed to record it), which tells the start check's refusal from
    any later one at the same status 2 (``docs/testing_instructions.md`` §2.6); and, for the end
    check, the files K would write. Mirror: the clean checkout reaches R."""

    @staticmethod
    def _point_at(monkeypatch: pytest.MonkeyPatch, repo: Path) -> list[Path]:
        """Run the real checks as if this script and the ``gcpsig`` it imported were ``repo``'s,
        and record each ``--repo`` the step goes on to read R from."""
        from gcpsig.controls.runners import _verdict

        script, code = repo / "scripts" / "study1_lock_k.py", repo / "src" / "gcpsig"
        monkeypatch.setattr(
            driver, "start_state", lambda _driver: _verdict.start_state(script, code_root=code)
        )
        monkeypatch.setattr(
            driver,
            "driver_repository_mismatch",
            lambda at: _verdict.driver_repository_mismatch(at, code_root=code),
        )
        reached: list[Path] = []

        def resolve(at: Path, given: str | None = None) -> str:
            reached.append(at)
            raise driver.KRefused(2, "registration-unread", ["stopped here"])

        monkeypatch.setattr(driver, "resolve_registration", resolve)
        return reached

    @pytest.mark.parametrize(
        ("rel", "text"),
        [
            (None, None),  # the mirror: a clean checkout
            ("src/gcpsig/a.py", "x = 2  # an uncommitted edit to Study 1's code\n"),
            ("src/gcpsig/shadow.py", "untracked = True\n"),
            ("configs/rotten.txt", "2\n"),
            ("configs/new_list.txt", "1\n"),
            ("scripts/study1_lock_k.py", "# the K step, edited\n"),
        ],
        ids=["clean", "tracked-src", "untracked-src", "tracked-config", "untracked-config", "self"],
    )
    def test_an_uncommitted_edit_is_refused_before_r_is_read(
        self,
        scratch: tuple[Path, str],
        verdict_dir: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        rel: str | None,
        text: str | None,
    ) -> None:
        """The lens's probe: ``freeze_failures`` reads committed trees only, so it is ``[]`` on
        each of these, and the step went on (review round 4, K2)."""
        repo, r = scratch
        _scratch_driver(repo)
        if rel is not None and text is not None:
            _write(repo, rel, text)
            assert driver.freeze_failures(repo, r) == []  # the hole the start check closes
        reached = self._point_at(monkeypatch, repo)
        out = tmp_path / "configs"
        out.mkdir()
        code = driver.main(
            ["--verdicts", str(verdict_dir), "--repo", str(repo), "--out-dir", str(out)]
        )
        assert code == 2 and list(out.iterdir()) == []
        assert reached == ([repo] if rel is None else [])
        if rel is not None:
            with pytest.raises(driver.KRefused) as refused:
                driver._start(repo)
            assert (refused.value.code, refused.value.cause) == (2, "unclean")

    def test_a_repo_other_than_the_imported_code_s_is_refused(
        self,
        scratch: tuple[Path, str],
        verdict_dir: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The real ``--repo`` tie, this suite's own ``gcpsig``, the start check stood in: a
        ``--repo`` that is not that checkout is refused; the checkout itself reaches R."""
        from gcpsig.controls.runners._verdict import code_repository

        repo, _ = scratch
        own = code_repository()
        assert own is not None and own != repo.resolve()
        monkeypatch.setattr(driver, "start_state", lambda _driver: "c" * 40)
        reached: list[Path] = []

        def resolve(at: Path, given: str | None = None) -> str:
            reached.append(at)
            raise driver.KRefused(2, "registration-unread", ["stopped here"])

        monkeypatch.setattr(driver, "resolve_registration", resolve)
        out = tmp_path / "configs"
        out.mkdir()
        for at in (repo, own):
            code = driver.main(
                ["--verdicts", str(verdict_dir), "--repo", str(at), "--out-dir", str(out)]
            )
            assert code == 2 and list(out.iterdir()) == []
        assert reached == [own]
        with pytest.raises(driver.KRefused) as refused:
            driver._start(repo)
        assert (refused.value.code, refused.value.cause) == (2, "repo-elsewhere")

    def test_code_that_moved_while_the_gate_ran_writes_nothing(
        self,
        verdict_dir: Path,
        tied: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The end check runs on the commit the start check named, after the gate and before any
        file is written. Mirror: ``TestTheWholeStep.test_k_is_staged_and_printed``, where it
        passes, the same directory."""
        stand_in_unbuilt_producers(monkeypatch)
        checked: list[str] = []

        def moved(commit: str, _driver: Path) -> None:
            checked.append(commit)
            raise RuntimeError("HEAD moved")

        monkeypatch.setattr(driver, "unmoved", moved)
        code, out = _run(verdict_dir, tmp_path, tied)
        assert code == 2
        assert checked == [tied]
        assert list(out.iterdir()) == []
        assert not driver.default_demotions_path(verdict_dir).exists()
        with pytest.raises(driver.KRefused) as refused:
            driver._end_check(tied)
        assert (refused.value.code, refused.value.cause) == (2, "moved")

    def test_a_moved_checkout_is_what_the_real_end_check_refuses(
        self, scratch: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The real ``unmoved`` on the scratch checkout: nothing moved passes, an edit landing
        after the start refuses."""
        from gcpsig.controls.runners import _verdict

        repo, _ = scratch
        script, code = _scratch_driver(repo), repo / "src" / "gcpsig"
        monkeypatch.setattr(
            driver, "unmoved", lambda c, _d: _verdict.unmoved(c, script, code_root=code)
        )
        commit = _verdict.start_state(script, code_root=code)
        driver._end_check(commit)
        _write(repo, "configs/rotten.txt", "edited while the gate ran\n")
        with pytest.raises(driver.KRefused) as refused:
            driver._end_check(commit)
        assert refused.value.cause == "moved"
