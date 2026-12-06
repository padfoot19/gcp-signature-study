"""The collection rule in ``tests/conftest.py`` that a file's shared setup runs once under xdist.

Moved here on 2026-12-06 (the repository split, step 1) from the test of Study 2's collection
opt-in, where it sat beside that rule's own checks. That file is Study 2's and leaves the public
repository; this rule is Study 1's suite's, and its test stays with it. The assertions are
unchanged.

Oracle: the rule's behaviour is observed through pytest's real entry point, a ``python -m pytest``
subprocess, on a throwaway tree holding the real ``tests/conftest.py`` and the real
``pyproject.toml``. Calling the hook directly would test the function and not the fact that pytest
calls it (``docs/testing_instructions.md`` §2.5). The check reads what xdist itself reports, the
``@group`` suffix it adds to a grouped test's id, and counts how often a module fixture was built
across four workers.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

_SHARED_MODULE = """\
import os
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def shared() -> int:
    with Path(os.environ["BUILDS_LOG"]).open("a") as log:
        log.write(f"module {os.getpid()}\\n")
    return 1


@pytest.mark.parametrize("i", range(8))
def test_uses_shared(shared: int, i: int) -> None:
    assert shared == 1


@pytest.mark.parametrize("i", range(8))
def test_uses_nothing_shared(i: int) -> None:
    assert i >= 0


class TestWithAClassFixture:
    @pytest.fixture(scope="class")
    def per_class(self) -> int:
        with Path(os.environ["BUILDS_LOG"]).open("a") as log:
            log.write(f"class {os.getpid()}\\n")
        return 2

    @pytest.mark.parametrize("i", range(6))
    def test_uses_the_class_fixture(self, per_class: int, i: int) -> None:
        assert per_class == 2
"""


@pytest.fixture(scope="module")
def toy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("toy_suite")
    shutil.copy(ROOT / "pyproject.toml", root / "pyproject.toml")
    (root / "tests").mkdir()
    shutil.copy(ROOT / "tests" / "conftest.py", root / "tests" / "conftest.py")
    path = root / "tests" / "s1" / "test_shared_toy.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_SHARED_MODULE, encoding="utf-8")
    return root


def _pytest(root: Path, *args: str, log: Path | None = None) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "COV_"))}
    env |= {"PY_COLORS": "0", "PYTHONDONTWRITEBYTECODE": "1", "BUILDS_LOG": str(log or os.devnull)}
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
    return result.stdout


class TestASharedFixtureIsBuiltOnceUnderXdist:
    @pytest.fixture(scope="class")
    def run(self, toy: Path, tmp_path_factory: pytest.TempPathFactory) -> tuple[str, list[str]]:
        log = tmp_path_factory.mktemp("builds") / "builds.log"
        out = _pytest(toy, "-n", "4", "-v", "tests/s1/test_shared_toy.py", log=log)
        return out, log.read_text(encoding="utf-8").split()[::2]

    def test_the_module_fixture_and_the_class_fixture_are_each_built_once(
        self, run: tuple[str, list[str]]
    ) -> None:
        _, builds = run
        assert sorted(builds) == ["class", "module"]

    def test_xdist_ran_each_group_on_one_worker_and_left_the_rest_ungrouped(
        self, run: tuple[str, list[str]]
    ) -> None:
        out, _ = run
        lines = re.findall(r"\[(gw\d+)\] .*?PASSED (\S+)", out)
        assert len(lines) == 22, out[-3000:]
        workers: dict[str, set[str]] = {}
        for worker, nodeid in lines:
            group = nodeid.partition("@")[2] or None
            if "test_uses_nothing_shared" in nodeid:
                assert group is None, nodeid
                continue
            assert group is not None, nodeid
            workers.setdefault(group, set()).add(worker)
        assert set(workers) == {
            "tests/s1/test_shared_toy.py",
            "tests/s1/test_shared_toy.py::TestWithAClassFixture",
        }
        assert all(len(w) == 1 for w in workers.values()), workers
