"""What the mutation harness scores a run, and what it writes down about it.

The claims lens on ``scripts/mutation/`` (2026-09-23) found the harness's verdicts described
better than they were made:

- **A collection error was ``killed`` or ``error`` by selection size** (C7). A mutant that makes a
  test module fail to import runs no test. pytest exits 2 for that with one file selected — scored
  ``error`` — and 1, the kill code, with two or more under ``-x``. The audited campaign scored 20
  such mutants ``error``; the ``l2/`` chunk-1 campaign scored 5 ``killed``.
- **The self-check never exercised the kill path** (C6). Its "real break" renamed a function, which
  fails collection, and it accepted ``error``.
- **Capped survivors were "reported distinctly"** (C5). No record said what the selection was cut
  from.
- **``final_report.py`` printed a rate from whatever subset of its passes it found** (C2) — 71.0%
  against an audited 75.3%, on the layout its own README described.

The oracle for every verdict is the status legend in ``run_slice``'s module docstring — ``killed``
means a selected test failed, ``error`` that no test ran to a verdict — applied to runs of the real,
pinned pytest, not to output strings written here (``docs/testing_instructions.md`` §2.8).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.mutation import final_report
from scripts.mutation.run_slice import run_tests, selfcheck

REPO = Path(__file__).resolve().parents[2]

#: A module that raises when imported — the shape of the audited campaign's 20 and of `l2/`
#: chunk 1's four: an arithmetic mutant in a module-level expression.
_IMPORT_FAILS = "LIMIT = (1, 2) - (3,)\n"


def _toy(tmp_path: Path, tests: dict[str, str], module: str = "LIMIT = 3\n") -> Path:
    """A repository with ``src/gcpsig/toy.py`` and the given test files under ``tests/``."""
    (tmp_path / "src" / "gcpsig").mkdir(parents=True)
    (tmp_path / "src" / "gcpsig" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "gcpsig" / "toy.py").write_text(module, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    for name, body in tests.items():
        (tmp_path / "tests" / name).write_text(body, encoding="utf-8")
    return tmp_path


_USES_TOY = "from gcpsig.toy import LIMIT\n\n\ndef test_limit():\n    assert LIMIT == 3\n"
_INDEPENDENT = "def test_nothing_to_do_with_toy():\n    assert True\n"


class TestACollectionErrorIsNotAKill:
    """No test ran, so the suite noticed nothing — at either exit code."""

    def test_with_two_files_selected_where_pytest_exits_with_the_kill_code(
        self, tmp_path: Path
    ) -> None:
        repo = _toy(
            tmp_path,
            {"test_toy.py": _USES_TOY, "test_other.py": _INDEPENDENT},
            module=_IMPORT_FAILS,
        )
        tests = ["tests/test_toy.py", "tests/test_other.py"]
        # The premise, so the case cannot pass vacuously: this selection exits 1 on pytest.
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", *tests, "-x", "-q", "-p", "no:cacheprovider"],
            cwd=repo,
            capture_output=True,
            text=True,
            env={"PYTHONPATH": str(repo / "src"), "PATH": ""},
            check=False,
        )
        assert proc.returncode == 1
        status, detail = run_tests(repo, tests, timeout=120)
        assert status == "error"
        assert "tests/test_toy.py" in detail

    def test_with_one_file_selected(self, tmp_path: Path) -> None:
        repo = _toy(tmp_path, {"test_toy.py": _USES_TOY}, module=_IMPORT_FAILS)
        assert run_tests(repo, ["tests/test_toy.py"], timeout=120)[0] == "error"


class TestAFailingTestIsAKill:
    """The two ``killed`` shapes the collection rule must not swallow."""

    def test_a_fixture_that_raises_on_the_mutated_code(self, tmp_path: Path) -> None:
        body = (
            "import pytest\nfrom gcpsig import toy\n\n\n@pytest.fixture\ndef limit():\n"
            "    return 10 // (toy.LIMIT - 3)\n\n\ndef test_uses(limit):\n    assert limit\n"
        )
        repo = _toy(tmp_path, {"test_toy.py": body, "test_other.py": _INDEPENDENT})
        assert run_tests(repo, ["tests/test_toy.py", "tests/test_other.py"], 120)[0] == "killed"

    def test_a_failure_whose_output_looks_like_a_collection_error(self, tmp_path: Path) -> None:
        # The short-summary line of a collection error, printed by a genuinely failing test: its
        # captured stdout lands in pytest's report above the summary. Matching the summary line's
        # shape anywhere would have scored this real kill `error`.
        body = (
            "from gcpsig.toy import LIMIT\n\n\ndef test_limit():\n"
            "    print('ERROR tests/test_toy.py')\n"
            "    assert LIMIT == 4\n"
        )
        repo = _toy(tmp_path, {"test_toy.py": body, "test_other.py": _INDEPENDENT})
        assert run_tests(repo, ["tests/test_toy.py", "tests/test_other.py"], 120)[0] == "killed"

    def test_the_unmutated_toy_survives(self, tmp_path: Path) -> None:
        repo = _toy(tmp_path, {"test_toy.py": _USES_TOY, "test_other.py": _INDEPENDENT})
        assert run_tests(repo, ["tests/test_toy.py", "tests/test_other.py"], 120)[0] == "survived"


def _selfcheck_copy(tmp_path: Path) -> Path:
    """The source tree and the self-check's covering tests, outside the repository."""
    copy = tmp_path / "repo"
    (copy / "tests").mkdir(parents=True)
    shutil.copytree(REPO / "src", copy / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO / "tests" / "mmd", copy / "tests" / "mmd")
    for name in ("conftest.py", "__init__.py"):
        if (REPO / "tests" / name).exists():
            shutil.copy(REPO / "tests" / name, copy / "tests" / name)
    shutil.copy(REPO / "pyproject.toml", copy / "pyproject.toml")
    return copy


class TestTheSelfCheck:
    """It passes only through the kill path: ``killed`` for the break, ``survived`` without."""

    def test_passes_on_the_real_tree(self, tmp_path: Path) -> None:
        assert selfcheck(_selfcheck_copy(tmp_path), {}, timeout=600) == 0

    def test_fails_when_its_break_scores_error(self, tmp_path: Path) -> None:
        # A covering module that cannot import once the break is in place: the break then scores
        # `error`, which is what the old rename always scored — and the old check accepted it.
        copy = _selfcheck_copy(tmp_path)
        (copy / "tests" / "mmd" / "test_statistic.py").write_text(
            "from gcpsig.mmd import statistic\n\n"
            "assert not hasattr(statistic, '_selfcheck_original')\n\n\n"
            "def test_importable():\n    assert statistic.linear_mmd_squared\n",
            encoding="utf-8",
        )
        assert selfcheck(copy, {}, timeout=600) == 1


def test_each_record_says_what_its_selection_was_cut_from(tmp_path: Path) -> None:
    """Through ``run_slice.py``'s entry point: ``covering`` and ``cap`` beside ``tests``."""
    cap = 8  # set for the subprocess below, so the case does not read the caller's environment
    n_covering = cap + 2
    files = {f"test_c{i}.py": _INDEPENDENT for i in range(n_covering)}
    repo = _toy(tmp_path / "src_repo", {"test_toy.py": _USES_TOY, **files})
    mutant = {
        "mid": "src/gcpsig/toy.py:1:8",
        "file": "src/gcpsig/toy.py",
        "line": 1,
        "end_line": 1,
        "col": 8,
        "end_col": 9,
        "operator": "const:int-plus1",
        "family": "const",
        "original": "3",
        "mutated": "4",
        "context": "<module>",
    }
    (tmp_path / "mutants.jsonl").write_text(json.dumps(mutant) + "\n", encoding="utf-8")
    covmap = {"src/gcpsig/toy.py": [f"tests/{name}" for name in files]}
    (tmp_path / "covmap.json").write_text(json.dumps(covmap), encoding="utf-8")
    out = tmp_path / "results.jsonl"
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "mutation" / "run_slice.py"),
            "--repo",
            str(repo),
            "--mutants",
            str(tmp_path / "mutants.jsonl"),
            "--covmap",
            str(tmp_path / "covmap.json"),
            "--out",
            str(out),
            "--workdir",
            str(tmp_path / "work"),
            "--timeout",
            "120",
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "GCPSIG_MAX_COVERING_TESTS": str(cap), "GCPSIG_FULL_SUITE": ""},
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    (record,) = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert (record["covering"], record["cap"]) == (n_covering, cap)
    # The mirror kills it; the eight nearest covering files could not have.
    assert record["status"] == "killed"
    assert len(record["tests"]) == cap + 1


class TestFinalReportRefusesAPartialLayout:
    """A merge over a subset of the passes prints a lower rate and nothing else."""

    @staticmethod
    def _write(root: Path, name: str, status: str) -> None:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        rec = {"mid": "m1", "file": "src/gcpsig/a.py", "line": 1, "family": "f", "status": status}
        path.write_text(json.dumps(rec) + "\n", encoding="utf-8")

    def test_a_root_holding_only_the_laptop_pass(self, tmp_path: Path) -> None:
        self._write(tmp_path, "results_0.jsonl", "survived")
        with pytest.raises(SystemExit):
            final_report.main(str(tmp_path))

    def test_every_pass_present_prints_the_verdict(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for name in (
            "results_0.jsonl",
            "recheck_res_0.jsonl",
            "hpc_results/timeouts_0.jsonl",
            "hpc_results/uncapped_0.jsonl",
            "fullsuite/fullsuite_0.jsonl",
        ):
            self._write(tmp_path, name, "survived")
        final_report.main(str(tmp_path))
        assert "KILL RATE (decided)  : 0.0%   (0/1)" in capsys.readouterr().out

    def test_the_quarantined_fullsuite_file_is_not_read(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for name in (
            "results_0.jsonl",
            "recheck_res_0.jsonl",
            "hpc_results/timeouts_0.jsonl",
            "hpc_results/uncapped_0.jsonl",
            "fullsuite/fullsuite_0.jsonl",
        ):
            self._write(tmp_path, name, "survived")
        # Restored under its old name, the file of environment faults must not re-merge as kills.
        self._write(tmp_path, "fullsuite/fullsuite_keep.jsonl", "killed")
        final_report.main(str(tmp_path))
        assert "(0/1)" in capsys.readouterr().out
