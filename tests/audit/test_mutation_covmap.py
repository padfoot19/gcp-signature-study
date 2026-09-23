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
