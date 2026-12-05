"""``tests._system_path.SYSTEM_PATH``: the system directories, and the git this process runs."""

from __future__ import annotations

import os
import shutil

import pytest

from tests._system_path import SYSTEM_PATH


def test_it_starts_with_the_system_directories() -> None:
    assert SYSTEM_PATH.split(os.pathsep)[:2] == ["/usr/bin", "/bin"]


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
