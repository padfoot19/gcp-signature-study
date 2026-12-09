"""``scripts/hpc/gate/affected_tests.py``: the tests a change can reach (the owner's rule, 2026-12-09).

Each test builds a small git repository with the project's layout (``src/gcpsig``, ``scripts``,
``tests``, ``tests/audit``), commits a base, makes one change, and runs the script through its
command line against that base. The oracle is the rule as the owner adopted it: the audits always;
every changed test; every test that imports a changed module directly or through other modules,
including through a ``conftest.py`` on its path; every test that names a changed script, document
or module; and the full suite (exit 3, ``FULL``) for a change to shared test setup.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "hpc" / "gate" / "affected_tests.py"

_TREE = {
    "src/gcpsig/__init__.py": "",
    "src/gcpsig/base.py": "X = 1\n",
    "src/gcpsig/middle.py": "from . import base\n",
    "src/gcpsig/top.py": "from gcpsig.middle import base as m\n",
    "src/gcpsig/alone.py": "Y = 2\n",
    "scripts/study1_thing.py": "import gcpsig.alone\n",
    "docs/thing_diagnostics.md": "# notes\n",
    "uv.lock": "lock\n",
    "tests/__init__.py": "",
    "tests/conftest.py": "",
    "tests/audit/__init__.py": "",
    "tests/audit/test_audit.py": "def test_a() -> None: ...\n",
    "tests/test_top.py": "import gcpsig.top\n",
    "tests/test_top_from.py": "from gcpsig import top\n",
    "tests/test_alone.py": "from gcpsig import alone\n",
    "tests/test_unrelated.py": "def test_u() -> None: ...\n",
    "tests/test_runs_script.py": "CMD = ['python', 'scripts/study1_thing.py']\n",
    "tests/test_imports_script.py": "import study1_thing\n",
    "tests/test_reads_doc.py": "P = 'docs/thing_diagnostics.md'\n",
    "tests/test_runpy.py": "import runpy\nrunpy.run_module('gcpsig.alone')\n",
    "tests/sub/__init__.py": "",
    "tests/sub/conftest.py": "import gcpsig.base\n",
    "tests/sub/test_under_conftest.py": "def test_s() -> None: ...\n",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str]:
    for rel, text in _TREE.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    return tmp_path, _git(tmp_path, "rev-parse", "HEAD")


def _select(repo: Path, base: str) -> tuple[int, set[str]]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--repo", str(repo), "--base", base],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, set(proc.stdout.split())


def _touch(repo: Path, rel: str, text: str = "Z = 3\n") -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


ALWAYS = {"tests/audit/test_audit.py"}


def test_a_module_reaches_every_test_that_imports_it_through_any_chain(
    repo: tuple[Path, str],
) -> None:
    root, base = repo
    _touch(root, "src/gcpsig/base.py")
    rc, sel = _select(root, base)
    assert rc == 0
    # base <- middle (relative import) <- top (from-import) <- test_top; base <- sub/conftest.
    assert sel == ALWAYS | {
        "tests/test_top.py",
        "tests/test_top_from.py",
        "tests/sub/test_under_conftest.py",
    }


def test_a_script_reaches_the_tests_that_run_it_or_import_it(repo: tuple[Path, str]) -> None:
    root, base = repo
    _touch(root, "scripts/study1_thing.py", "import gcpsig.base\n")
    rc, sel = _select(root, base)
    assert rc == 0
    assert sel == ALWAYS | {"tests/test_runs_script.py", "tests/test_imports_script.py"}


def test_a_module_reaches_the_tests_that_name_it_and_through_a_script(
    repo: tuple[Path, str],
) -> None:
    root, base = repo
    _touch(root, "src/gcpsig/alone.py")
    rc, sel = _select(root, base)
    assert rc == 0
    assert sel == ALWAYS | {
        "tests/test_alone.py",
        "tests/test_runpy.py",
        "tests/test_imports_script.py",  # imports the script, which imports gcpsig.alone
    }


def test_a_document_reaches_the_tests_that_name_it(repo: tuple[Path, str]) -> None:
    root, base = repo
    _touch(root, "docs/thing_diagnostics.md", "# changed\n")
    rc, sel = _select(root, base)
    assert rc == 0
    assert sel == ALWAYS | {"tests/test_reads_doc.py"}


def test_a_changed_test_is_selected(repo: tuple[Path, str]) -> None:
    root, base = repo
    _touch(root, "tests/test_unrelated.py", "def test_v() -> None: ...\n")
    rc, sel = _select(root, base)
    assert rc == 0
    assert sel == ALWAYS | {"tests/test_unrelated.py"}


def test_a_deleted_module_still_reaches_its_importers(repo: tuple[Path, str]) -> None:
    root, base = repo
    (root / "src/gcpsig/top.py").unlink()
    rc, sel = _select(root, base)
    assert rc == 0
    # test_top_from's text names neither the path nor the dotted name: only the graph finds it.
    assert sel == ALWAYS | {"tests/test_top.py", "tests/test_top_from.py"}


def test_an_untracked_new_module_reaches_its_importers(repo: tuple[Path, str]) -> None:
    root, base = repo
    _touch(root, "src/gcpsig/fresh.py")
    _touch(root, "tests/test_fresh.py", "from gcpsig.fresh import Z\n")
    rc, sel = _select(root, base)
    assert rc == 0
    assert sel == ALWAYS | {"tests/test_fresh.py"}


@pytest.mark.parametrize(
    "rel", ["tests/conftest.py", "tests/sub/conftest.py", "uv.lock", "tests/audit/test_audit.py"]
)
def test_shared_test_setup_means_the_full_suite(repo: tuple[Path, str], rel: str) -> None:
    root, base = repo
    _touch(root, rel, "# changed\n")
    rc, sel = _select(root, base)
    assert rc == 3
    assert sel == {"FULL"}


def test_no_change_selects_only_the_audits(repo: tuple[Path, str]) -> None:
    root, base = repo
    rc, sel = _select(root, base)
    assert rc == 0
    assert sel == ALWAYS
