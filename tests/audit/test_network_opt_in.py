"""A test marked ``network`` runs only when the run asks for it (``tests/conftest.py``).

``pyproject.toml`` has described the marker as "skipped by default" since it was added, and
nothing made it so: only CI's explicit ``-m "not network"`` kept the live tests out. On 2026-12-06
a build agent ran ``tests/acquisition`` on Vanda without that flag, and three live tests ran: a
HEAD to GCP's daily route and two fetches of GCP's error-list pages. No trial value was read.

Oracle: a real pytest subprocess on a throwaway tree holding the real ``tests/conftest.py`` and
the real ``pyproject.toml``, with one toy test marked ``network`` that writes to a log when its
body runs. The log, not pytest's report, says whether the body ran.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

_TOY = """
import os

import pytest


@pytest.mark.network
def test_live() -> None:
    with open(os.environ["RAN_LOG"], "a", encoding="utf-8") as fh:
        fh.write("live\\n")


def test_offline() -> None:
    with open(os.environ["RAN_LOG"], "a", encoding="utf-8") as fh:
        fh.write("offline\\n")
"""


@pytest.fixture(scope="module")
def toy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("toy_network")
    shutil.copy(ROOT / "pyproject.toml", root / "pyproject.toml")
    (root / "tests").mkdir()
    shutil.copy(ROOT / "tests" / "conftest.py", root / "tests" / "conftest.py")
    (root / "tests" / "test_toy_network.py").write_text(_TOY, encoding="utf-8")
    return root


def _ran(root: Path, tmp_path: Path, *args: str) -> list[str]:
    """Return the toy bodies that ran, in order, after a pytest run that must exit 0."""
    log = tmp_path / "ran.log"
    log.touch()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "COV_"))}
    env |= {"PY_COLORS": "0", "PYTHONDONTWRITEBYTECODE": "1", "RAN_LOG": str(log)}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    return sorted(log.read_text(encoding="utf-8").split())


class TestANetworkTestIsOptIn:
    def test_a_plain_run_does_not_run_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path) == ["offline"]

    def test_a_plain_run_under_xdist_does_not_run_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "-n", "2") == ["offline"]

    def test_naming_its_file_does_not_run_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "tests/test_toy_network.py") == ["offline"]

    def test_naming_it_by_node_id_does_not_run_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "tests/test_toy_network.py::test_live") == []

    def test_an_unrelated_mark_expression_does_not_run_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "-m", "not slow") == ["offline"]

    def test_the_flag_runs_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "--network") == ["live", "offline"]

    def test_selecting_the_marker_runs_it(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "-m", "network") == ["live"]

    def test_deselecting_the_marker_still_keeps_it_out(self, toy: Path, tmp_path: Path) -> None:
        assert _ran(toy, tmp_path, "-m", "not network") == ["offline"]
