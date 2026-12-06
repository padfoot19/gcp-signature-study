"""What the mutation harness scores a run, and what it writes down about it.

The claims lens on ``scripts/mutation/`` (2026-09-23) found the harness's verdicts described
better than they were made:

- **A collection error was ``killed`` or ``error`` by selection** (C7). A mutant that makes a
  test module fail to import runs no test. Under ``-x`` pytest exits 1, the kill code, when another
  selected file is collected after the failing one, and 2 — scored ``error`` — when it is last or
  alone. The audited campaign scored 20 such mutants ``error``; ``l2/`` chunk 1 scored 5
  ``killed``.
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

from scripts.mutation import final_report, report
from scripts.mutation.adversarial_bugs import score_run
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

    def test_with_another_file_collected_after_it_where_pytest_exits_with_the_kill_code(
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


class TestTheVerdictDoesNotDependOnTheCallersTerminal:
    """A terminal that forces colour made a collection error score ``killed`` (2026-09-24).

    The verdict is parsed from pytest's text, and a coloured ``ERROR collecting`` header misses its
    ``^_+`` anchor. Measured before the fix: this toy scored ``killed`` under ``FORCE_COLOR=3`` and
    ``error`` without it. Atlas sets no colour variable, so no campaign was affected.
    """

    def test_a_collection_error_under_forced_colour(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("FORCE_COLOR", "3")
        repo = _toy(
            tmp_path,
            {"test_toy.py": _USES_TOY, "test_other.py": _INDEPENDENT},
            module=_IMPORT_FAILS,
        )
        assert run_tests(repo, ["tests/test_toy.py", "tests/test_other.py"], 120)[0] == "error"

    def test_a_failing_test_under_forced_colour(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("FORCE_COLOR", "3")
        repo = _toy(tmp_path, {"test_toy.py": _USES_TOY}, module="LIMIT = 4\n")
        assert run_tests(repo, ["tests/test_toy.py"], 120)[0] == "killed"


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


#: Within a pass the last record written wins, so a case's record goes in the pass's last shard —
#: written to shard 0, the survivor in shard 1 overwrote it and the case tested nothing.
_LAST_UNCAPPED = "hpc_results/uncapped_11.jsonl"


class TestFinalReport:
    """The merge's rules, through ``final_report.main`` on the layout it is written for."""

    @staticmethod
    def _write(root: Path, name: str, status: str, detail: str = "1 failed in 0.40s") -> None:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        rec = {"mid": "m1", "file": "src/gcpsig/a.py", "line": 1, "family": "f"}
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({**rec, "status": status, "detail": detail}) + "\n")

    def _layout(self, root: Path, status: str = "survived") -> None:
        """Every file of every pass, each recording the one mutant with ``status``."""
        (root / "mutants.jsonl").write_text(json.dumps({"mid": "m1"}) + "\n", encoding="utf-8")
        for _, patterns, _ in final_report.PASSES:
            for name in final_report._files(patterns):
                self._write(root, name, status)

    def test_a_mutant_with_no_record_is_refused(self, tmp_path: Path) -> None:
        # Every file present is not every record present: an emptied shard printed 67.5% (S5).
        self._layout(tmp_path)
        with open(tmp_path / "mutants.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"mid": "m2"}) + "\n")
        with pytest.raises(SystemExit):
            final_report.main(str(tmp_path))

    def test_a_root_holding_only_the_laptop_pass_is_refused(self, tmp_path: Path) -> None:
        self._write(tmp_path, "results_0.jsonl", "survived")
        with pytest.raises(SystemExit):
            final_report.main(str(tmp_path))

    def test_one_missing_shard_is_refused(self, tmp_path: Path) -> None:
        # A presence-only check printed 73.4% from one `timeouts` shard of 24 (I6).
        self._layout(tmp_path)
        (tmp_path / "hpc_results" / "timeouts_7.jsonl").unlink()
        with pytest.raises(SystemExit):
            final_report.main(str(tmp_path))

    def test_every_file_present_prints_the_verdict(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._layout(tmp_path)
        final_report.main(str(tmp_path))
        assert "KILL RATE (decided)  : 0.0%   (0/1)" in capsys.readouterr().out

    def test_the_quarantined_fullsuite_file_is_not_read(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._layout(tmp_path)
        # Restored under its old name, the file of environment faults must not re-merge as kills.
        self._write(tmp_path, "fullsuite/fullsuite_keep.jsonl", "killed")
        final_report.main(str(tmp_path))
        assert "(0/1)" in capsys.readouterr().out

    def test_a_kill_with_no_test_output_is_not_a_kill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The shape of the `timeouts`/`uncapped` passes' 717: `killed`, empty `detail` (I1). A
        # kill is never revisited, so admitted once it would have outlived every later pass.
        self._layout(tmp_path)
        self._write(tmp_path, _LAST_UNCAPPED, "killed", detail="")
        final_report.main(str(tmp_path))
        assert "(0/1)" in capsys.readouterr().out

    def test_nothing_decided_prints_no_rate_rather_than_crashing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._layout(tmp_path, status="no_tests")
        final_report.main(str(tmp_path))
        assert "KILL RATE (decided)  : -   (0/0)" in capsys.readouterr().out

    def test_a_kill_with_test_output_is_a_kill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._layout(tmp_path)
        self._write(tmp_path, _LAST_UNCAPPED, "killed")
        final_report.main(str(tmp_path))
        assert "(1/1)" in capsys.readouterr().out


def test_report_counts_a_re_run_mutant_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``run_slice.py`` appends; a re-run shard writes its mutants again (I7)."""
    rec = {"mid": "m1", "file": "src/gcpsig/a.py", "line": 1, "family": "f", "operator": "o"}
    lines = [
        {**rec, "status": "killed", "detail": ""},  # the environment-fault run...
        {**rec, "status": "survived", "detail": "1 passed"},  # ...and the re-run that replaced it
    ]
    (tmp_path / "results.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in lines), encoding="utf-8"
    )
    report.main(str(tmp_path), "results.jsonl")
    out = capsys.readouterr().out
    assert "mutants          : 1" in out
    assert "{'survived': 1}" in out


def _run_slice(
    tmp_path: Path, repo: Path, mutants: list[dict[str, object]], covmap: object, timeout: int
) -> list[dict[str, object]]:
    """Run ``run_slice.py`` as a campaign does, and return the records it wrote."""
    (tmp_path / "mutants.jsonl").write_text(
        "".join(json.dumps(m) + "\n" for m in mutants), encoding="utf-8"
    )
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
            str(timeout),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "GCPSIG_MAX_COVERING_TESTS": "8", "GCPSIG_FULL_SUITE": ""},
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]


def _mutant(
    file: str, original: str, mutated: str, line: int = 1, col: int = 4
) -> dict[str, object]:
    return {
        "mid": f"{file}:{line}:{col}",
        "file": file,
        "line": line,
        "end_line": line,
        "col": col,
        "end_col": col + len(original),
        "operator": "const",
        "family": "const",
        "original": original,
        "mutated": mutated,
        "context": "<module>",
    }


def test_a_mirror_directory_is_not_appended_to_a_covering_selection(tmp_path: Path) -> None:
    """A package appended last is paid for only by a would-be survivor, into ``timeout`` (I3)."""
    repo = tmp_path / "repo"
    pkg = repo / "src" / "gcpsig" / "pkg"
    pkg.mkdir(parents=True)
    for init in (repo / "src" / "gcpsig" / "__init__.py", pkg / "__init__.py"):
        init.write_text("", encoding="utf-8")
    (pkg / "mod.py").write_text("V = 3\n\n\ndef f():\n    return V\n", encoding="utf-8")
    tests = repo / "tests" / "pkg"
    tests.mkdir(parents=True)
    # Covers the line and asserts nothing, so every mutant of it survives its covering set; the
    # package has no `test_mod.py`, so its narrowest mirror is the `tests/pkg` directory.
    (tests / "test_cover.py").write_text(
        "from gcpsig.pkg.mod import f\n\n\ndef test_runs():\n    f()\n", encoding="utf-8"
    )
    (tests / "test_slow.py").write_text(
        "import time\n\n\ndef test_slow():\n    time.sleep(6)\n", encoding="utf-8"
    )
    covmap = {
        "src/gcpsig/pkg/mod.py:1": ["tests/pkg/test_cover.py"],
        "src/gcpsig/pkg/mod.py": ["tests/pkg/test_cover.py"],
    }
    (record,) = _run_slice(
        tmp_path, repo, [_mutant("src/gcpsig/pkg/mod.py", "3", "4")], covmap, timeout=3
    )
    assert record["tests"] == ["tests/pkg/test_cover.py"]
    assert record["status"] == "survived"


def test_a_mutant_write_that_fails_leaves_the_next_mutant_a_clean_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial write must not survive into the next mutant, in another file (I4)."""
    import errno

    from scripts.mutation import run_slice

    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "src" / "gcpsig" / "a.py").write_text(
        "X = 1\n\n\ndef helper():\n    return X\n", encoding="utf-8"
    )
    (repo / "src" / "gcpsig" / "b.py").write_text("Y = 5\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_b.py").write_text(
        "from gcpsig import a, b\n\n\ndef test_b():\n    assert a.helper() == 1 and b.Y > 0\n",
        encoding="utf-8",
    )
    mutants = [_mutant("src/gcpsig/a.py", "1", "2"), _mutant("src/gcpsig/b.py", "5", "6")]
    for m in mutants:
        m["col"], m["end_col"] = 4, 5
    (tmp_path / "mutants.jsonl").write_text(
        "".join(json.dumps(m) + "\n" for m in mutants), encoding="utf-8"
    )
    covmap = {
        f"src/gcpsig/{name}{key}": ["tests/test_b.py"]
        for name in ("a.py", "b.py")
        for key in (":1", "")
    }
    (tmp_path / "covmap.json").write_text(json.dumps(covmap), encoding="utf-8")

    real = Path.write_text

    def quota_exceeded_part_way(self: Path, data: str, *args: object, **kwargs: object) -> int:
        if data.startswith("X = 2"):  # a's mutant: write part of it, then fail as /hpctmp can
            real(self, data[:3], encoding="utf-8")
            raise OSError(errno.EDQUOT, os.strerror(errno.EDQUOT), str(self))
        return real(self, data, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", quota_exceeded_part_way)
    out = tmp_path / "results.jsonl"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_slice.py",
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
    )
    assert run_slice.main() == 0
    first, second = (json.loads(line) for line in out.read_text(encoding="utf-8").splitlines())
    assert first["status"] == "harness_error"
    assert second["status"] == "survived"  # b's +1 still satisfies `b.Y > 0`
    work_a = tmp_path / "work" / "repo" / "src" / "gcpsig" / "a.py"
    assert work_a.read_text(encoding="utf-8") == "X = 1\n\n\ndef helper():\n    return X\n"


@pytest.mark.parametrize("code", ["EDQUOT", "EIO", "ESTALE", "EMFILE"])
def test_an_environment_fault_under_another_name_is_not_a_kill(tmp_path: Path, code: str) -> None:
    """The machine failing, not the code: a full quota-managed disk is EDQUOT, not ENOSPC (I5)."""
    body = (
        "import errno, os\nfrom gcpsig.toy import LIMIT\n\n\ndef test_io():\n"
        f"    raise OSError(errno.{code}, os.strerror(errno.{code}), 'scratch')\n"
    )
    repo = _toy(tmp_path, {"test_toy.py": body, "test_other.py": _INDEPENDENT})
    assert run_tests(repo, ["tests/test_toy.py", "tests/test_other.py"], 120)[0] == "unrun"


def test_an_ordinary_os_error_is_still_a_kill(tmp_path: Path) -> None:
    """The fault list must not swallow a real failure that happens to be an ``OSError``."""
    body = (
        "import errno, os\nfrom gcpsig.toy import LIMIT\n\n\ndef test_io():\n"
        "    raise OSError(errno.ENOENT, os.strerror(errno.ENOENT), 'missing.csv')\n"
    )
    repo = _toy(tmp_path, {"test_toy.py": body, "test_other.py": _INDEPENDENT})
    assert run_tests(repo, ["tests/test_toy.py", "tests/test_other.py"], 120)[0] == "killed"


def _old_harness_kill(repo: Path, tests: list[str]) -> dict[str, object]:
    """A ``killed`` record as a harness pinned before 2026-09-23 wrote it: exit 1, stdout tail.

    Real pytest output, with the project's reporting flags — the rescoring reads what pytest
    actually prints, not a string written in the shape the rule expects (§2.8).
    """
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            *tests,
            "-x",
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
            "-ra",
            "--showlocals",
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        # Uncoloured, as the Atlas records are: a caller's FORCE_COLOR would colour the detail
        # this record carries, and the rescoring reads it as text (2026-09-24).
        env={**os.environ, "PYTHONPATH": str(repo / "src"), "PY_COLORS": "0"},
        check=False,
    )
    assert proc.returncode == 1  # which that harness scored `killed`
    rec = {"mid": "m1", "file": "src/gcpsig/toy.py", "line": 1, "family": "f", "operator": "o"}
    return {**rec, "status": "killed", "detail": proc.stdout[-800:]}


def _report_status(
    tmp_path: Path, record: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> str:
    out = tmp_path / "results"
    out.mkdir()
    (out / "results.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    report.main(str(out), "results.jsonl")
    return capsys.readouterr().out


class TestAPinnedHarnessKillIsRescoredFromItsRecord:
    """``report.py`` reads the pinned ``acquisition/`` campaigns, whose harness predates both rules."""

    def test_a_collection_error_is_not_a_kill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo = _toy(
            tmp_path / "repo",
            {"test_toy.py": _USES_TOY, "test_other.py": _INDEPENDENT},
            module=_IMPORT_FAILS,
        )
        record = _old_harness_kill(repo, ["tests/test_toy.py", "tests/test_other.py"])
        assert "{'error': 1}" in _report_status(tmp_path, record, capsys)

    def test_a_failure_that_prints_a_module_summary_line_is_still_a_kill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        body = (
            "from gcpsig.toy import LIMIT\n\n\ndef test_limit():\n"
            "    print('ERROR tests/test_toy.py')\n"
            "    assert LIMIT == 4\n"
        )
        repo = _toy(tmp_path / "repo", {"test_toy.py": body, "test_other.py": _INDEPENDENT})
        record = _old_harness_kill(repo, ["tests/test_toy.py", "tests/test_other.py"])
        assert "{'killed': 1}" in _report_status(tmp_path, record, capsys)

    def test_a_failure_with_a_teardown_error_is_still_a_kill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The summary reads "1 failed, 1 error in …": it counts an error, and a test failed.
        body = (
            "import pytest\nfrom gcpsig.toy import LIMIT\n\n\n@pytest.fixture\ndef res():\n"
            "    yield\n    raise RuntimeError('teardown')\n\n\ndef test_limit(res):\n"
            "    print('ERROR tests/test_toy.py')\n    assert LIMIT == 4\n"
        )
        repo = _toy(tmp_path / "repo", {"test_toy.py": body, "test_other.py": _INDEPENDENT})
        record = _old_harness_kill(repo, ["tests/test_toy.py", "tests/test_other.py"])
        assert "1 failed, 1 error in" in str(record["detail"])  # the premise
        assert "{'killed': 1}" in _report_status(tmp_path, record, capsys)

    def test_a_fixture_error_is_still_a_kill(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        body = (
            "import pytest\nfrom gcpsig import toy\n\n\n@pytest.fixture\ndef limit():\n"
            "    return 10 // (toy.LIMIT - 3)\n\n\ndef test_uses(limit):\n    assert limit\n"
        )
        repo = _toy(tmp_path / "repo", {"test_toy.py": body, "test_other.py": _INDEPENDENT})
        record = _old_harness_kill(repo, ["tests/test_toy.py", "tests/test_other.py"])
        assert "{'killed': 1}" in _report_status(tmp_path, record, capsys)


def test_report_refuses_a_mutant_list_it_has_no_record_for(tmp_path: Path) -> None:
    rec = {"mid": "m1", "file": "a.py", "line": 1, "family": "f", "operator": "o"}
    (tmp_path / "results.jsonl").write_text(
        json.dumps({**rec, "status": "survived", "detail": "1 passed"}) + "\n", encoding="utf-8"
    )
    (tmp_path / "mutants.jsonl").write_text(
        "".join(json.dumps({"mid": m}) + "\n" for m in ("m1", "m2")), encoding="utf-8"
    )
    with pytest.raises(SystemExit):
        report.main(str(tmp_path), "results.jsonl", str(tmp_path / "mutants.jsonl"))


def test_each_record_names_the_basis_its_tests_were_selected_on(tmp_path: Path) -> None:
    """Line, file, or mirror: a reader could not tell them apart (seams lens S6)."""
    repo = _toy(
        tmp_path / "repo",
        {"test_toy.py": _USES_TOY, "test_other.py": _INDEPENDENT},
        module="LIMIT = 3\n\n\ndef never():\n    return 7\n",
    )
    (repo / "src" / "gcpsig" / "other.py").write_text("Z = 1\n", encoding="utf-8")
    covmap = {
        "src/gcpsig/toy.py:1": ["tests/test_toy.py"],
        "src/gcpsig/toy.py": ["tests/test_toy.py"],
    }
    mutants = [
        _mutant("src/gcpsig/toy.py", "3", "4", line=1, col=8),  # an executed line
        _mutant("src/gcpsig/toy.py", "7", "8", line=5, col=11),  # a line no test executes
        _mutant("src/gcpsig/other.py", "1", "2", line=1, col=4),  # a file the map never saw
    ]
    records = _run_slice(tmp_path, repo, mutants, covmap, timeout=120)
    assert [r["basis"] for r in records] == ["line", "file", "mirror"]


def _run_slice_raw(
    tmp_path: Path, repo: Path, covmap_path: Path
) -> subprocess.CompletedProcess[str]:
    mutant = _mutant("src/gcpsig/toy.py", "3", "4", line=1, col=8)
    (tmp_path / "mutants.jsonl").write_text(json.dumps(mutant) + "\n", encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "mutation" / "run_slice.py"),
            "--repo", str(repo), "--mutants", str(tmp_path / "mutants.jsonl"),
            "--covmap", str(covmap_path), "--out", str(tmp_path / "results.jsonl"),
            "--workdir", str(tmp_path / "work"), "--timeout", "120",
        ],
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip


def test_a_named_coverage_map_that_is_not_there_is_refused(tmp_path: Path) -> None:
    repo = _toy(tmp_path / "repo", {"test_toy.py": _USES_TOY})
    proc = _run_slice_raw(tmp_path, repo, tmp_path / "no" / "covmap.json")
    assert proc.returncode == 2
    assert not (tmp_path / "results.jsonl").exists()


def test_a_shard_whose_unmutated_selection_fails_is_refused(tmp_path: Path) -> None:
    """No verdict in it could be read as a kill (seams lens S7)."""
    failing = "from gcpsig.toy import LIMIT\n\n\ndef test_limit():\n    assert LIMIT == 4\n"
    repo = _toy(tmp_path / "repo", {"test_toy.py": failing})
    covmap = tmp_path / "covmap.json"
    covmap.write_text(json.dumps({"src/gcpsig/toy.py": ["tests/test_toy.py"]}), encoding="utf-8")
    proc = _run_slice_raw(tmp_path, repo, covmap)
    assert proc.returncode == 3, proc.stderr
    assert not (tmp_path / "results.jsonl").exists()


_POOL_TEST = (
    "import multiprocessing as mp\nfrom concurrent.futures import ProcessPoolExecutor\n"
    "from gcpsig.toy import LIMIT\n\n\ndef _sq(x):\n    return x * x\n\n\n"
    "def test_pool():\n"
    "    with ProcessPoolExecutor(2, mp_context=mp.get_context('forkserver')) as ex:\n"
    "        assert list(ex.map(_sq, [LIMIT])) == [9]\n"
)


def test_a_temporary_directory_too_long_for_a_socket_is_not_a_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The forkserver's socket path overflows past ~75 characters of TMPDIR (seams lens S7)."""
    repo = _toy(tmp_path / "repo", {"test_toy.py": _POOL_TEST, "test_other.py": _INDEPENDENT})
    tests = ["tests/test_toy.py", "tests/test_other.py"]
    assert run_tests(repo, tests, 120)[0] == "survived"  # the control: an ordinary TMPDIR
    long_tmp = tmp_path / ("d" * 110)
    long_tmp.mkdir()
    monkeypatch.setenv("TMPDIR", str(long_tmp))
    assert run_tests(repo, tests, 120)[0] == "unrun"


@pytest.mark.parametrize(
    ("code", "n_failed", "expected"),
    [
        (1, 1, (True, True)),  # a test failed: caught
        (2, 1, (True, True)),  # a test failed and xdist's -x interrupted the run: caught
        (2, 0, (False, False)),  # a collection error under xdist: no verdict
        (0, 0, (True, False)),  # every test passed: missed
        (4, 0, (False, False)),  # usage error, e.g. `-n` without xdist: no verdict
        (-1, 0, (False, False)),  # the timeout: no verdict
        (1, 0, (False, False)),  # exit 1 with no failure line: pytest never ran
    ],
)
def test_an_adversarial_bug_is_caught_only_when_a_test_fails(
    code: int, n_failed: int, expected: tuple[bool, bool]
) -> None:
    """Any non-zero exit used to count as caught (seams lens S8)."""
    assert score_run(code, n_failed) == expected


def test_the_phase_builder_selects_what_is_still_undecided(tmp_path: Path) -> None:
    """``prepare_phases`` built the owed re-run as 0 timeouts and 1,893 re-runs (seams lens S1)."""
    root = tmp_path / "review"
    root.mkdir()
    muts = {
        m: {"mid": m, "file": "src/gcpsig/a.py", "line": i + 1}
        for i, m in enumerate(("unrun", "whole", "covering", "reached"))
    }
    (root / "mutants.jsonl").write_text(
        "".join(json.dumps(v) + "\n" for v in muts.values()), encoding="utf-8"
    )

    def write(name: str, mid: str, status: str, detail: str, tests: list[str]) -> None:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(
                json.dumps({**muts[mid], "status": status, "detail": detail, "tests": tests}) + "\n"
            )

    write("results_0.jsonl", "unrun", "timeout", "exceeded 180s", ["tests/test_a.py"])
    write("hpc_results/timeouts_0.jsonl", "unrun", "killed", "", ["tests/test_a.py"])
    write("results_0.jsonl", "whole", "survived", "1 passed", ["tests/test_a.py"])
    write("fullsuite/fullsuite_0.jsonl", "whole", "survived", "900 passed", ["tests"])
    write("results_0.jsonl", "covering", "survived", "1 passed", ["tests/test_a.py"])
    write("results_0.jsonl", "reached", "no_tests", "no covering test file exists", [])
    reach = tmp_path / "reach.json"
    reach.write_text(json.dumps({"src/gcpsig/a.py:4": ["tests/test_a.py"]}), encoding="utf-8")
    out = tmp_path / "phases"
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "hpc" / "mutation" / "prepare_phases.py"),
            str(root),
            str(out),
            str(reach),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    def mids(phase: str) -> list[str]:
        lines = (out / f"phase_{phase}.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line)["mid"] for line in lines]

    assert (mids("timeouts"), mids("fullsuite"), mids("reached")) == (
        ["unrun"],
        ["covering"],
        ["reached"],
    )


def _processes_in(directory: Path) -> list[int]:
    """Live processes whose working directory is inside ``directory`` (Linux ``/proc``)."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cwd = os.readlink(entry / "cwd")
        except OSError:
            continue
        if cwd == str(directory) or cwd.startswith(f"{directory}/"):
            found.append(int(entry.name))
    return found


def test_a_timed_out_selection_leaves_no_process_behind(tmp_path: Path) -> None:
    """Only the direct child was killed; its pool workers ran on into the next mutant (L4)."""
    import signal
    import time

    body = (
        "import multiprocessing as mp\nfrom concurrent.futures import ProcessPoolExecutor\n"
        "from gcpsig.toy import LIMIT\n\n\ndef _spin(x):\n    while True:\n        x += LIMIT\n\n\n"
        "def test_spin():\n"
        "    with ProcessPoolExecutor(1, mp_context=mp.get_context('forkserver')) as ex:\n"
        "        ex.submit(_spin, 1).result()\n"
    )
    repo = _toy(tmp_path / "repo", {"test_toy.py": body})
    try:
        assert run_tests(repo, ["tests/test_toy.py"], 3)[0] == "timeout"
        deadline = time.monotonic() + 5
        while _processes_in(repo) and time.monotonic() < deadline:
            time.sleep(0.2)
        assert _processes_in(repo) == []
    finally:
        for pid in _processes_in(repo):
            os.kill(pid, signal.SIGKILL)


def test_a_line_no_test_executes_is_unreached_unless_something_kills_it(tmp_path: Path) -> None:
    """``no_tests`` means no test executes the line; with a map it had scored ``survived`` (L3).

    A kill is kept whatever the map says: a failing test proves the line ran, so the map missed
    it, and dropping the kill would be the flattering direction.
    """
    repo = _toy(
        tmp_path / "repo",
        {"test_toy.py": _USES_TOY},
        module="LIMIT = 3\n\n\ndef never():\n    return 7\n",
    )
    # A file key but no key for either line: line 5 is truly unexecuted; line 1 runs on import
    # and the map has simply missed it.
    covmap = {"src/gcpsig/toy.py": ["tests/test_toy.py"]}
    mutants = [
        _mutant("src/gcpsig/toy.py", "7", "8", line=5, col=11),
        _mutant("src/gcpsig/toy.py", "3", "4", line=1, col=8),
    ]
    records = _run_slice(tmp_path, repo, mutants, covmap, timeout=120)
    assert [(r["basis"], r["status"]) for r in records] == [
        ("file", "no_tests"),
        ("file", "killed"),
    ]


def test_a_stale_anchor_is_recorded_not_run_and_the_run_goes_on(tmp_path: Path) -> None:
    """A04's dead anchor ended ``--run`` at A04, with no results file (linear lens L6).

    Every bug here is stale by construction, so nothing is applied and no suite runs.
    """
    from scripts.mutation.adversarial_bugs import Bug, run

    def stale(bug_id: str) -> Bug:
        edit = ("src/gcpsig/config.py", "an anchor that occurs nowhere 7f3a9c", "x")
        return Bug(bug_id, "config.py", "stale", "test", "none", "none", "caught", (edit,))

    out = tmp_path / "adv.json"
    run(workers=0, timeout=60, out_path=out, only=None, catalogue=(stale("Z01"), stale("Z02")))
    results = json.loads(out.read_text(encoding="utf-8"))["results"]
    assert [(r["bug_id"], r["ran"], r["agreed"]) for r in results] == [
        ("Z01", False, None),
        ("Z02", False, None),
    ]


def test_an_adversarial_catch_is_counted_under_forced_colour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failures are counted from lines starting ``FAILED``; coloured, none did (2026-09-24)."""
    from scripts.mutation.adversarial_bugs import _first_failure, _suite_env

    monkeypatch.setenv("FORCE_COLOR", "3")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("def test_x():\n    assert False\n", "utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_x.py", "-q", "-p", "no:cacheprovider"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=_suite_env(),
        check=False,
    )
    assert proc.returncode == 1
    assert _first_failure(proc.stdout + proc.stderr)[1] == 1


def test_a_collection_error_is_not_an_adversarial_catch(tmp_path: Path) -> None:
    """Under ``-n 0`` pytest exits 1 on it, and its ``ERROR <module>`` line counted as a failure (L7)."""
    from scripts.mutation.adversarial_bugs import _first_failure

    repo = _toy(
        tmp_path / "repo",
        {"test_toy.py": _USES_TOY, "test_other.py": _INDEPENDENT},
        module=_IMPORT_FAILS,
    )
    proc = subprocess.run(
        [
            *(sys.executable, "-m", "pytest", "tests/test_toy.py", "tests/test_other.py", "-q"),
            *("-x", "-p", "no:cacheprovider", "-n", "0", "--dist", "worksteal"),
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(repo / "src")},
        check=False,
    )
    assert proc.returncode == 1  # the premise: the code that alone used to mean "caught"
    _, n_failed = _first_failure(proc.stdout + proc.stderr)
    assert score_run(proc.returncode, n_failed) == (False, False)


@pytest.mark.parametrize(
    ("module", "expected"),
    [("LIMIT = 4\n", (True, True)), (_IMPORT_FAILS, (False, False))],
    ids=["a-failing-test-is-caught", "a-collection-error-is-no-verdict"],
)
def test_under_xdist_a_catch_exits_2_and_is_still_a_catch(
    tmp_path: Path, module: str, expected: tuple[bool, bool]
) -> None:
    """``-x`` under xdist ends at the first failure with exit 2, not 1 (2026-12-07).

    The harness runs the suite with ``-x -n <workers>``, and from 2026-09-23 it scored only exit 1
    a catch, so at ``--workers`` 1 or more no bug could be recorded caught: A04 failed two tests
    and was recorded "NOT RUN (exit 2)". Oracle: pytest itself, run as ``_run_suite`` runs it, on
    a toy whose one test fails (caught) and on one whose module does not import, which xdist
    also ends with exit 2 (no verdict: its ``ERROR <module>`` line is not a test's).
    """
    from scripts.mutation.adversarial_bugs import _first_failure

    repo = _toy(tmp_path / "repo", {"test_toy.py": _USES_TOY}, module=module)
    # An outer xdist run's PYTEST_* variables are not the inner run's (test_network_opt_in.py).
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "COV_"))}
    proc = subprocess.run(
        [
            *(sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"),
            *("-n", "2", "--dist", "worksteal"),
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        env={**env, "PY_COLORS": "0", "PYTHONPATH": str(repo / "src")},
        timeout=600,
        check=False,
    )
    assert proc.returncode == 2  # the premise, in both cases
    _, n_failed = _first_failure(proc.stdout + proc.stderr)
    assert score_run(proc.returncode, n_failed) == expected


def test_the_phase_driver_runs_the_harness_it_is_given_on_the_tree_it_is_given(
    tmp_path: Path,
) -> None:
    """With one variable, testing the audited tag meant running its 2026-08-12 harness (L1)."""
    fake = tmp_path / "bin"
    fake.mkdir()
    args_file = tmp_path / "qsub.args"
    (fake / "qsub").write_text(
        f'#!/bin/bash\nprintf "%s\\n" "$@" > {args_file}\necho 1.fake\n', encoding="utf-8"
    )
    (fake / "qsub").chmod(0o755)
    out = tmp_path / "out"
    (out / "cov").mkdir(parents=True)
    (out / "phase_reached.jsonl").write_text('{"mid": "m"}\n', encoding="utf-8")
    (out / "cov" / "covmap.json").write_text("{}", encoding="utf-8")
    env = {
        **os.environ,
        "PATH": f"{fake}:{os.environ['PATH']}",
        "REPO": "/the/audited/tag",
        "HARNESS": "/the/current/harness",
        "OUTDIR": str(out),
        "VENV": "/must/not/be/used",
    }
    env.pop("MUT_VENV", None)
    proc = subprocess.run(
        ["bash", str(REPO / "scripts" / "hpc" / "mutation" / "run_mutation.sh"), "reached"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    submitted = args_file.read_text(encoding="utf-8").splitlines()
    assert submitted[-1] == "/the/current/harness/scripts/hpc/mutation/mutation_slice.pbs"
    variables = dict(kv.split("=", 1) for kv in submitted[submitted.index("-v") + 1].split(","))
    assert variables["REPO"] == "/the/audited/tag"
    assert variables["HARNESS"] == "/the/current/harness"
    assert variables["PHASE"] == "reached"
    assert variables["MUT_VENV"] == "/the/audited/tag/.venv"  # the tree's environment, never $VENV
