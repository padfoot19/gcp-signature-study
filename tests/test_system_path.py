"""``tests._system_path.SYSTEM_PATH``: the system directories, and the git this process runs."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from tests._system_path import SYSTEM_PATH, _system_path


def test_it_holds_the_system_directories_in_order() -> None:
    dirs = SYSTEM_PATH.split(os.pathsep)
    assert [d for d in dirs if d in ("/usr/bin", "/bin")] == ["/usr/bin", "/bin"]


def test_a_git_outside_the_system_directories_goes_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Atlas: /usr/bin/git is 1.8.3 and a module puts 2.7.0 first on PATH; the subprocess runs 2.7.0."""
    fake = tmp_path / "git"
    fake.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}/usr/bin{os.pathsep}/bin")
    path = _system_path()
    assert path.split(os.pathsep) == [str(tmp_path), "/usr/bin", "/bin"]
    assert shutil.which("git", path=path) == str(fake)


def test_the_git_this_process_runs_is_found_on_it() -> None:
    git = shutil.which("git")
    if git is None:
        pytest.skip("no git on this process's PATH")
    assert shutil.which("git", path=SYSTEM_PATH) == git


def test_it_adds_nothing_where_git_is_a_system_tool() -> None:
    git = shutil.which("git")
    if git is None or os.path.dirname(git) not in ("/usr/bin", "/bin"):
        pytest.skip("git is not a system tool here")
    assert SYSTEM_PATH == "/usr/bin:/bin"
