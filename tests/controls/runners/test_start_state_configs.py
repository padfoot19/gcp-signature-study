"""A run's start check reads ``configs/`` clean, as it reads ``src/`` and its driver.

``start_state`` (``gcpsig.controls.runners._verdict``) refused a dirty ``src/`` or driver and read
``configs/`` not at all, so an uncommitted edit to the event-window override table or to GCP's
error list was read by a real run whose record named a clean commit (the main-set outcome
composer's build, 2026-12-04, piece 5). Files ignored there by design are not read.

Oracles: real repositories built here, read by git itself; and, through a real driver's entry
point, ``scripts/study1_phase3_run.py`` run as a program from a scratch repository holding this
repository's ``src/``, ``configs/`` and that driver, committed. Its two refusals end at different
statuses (``docs/testing_instructions.md`` §2.6): the start check's at 1, before the Phase-1 hold;
the hold's at 3, which a clean tree reaches, since no Phase-1 verdict is given.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gcpsig.controls.runners import _verdict
from gcpsig.controls.runners._verdict import start_state, unmoved
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[3]
_IDENT = ["-c", "user.name=t", "-c", "user.email=t@t"]


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *_IDENT, *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def _repo(root: Path) -> tuple[Path, Path]:
    """A repository with a module under ``src/``, a driver under ``scripts/`` and a config,
    committed, and ``configs/exploratory.yaml`` ignored as this repository ignores it."""
    code = root / "src" / "pkg"
    code.mkdir(parents=True)
    (code / "mod.py").write_text("x = 1\n")
    driver = root / "scripts" / "driver.py"
    driver.parent.mkdir()
    driver.write_text("print(1)\n")
    (root / "configs").mkdir()
    (root / "configs" / "event_window_overrides.json").write_text("{}\n")
    (root / ".gitignore").write_text(".venv/\n__pycache__/\nconfigs/exploratory.yaml\n")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "t")
    return code, driver


class TestTheStartCheckReadsConfigs:
    def test_a_clean_checkout_starts(self, tmp_path: Path) -> None:
        code, driver = _repo(tmp_path / "a")
        assert start_state(driver, code_root=code) == _git(code, "rev-parse", "HEAD")

    @pytest.mark.parametrize("edit", ["tracked", "untracked"])
    def test_an_uncommitted_config_is_refused(self, tmp_path: Path, edit: str) -> None:
        code, driver = _repo(tmp_path / "a")
        configs = tmp_path / "a" / "configs"
        if edit == "tracked":  # the override table, edited and not committed
            (configs / "event_window_overrides.json").write_text('{"1": {}}\n')
        else:  # a new error list beside it, never committed
            (configs / "rotten_eggs.json").write_text("[]\n")
        with pytest.raises(RuntimeError):
            start_state(driver, code_root=code)

    def test_a_file_ignored_there_by_design_is_not_read(self, tmp_path: Path) -> None:
        """The mirror: ``configs/exploratory.yaml`` is ignored, so writing it moves nothing."""
        code, driver = _repo(tmp_path / "a")
        (tmp_path / "a" / "configs" / "exploratory.yaml").write_text("c_phi: 2.0\n")
        assert start_state(driver, code_root=code) == _git(code, "rev-parse", "HEAD")

    def test_a_config_edited_after_the_start_refuses_the_record(self, tmp_path: Path) -> None:
        code, driver = _repo(tmp_path / "a")
        head = start_state(driver, code_root=code)
        unmoved(head, driver, code_root=code)  # nothing moved, nothing refused
        (tmp_path / "a" / "configs" / "event_window_overrides.json").write_text('{"2": {}}\n')
        with pytest.raises(RuntimeError):
            unmoved(head, driver, code_root=code)


class TestTheEndCheckAsksAgain:
    """A slow disk at the end of a task is not moved code.

    On 2026-12-07 six tasks on one Atlas node computed their replicates and were refused, because
    ``git status`` gave no answer within its 30 s. Oracles: the incident's shape, ``git status``
    silent in a real repository whose code did not move; and its mirrors, a git that never answers
    and code that did move, which are still refused.
    """

    @staticmethod
    def _silent(monkeypatch: pytest.MonkeyPatch, times: int) -> list[str]:
        """Make the next ``times`` ``git status`` calls give no answer; return the calls made."""
        real, asked = _verdict._git, list[str]()

        def git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
            if args[0] == "status":
                asked.append(args[0])
                if len(asked) <= times:
                    return None
            return real(args, cwd)

        monkeypatch.setattr(_verdict, "_git", git)
        monkeypatch.setattr(
            _verdict, "_GIT_RETRY_WAITS", tuple(0.0 for _ in _verdict._GIT_RETRY_WAITS)
        )
        return asked

    def test_the_waits_are_real_and_bounded(self) -> None:
        """Spread over minutes, as a loaded disk needs, and short of any job's walltime."""
        assert 60 <= sum(_verdict._GIT_RETRY_WAITS) <= 600

    def test_one_late_answer_keeps_the_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        code, driver = _repo(tmp_path / "a")
        head = start_state(driver, code_root=code)
        asked = self._silent(monkeypatch, 1)
        unmoved(head, driver, code_root=code)
        assert len(asked) == 2

    def test_a_git_that_never_answers_refuses_the_record(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        code, driver = _repo(tmp_path / "a")
        head = start_state(driver, code_root=code)
        asked = self._silent(monkeypatch, 1000)
        with pytest.raises(RuntimeError):
            unmoved(head, driver, code_root=code)
        assert len(asked) == 1 + len(_verdict._GIT_RETRY_WAITS)

    @pytest.mark.parametrize("silent", [0, 1])
    def test_moved_code_is_refused_once_git_says_so(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, silent: int
    ) -> None:
        """An answer is believed the first time, so asking again never turns a refusal around."""
        code, driver = _repo(tmp_path / "a")
        head = start_state(driver, code_root=code)
        (code / "mod.py").write_text("x = 4\n")
        asked = self._silent(monkeypatch, silent)
        with pytest.raises(RuntimeError):
            unmoved(head, driver, code_root=code)
        assert len(asked) == silent + 1


# ---------------------------------------------------------------------------------------------
# Through a real driver's entry point
# ---------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def scratch(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """This repository's ``src/``, ``configs/`` and the Phase-3 driver, committed in a repository
    of their own, so that the driver imports the ``gcpsig`` beside it."""
    repo = tmp_path_factory.mktemp("scratch") / "repo"
    ignore = shutil.ignore_patterns("__pycache__", "*.egg-info", "*.pyc")
    shutil.copytree(_ROOT / "src", repo / "src", ignore=ignore)
    shutil.copytree(_ROOT / "configs", repo / "configs", ignore=ignore)
    (repo / "scripts").mkdir()
    shutil.copy2(_ROOT / "scripts" / "study1_phase3_run.py", repo / "scripts")
    shutil.copy2(_ROOT / ".gitignore", repo / ".gitignore")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "scratch")
    return repo


def _run_phase3_driver(repo: Path, tmp: Path) -> subprocess.CompletedProcess[str]:
    """A real ``prepare`` with no Phase-1 verdict, its registered values outside the repository."""
    registered = _written(_document(), tmp)
    env = {**os.environ, "PYTHONPATH": str(repo / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(
        [
            sys.executable,
            str(repo / "scripts" / "study1_phase3_run.py"),
            "prepare",
            "--processed",
            str(tmp / "processed"),
            "--registry",
            str(tmp / "registry.html"),
            "--registered",
            str(registered),
            "--out",
            str(tmp / "out"),
            "--real",
        ],
        cwd=tmp,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


class TestThroughTheDriver:
    def test_a_clean_tree_reaches_the_hold(self, scratch: Path, tmp_path: Path) -> None:
        run = _run_phase3_driver(scratch, tmp_path)
        assert run.returncode == 3, run.stderr

    def test_an_uncommitted_override_table_is_refused_before_the_hold(
        self, scratch: Path, tmp_path: Path
    ) -> None:
        table = scratch / "configs" / "event_window_overrides.json"
        original = table.read_bytes()
        try:
            table.write_bytes(original + b"\n")
            run = _run_phase3_driver(scratch, tmp_path)
        finally:
            table.write_bytes(original)
        assert run.returncode == 1, run.stderr

    def test_an_ignored_exploratory_config_still_reaches_the_hold(
        self, scratch: Path, tmp_path: Path
    ) -> None:
        extra = scratch / "configs" / "exploratory.yaml"
        try:
            extra.write_text("c_phi: 2.0\n")
            run = _run_phase3_driver(scratch, tmp_path)
        finally:
            extra.unlink()
        assert run.returncode == 3, run.stderr
