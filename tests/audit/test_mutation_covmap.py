"""The coverage map keys every line of an executed statement, not only the line coverage names.

``coverage.py`` reports a multi-line statement under its first line. Mutants sit on their node's
line, so a constant on line 86 of a ``frozenset`` literal starting on line 84 found no key, and the
audited campaign's zero-coverage pass recorded **1,017** mutants on executed statements as "no test
executes this line" — of the 1,323 it called unreached (invariants lens I2, 2026-09-23; first
counted as 973, before decorator lines — seams lens S2).

The oracle is the toy module's own construction: which statements its test executes is known by
writing it, and the map is built by the real ``covmap.py`` over a real ``coverage.py`` run, not
from a coverage payload written here (``docs/testing_instructions.md`` §2.8).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

_MODULE = """\
TABLE = frozenset(
    {
        1,
        2,
    }
)


def f(
    a=1,
    b=2,
):
    total = sum(
        [a,
         b]
    )
    return total


def never(
    x=3,
):
    return (
        x
        + 1
    )
"""

_TEST = "from gcpsig.m import TABLE, f\n\n\ndef test_f():\n    assert f() == 3 and 1 in TABLE\n"


def _covmap(tmp_path: Path) -> dict[str, list[str]]:
    toy = tmp_path / "toy"
    (toy / "src" / "gcpsig").mkdir(parents=True)
    (toy / "src" / "gcpsig" / "__init__.py").write_text("", encoding="utf-8")
    (toy / "src" / "gcpsig" / "m.py").write_text(_MODULE, encoding="utf-8")
    (toy / "tests").mkdir()
    (toy / "tests" / "test_m.py").write_text(_TEST, encoding="utf-8")
    script = str(REPO / "scripts" / "mutation" / "covmap.py")
    out = tmp_path / "cov"
    for extra in (["--shard", "0", "--of", "1"], ["--merge"]):
        proc = subprocess.run(
            [sys.executable, script, "--repo", str(toy), "--out", str(out), *extra],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
    covmap: dict[str, list[str]] = json.loads((out / "covmap.json").read_text(encoding="utf-8"))
    return covmap


def test_every_line_of_an_executed_statement_is_keyed_and_no_line_of_an_unexecuted_one(
    tmp_path: Path,
) -> None:
    covmap = _covmap(tmp_path)
    keyed = {int(k.rsplit(":", 1)[1]) for k in covmap if k.startswith("src/gcpsig/m.py:")}
    # Executed: the frozenset literal (1-6), both `def` headers with their default lines (9-12,
    # 20-22 — a `def` runs at import), and f's body (13-17).
    executed = set(range(1, 7)) | set(range(9, 18)) | set(range(20, 23))
    # Never executed: the body of `never`, a four-line `return`.
    unexecuted = set(range(23, 27))
    assert executed <= keyed, sorted(executed - keyed)
    assert not unexecuted & keyed, sorted(unexecuted & keyed)
    assert covmap["src/gcpsig/m.py:3"] == ["tests/test_m.py"]


_WORKER = """\
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor


def _worker(x):
    y = x * x
    return y + 1


def run():
    with ProcessPoolExecutor(2, mp_context=mp.get_context("forkserver")) as ex:
        return list(ex.map(_worker, [1, 2]))


def pragma(mode):
    if mode != "a":  # pragma: no cover
        return 1
    return 2
"""

_WORKER_TEST = (
    "from gcpsig.w import pragma, run\n\n\ndef test_w():\n"
    "    assert run() == [2, 5]\n    assert pragma('b') == 1\n"
)


def _toy_repo(tmp_path: Path, modules: dict[str, str], test: str) -> Path:
    toy = tmp_path / "toy"
    (toy / "src" / "gcpsig").mkdir(parents=True)
    (toy / "src" / "gcpsig" / "__init__.py").write_text("", encoding="utf-8")
    for name, body in modules.items():
        (toy / "src" / "gcpsig" / name).write_text(body, encoding="utf-8")
    (toy / "tests").mkdir()
    (toy / "tests" / "test_toy.py").write_text(test, encoding="utf-8")
    return toy


def _covmap_cli(toy: Path, out: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    script = str(REPO / "scripts" / "mutation" / "covmap.py")
    return subprocess.run(
        [sys.executable, script, "--repo", str(toy), "--out", str(out), *extra],
        capture_output=True,
        text=True,
        check=False,
    )


def test_a_pool_worker_body_and_an_executed_pragma_line_are_keyed(tmp_path: Path) -> None:
    """Coverage followed no child process and dropped excluded lines (seams lens S3).

    The audited map keyed ``reduce_staged``'s forkserver workers only on their ``def`` lines,
    and 38 mutants the mirror pass had run there were rewritten "unreached".
    """
    toy = _toy_repo(tmp_path, {"w.py": _WORKER}, _WORKER_TEST)
    out = tmp_path / "cov"
    for extra in (("--shard", "0", "--of", "1"), ("--merge",)):
        proc = _covmap_cli(toy, out, *extra)
        assert proc.returncode == 0, proc.stderr
    covmap = json.loads((out / "covmap.json").read_text(encoding="utf-8"))
    for line in (6, 7, 16, 17):  # the worker's body (a forkserver child), and the pragma'd branch
        assert covmap.get(f"src/gcpsig/w.py:{line}") == ["tests/test_toy.py"], line


class TestTheMergeRefusesASourceItDidNotMeasure:
    """Lines are expanded against ``--repo``'s source; the audited shards keyed 1,017 or 405
    "unreached" mutants depending on which tree was named (seams lens S2)."""

    def _measured(self, tmp_path: Path) -> tuple[Path, Path]:
        toy = _toy_repo(tmp_path, {"m.py": _MODULE}, _TEST.replace("test_m", "test_toy"))
        out = tmp_path / "cov"
        proc = _covmap_cli(toy, out, "--shard", "0", "--of", "1")
        assert proc.returncode == 0, proc.stderr
        return toy, out

    def test_the_same_tree_merges(self, tmp_path: Path) -> None:
        toy, out = self._measured(tmp_path)
        assert _covmap_cli(toy, out, "--merge").returncode == 0

    def test_a_changed_source_is_refused(self, tmp_path: Path) -> None:
        toy, out = self._measured(tmp_path)
        module = toy / "src" / "gcpsig" / "m.py"
        module.write_text("\n" + module.read_text(encoding="utf-8"), encoding="utf-8")
        proc = _covmap_cli(toy, out, "--merge")
        assert proc.returncode == 2
        assert not (out / "covmap.json").exists()

    def test_a_shard_that_records_no_sources_is_refused(self, tmp_path: Path) -> None:
        toy, out = self._measured(tmp_path)
        (out / "shard0.sources.json").unlink()  # the shape of every shard measured before
        assert _covmap_cli(toy, out, "--merge").returncode == 2


_THREADS = """\
import threading
from concurrent.futures import ThreadPoolExecutor


def _job(x):
    y = x + 1
    return y * 2


def pooled():
    with ThreadPoolExecutor(2) as ex:
        return list(ex.map(_job, [1, 2]))


def _target(out):
    out.append(7)


def threaded():
    out = []
    t = threading.Thread(target=_target, args=(out,))
    t.start()
    t.join()
    return out
"""


def test_code_run_in_a_thread_is_keyed(tmp_path: Path) -> None:
    """Naming only ``multiprocessing`` replaced coverage's default ``thread`` tracing (linear L2).

    Round 3's fix for pool workers dropped every line a thread runs: on the real tree, 48
    ``acquisition/`` and ``streaming/`` mutants lost five covering test files that way.
    """
    test = (
        "from gcpsig.th import pooled, threaded\n\n\ndef test_th():\n"
        "    assert pooled() == [4, 6] and threaded() == [7]\n"
    )
    toy = _toy_repo(tmp_path, {"th.py": _THREADS}, test)
    out = tmp_path / "cov"
    for extra in (("--shard", "0", "--of", "1"), ("--merge",)):
        proc = _covmap_cli(toy, out, *extra)
        assert proc.returncode == 0, proc.stderr
    covmap = json.loads((out / "covmap.json").read_text(encoding="utf-8"))
    for line in (6, 7, 16):  # the pool job's body, and the Thread target's
        assert covmap.get(f"src/gcpsig/th.py:{line}") == ["tests/test_toy.py"], line


def test_a_test_file_that_times_out_is_not_recorded_as_covering_nothing(tmp_path: Path) -> None:
    """A timeout was stored as ``{}``, the shard exited 0, and a resume skipped it (linear L5)."""
    slow = "import time\nfrom gcpsig.m import f\n\n\ndef test_slow():\n    time.sleep(4)\n    assert f() == 3\n"
    toy = _toy_repo(tmp_path, {"m.py": _MODULE}, slow)
    out = tmp_path / "cov"
    first = _covmap_cli(toy, out, "--shard", "0", "--of", "1", "--timeout", "1")
    assert first.returncode != 0  # the hole is loud
    resumed = _covmap_cli(toy, out, "--shard", "0", "--of", "1", "--timeout", "600")
    assert resumed.returncode == 0, resumed.stderr
    assert _covmap_cli(toy, out, "--merge").returncode == 0
    covmap = json.loads((out / "covmap.json").read_text(encoding="utf-8"))
    assert covmap.get("src/gcpsig/m.py:17") == ["tests/test_toy.py"]  # measured on the resume


def test_a_shard_whose_coverage_cannot_run_measures_nothing_and_fails(tmp_path: Path) -> None:
    """``python -m coverage`` exits 1 without coverage, which ``measure`` read as failed tests.

    Atlas's campaign of 2026-12-11 ran an environment without coverage (the login profile swapped
    it in): every file was stored as covering nothing and the shard exited 0. A package named ``coverage`` that cannot be imported,
    first on ``PYTHONPATH``, stands in for the missing one.
    """
    shim = tmp_path / "shim" / "coverage"
    shim.mkdir(parents=True)
    (shim / "__init__.py").write_text("raise ImportError('no coverage here')\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(shim.parent))
    # The shim does what a missing coverage does: the measuring command exits 1.
    gone = subprocess.run(
        [sys.executable, "-m", "coverage", "--version"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert gone.returncode == 1
    toy = _toy_repo(tmp_path, {"m.py": _MODULE}, _TEST)
    out = tmp_path / "cov"
    script = str(REPO / "scripts" / "mutation" / "covmap.py")
    proc = subprocess.run(
        [
            sys.executable,
            script,
            "--repo",
            str(toy),
            "--out",
            str(out),
            "--shard",
            "0",
            "--of",
            "1",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 2
    assert not (out / "shard0.lines.json").exists()  # nothing a resume would skip


#: A driver script as the project writes one: imports the package, and is loaded by its test by
#: path. Lines 1-16 and 19-21 run when the test loads it and calls ``main``; 22-25 never run.
_DRIVER = """\
import sys

from gcpsig.m import TABLE

LIMITS = (
    1,
    2,
)


def main(argv):
    total = sum(
        [int(a)
         for a in argv]
    )
    return total + len(TABLE)


def never(
    x=3,
):
    return (
        x
        + 1
    )
"""

#: The driver's test, loading it the way ``tests/acquisition/test_phase1_run_driver.py`` loads
#: ``scripts/study1_phase1_run.py``: ``importlib`` on a path built from the test's own location.
_DRIVER_TEST = """\
import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "study1_toy.py"


def test_main():
    spec = importlib.util.spec_from_file_location("study1_toy", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["1", "2"]) == 5
"""


def _driver_repo(tmp_path: Path) -> Path:
    toy = _toy_repo(tmp_path, {"m.py": _MODULE}, _DRIVER_TEST)
    (toy / "scripts").mkdir()
    (toy / "scripts" / "study1_toy.py").write_text(_DRIVER, encoding="utf-8")
    return toy


class TestADriverScriptIsMeasuredAsAModuleIs:
    """``scripts/`` beside ``src/gcpsig`` (2026-12-08): the drivers the retired test-vacuity lens
    hand-mutated go to the campaign, which selects from this map.

    The oracle is the toy driver's construction, as for the package module above: which of its
    statements the test runs is known by writing it.
    """

    def test_every_line_of_an_executed_driver_statement_is_keyed(self, tmp_path: Path) -> None:
        toy = _driver_repo(tmp_path)
        out = tmp_path / "cov"
        for extra in (("--shard", "0", "--of", "1"), ("--merge",)):
            proc = _covmap_cli(toy, out, *extra)
            assert proc.returncode == 0, proc.stderr
        covmap = json.loads((out / "covmap.json").read_text(encoding="utf-8"))
        keyed = {int(k.rsplit(":", 1)[1]) for k in covmap if k.startswith("scripts/study1_toy.py:")}
        # The imports, the tuple (5-8), `main`'s header and its multi-line statement (11-16), and
        # `never`'s header with its default line (19-21), which runs at import.
        executed = {1, 3} | set(range(5, 9)) | set(range(11, 17)) | set(range(19, 22))
        assert executed <= keyed, sorted(executed - keyed)
        assert not set(range(22, 26)) & keyed, sorted(set(range(22, 26)) & keyed)
        assert covmap["scripts/study1_toy.py:13"] == ["tests/test_toy.py"]
        assert covmap["scripts/study1_toy.py"] == ["tests/test_toy.py"]
        # The package module the driver imports is keyed in the same map, as before.
        assert covmap["src/gcpsig/m.py:3"] == ["tests/test_toy.py"]

    def test_a_driver_changed_since_it_was_measured_is_refused(self, tmp_path: Path) -> None:
        """The merge's digest rule covers the second tree: a driver's lines are expanded against
        its source, so a source that is not the one measured would key the wrong lines."""
        toy = _driver_repo(tmp_path)
        out = tmp_path / "cov"
        assert _covmap_cli(toy, out, "--shard", "0", "--of", "1").returncode == 0
        assert _covmap_cli(toy, out, "--merge").returncode == 0  # the control: the same tree
        (out / "covmap.json").unlink()
        driver = toy / "scripts" / "study1_toy.py"
        driver.write_text("\n" + driver.read_text(encoding="utf-8"), encoding="utf-8")
        proc = _covmap_cli(toy, out, "--merge")
        assert proc.returncode == 2
        assert not (out / "covmap.json").exists()
