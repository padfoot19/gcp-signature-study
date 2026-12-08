"""A driver script's mutant goes through the mutation harness as a package module's does.

Since 2026-12-08 the campaign mutates the Study 1 drivers in ``scripts/``: the owner's reduced
review roster retired the test-vacuity lens, whose round-11 pass had hand-mutated 102 driver
mutants, and gave its drivers to the campaign (``docs/review_process.md``, "The roster since
2026-12-08"). Until then a driver mutant selected no test: the coverage map measured
``src/gcpsig`` only, and the mirror mapped a ``scripts/`` path to nothing, so each read
``no_tests``.

The oracle for every verdict is ``run_slice``'s status legend applied to runs of the real pytest:
``killed`` when a selected test fails, ``survived`` when every one passes. The toy's map is built
by the real ``covmap.py``, its mutants by the real ``generate.collect_file``, and every case runs
``run_slice.py``'s entry point, as a campaign does (``docs/testing_instructions.md`` §2.5).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest

from scripts.mutation.generate import collect_file
from scripts.mutation.run_slice import COPY_IGNORE
from tests._system_path import SYSTEM_PATH

REPO = Path(__file__).resolve().parents[2]

#: The toy driver. ``main`` runs in process, under its test; ``banner`` only when the driver runs
#: as a program, in a ``subprocess`` coverage does not follow; ``SCALE`` is read by no test.
_DRIVER = """\
from gcpsig.m import double

SCALE = 3


def main(argv):
    return 1 + sum(double(int(a)) for a in argv)


def banner():
    return 40 + 2


if __name__ == "__main__":
    print(banner())
"""

_MODULE = "def double(x):\n    return 2 * x\n"

#: Loads the driver by path, as ``tests/supervised/phase3/test_era_hold.py`` loads the Phase-3 one.
_IN_PROCESS = """\
import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "study1_toy.py"


def test_main():
    spec = importlib.util.spec_from_file_location("study1_toy", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["1", "2"]) == 7
"""

#: Runs the driver as a program, as ``tests/controls/runners/test_start_state_configs.py`` runs
#: the Phase-3 one.
_AS_A_PROGRAM = """\
import os
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "study1_toy.py"


def test_banner():
    env = {**os.environ, "PYTHONPATH": str(_ROOT / "src")}
    done = subprocess.run(
        [sys.executable, str(_SCRIPT)], capture_output=True, text=True, env=env, check=True
    )
    assert done.stdout.strip() == "42"
"""


def _toy(root: Path) -> Path:
    """A repository with ``src/gcpsig/m.py``, the driver, and its two tests; neither test is a
    ``_driver`` file, so the driver's mirror is both (``run_slice.script_mirror_candidates``)."""
    (root / "src" / "gcpsig").mkdir(parents=True)
    (root / "src" / "gcpsig" / "__init__.py").write_text("", encoding="utf-8")
    (root / "src" / "gcpsig" / "m.py").write_text(_MODULE, encoding="utf-8")
    (root / "scripts").mkdir()
    (root / "scripts" / "study1_toy.py").write_text(_DRIVER, encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_toy_main.py").write_text(_IN_PROCESS, encoding="utf-8")
    (root / "tests" / "test_toy_program.py").write_text(_AS_A_PROGRAM, encoding="utf-8")
    return root


def _covmap(toy: Path, out: Path) -> Path:
    script = str(REPO / "scripts" / "mutation" / "covmap.py")
    for extra in (["--shard", "0", "--of", "1"], ["--merge"]):
        proc = subprocess.run(
            [sys.executable, script, "--repo", str(toy), "--out", str(out), *extra],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
    return out / "covmap.json"


def _mutant(toy: Path, file: str, line: int, operator: str) -> dict[str, Any]:
    """The one mutant ``generate`` makes with this operator on this line."""
    (found,) = [
        m for m in collect_file(toy / file, toy) if m.line == line and m.operator == operator
    ]
    return asdict(found)


def _run_slice(
    tmp_path: Path, repo: Path, mutants: list[dict[str, Any]], *extra: str
) -> subprocess.CompletedProcess[str]:
    listing = tmp_path / "mutants.jsonl"
    listing.write_text("".join(json.dumps(m) + "\n" for m in mutants), encoding="utf-8")
    return subprocess.run(
        [
            sys.executable, str(REPO / "scripts" / "mutation" / "run_slice.py"),
            "--repo", str(repo), "--mutants", str(listing),
            "--out", str(tmp_path / "results.jsonl"), "--workdir", str(tmp_path / "work"),
            "--timeout", "600", *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )  # fmt: skip


def _records(tmp_path: Path) -> dict[str, dict[str, Any]]:
    lines = (tmp_path / "results.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["mid"]: r for r in map(json.loads, lines)}


class TestADriverMutantIsScoredAsAPackageMutantIs:
    def test_each_driver_mutant_reads_the_verdict_its_tests_give_it(self, tmp_path: Path) -> None:
        """Three driver mutants and one package mutant, in one slice, against the real map.

        - ``1 + sum`` to ``1 - sum`` in ``main``: its test asserts ``main``'s value, so ``killed``,
          on the line's covering test;
        - ``SCALE = 3`` to ``4``: executed at import, read by no test, so ``survived``;
        - ``40 + 2`` to ``40 - 2`` in ``banner``: no test runs it in process, so the map has no key
          for the line and the selection is the file's covering test plus the driver's mirror,
          which holds the test that runs it as a program: ``killed``. Without that mirror this
          mutant read ``no_tests``;
        - ``2 * x`` to ``2 / x`` in the package module the driver imports: ``killed``, as ever.
        """
        toy = _toy(tmp_path / "toy")
        covmap = _covmap(toy, tmp_path / "cov")
        driver, module = "scripts/study1_toy.py", "src/gcpsig/m.py"
        main_sum = _mutant(toy, driver, 7, "arith:Add->Sub")
        scale = _mutant(toy, driver, 3, "const:int-plus1")
        banner = _mutant(toy, driver, 11, "arith:Add->Sub")
        package = _mutant(toy, module, 2, "arith:Mult->Div")

        proc = _run_slice(
            tmp_path, toy, [main_sum, scale, banner, package], "--covmap", str(covmap)
        )
        assert proc.returncode == 0, proc.stderr
        records = _records(tmp_path)

        def read(m: dict[str, Any]) -> tuple[str, str]:
            return records[m["mid"]]["status"], records[m["mid"]]["basis"]

        assert read(main_sum) == ("killed", "line")
        assert read(scale) == ("survived", "line")
        assert read(banner) == ("killed", "file")
        assert "tests/test_toy_program.py" in records[banner["mid"]]["tests"]
        assert read(package) == ("killed", "line")
        # Each was spliced into the worker's copy and restored, not into the source repository.
        assert (toy / driver).read_text(encoding="utf-8") == _DRIVER

    def test_the_worker_check_accepts_a_slice_of_driver_mutants_alone(self, tmp_path: Path) -> None:
        """No package mutant in the slice, and no coverage map: the run is not refused, and the
        driver's mutant is selected by its mirror and scored."""
        toy = _toy(tmp_path / "toy")
        mutant = _mutant(toy, "scripts/study1_toy.py", 7, "arith:Add->Sub")
        proc = _run_slice(tmp_path, toy, [mutant])
        assert proc.returncode == 0, proc.stderr
        record = _records(tmp_path)[mutant["mid"]]
        assert (record["status"], record["basis"]) == ("killed", "mirror")
        assert record["tests"] == ["tests/test_toy_main.py", "tests/test_toy_program.py"]


#: The script self-check's driver: its break is a dropped call this test catches. Built, not
#: written as one literal, so that this file is not taken for one of the driver's own tests
#: (``run_slice._script_loaders``).
_PHASE1_DRIVER = str(Path("scripts", "study1_phase1_run").with_suffix(".py"))
#: What the driver's mirror test file holds in the copy where nothing catches the break: one test
#: that passes whatever the driver does. Disabling the catching tests by name broke on 2026-12-08,
#: when round 11's follow-up added a second test that also catches the dropped call
#: (``test_check_published_code_that_moved_writes_no_record``); replacing the file cannot.
_CATCHES_NOTHING = "def test_nothing_reads_the_driver() -> None:\n    assert True\n"


def _listing_of(file: str) -> dict[str, Any]:
    """A mutants-list row naming ``file``: what ``--selfcheck`` reads to decide what to check."""
    return {
        "mid": f"{file}:1:1", "file": file, "line": 1, "end_line": 1, "col": 0, "end_col": 0,
        "operator": "const", "family": "generic", "original": "", "mutated": "",
        "context": "<module>",
    }  # fmt: skip


def _copy_without_the_catching_test(tmp_path: Path) -> Path:
    """This repository, as a worker copies it, with no test that can catch the break: the driver's
    mirror test file, the one the self-check selects, holds :data:`_CATCHES_NOTHING` alone."""
    copy = tmp_path / "source"
    shutil.copytree(REPO, copy, ignore=COPY_IGNORE)
    test_file = copy / "tests" / "acquisition" / "test_phase1_run_driver.py"
    assert test_file.is_file()
    test_file.write_text(_CATCHES_NOTHING, encoding="utf-8")
    return copy


@pytest.mark.slow
class TestTheSelfCheckOfADriverCampaign:
    """``--selfcheck`` runs a driver mutant when the mutants list names a script.

    Its break drops the Phase-1 driver's end check, ``unmoved(commit, Path(__file__))`` in
    ``_end_check`` (``run_slice.SCRIPT_SELFCHECK``), and must read ``killed``; the unmutated
    selection must read ``survived``. Each case is a real ``run_slice.py --selfcheck``, in a
    working copy with no ``.git``, as a campaign's.
    """

    def test_passes_on_the_real_tree(self, tmp_path: Path) -> None:
        proc = _run_slice(tmp_path, REPO, [_listing_of(_PHASE1_DRIVER)], "--selfcheck")
        assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-2000:]

    def test_fails_when_no_test_catches_the_dropped_call(self, tmp_path: Path) -> None:
        source = _copy_without_the_catching_test(tmp_path)
        proc = _run_slice(tmp_path, source, [_listing_of(_PHASE1_DRIVER)], "--selfcheck")
        assert proc.returncode == 1, proc.stdout[-3000:] + proc.stderr[-2000:]

    def test_a_package_campaign_does_not_run_it(self, tmp_path: Path) -> None:
        """The control on the same copy: a list naming no script checks the package alone, and the
        package's check still passes."""
        source = _copy_without_the_catching_test(tmp_path)
        proc = _run_slice(tmp_path, source, [_listing_of("src/gcpsig/m.py")], "--selfcheck")
        assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-2000:]


# ----------------------------------------------------------------------- generate: paths and spans


def _git(repo: Path, *args: str) -> str:
    env = {"PATH": SYSTEM_PATH, "HOME": str(repo), "GIT_CONFIG_NOSYSTEM": "1"}
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return done.stdout.strip()


_BASE = "".join(f"V{i} = {i}\n" for i in range(1, 11))
#: The base with three edits: ``++ 1`` inserted after line 2 (diff prints it ``+++ 1``, a file
#: header's shape, inside the first hunk), ``V5``'s value changed, and ``Q = 9`` inserted after V8.
_EDITED = (
    _BASE.replace("V2 = 2\n", "V2 = 2\n++ 1\n")
    .replace("V5 = 5", "V5 = 50")
    .replace("V8 = 8\n", "V8 = 8\nQ = 9\n")
)
#: Lines of ``_EDITED`` added since the base, counted from the construction: ``++ 1`` (3),
#: ``V5 = 50`` (6), ``Q = 9`` (10).
_ADDED = {3, 6, 10}
#: A file of the base renamed, one of its ten lines changed: only that line is added.
_RENAMED_FROM = "".join(f"R{i} = {i}\n" for i in range(1, 11))
_RENAMED_TO = _RENAMED_FROM.replace("R7 = 7", "R7 = 70")


class TestGenerateTakesScriptsAndTheAddedLinesOfABase:
    """``generate.py`` takes files as well as directories, and ``--since`` keeps a mutant when any
    line of its span is an added line of ``git diff -U0 -M BASE``, the r1/r8/r11 scope rule.

    The oracle is the construction: which lines each commit adds is known by writing it. On the
    real tree the rule reproduced r8's committed list byte for byte (819 of 855, md5
    ``a0685648…``, 2026-12-08), which this test cannot read: the list is on the campaign's branch.
    """

    def _repo(self, tmp_path: Path) -> tuple[Path, str]:
        repo = tmp_path / "repo"
        (repo / "scripts").mkdir(parents=True)
        (repo / "scripts" / "study1_a.py").write_text(_BASE, encoding="utf-8")
        (repo / "scripts" / "study1_c.py").write_text(_RENAMED_FROM, encoding="utf-8")
        _git(repo, "init", "-q")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        base = _git(repo, "rev-parse", "HEAD")
        (repo / "scripts" / "study1_a.py").write_text(_EDITED, encoding="utf-8")
        (repo / "scripts" / "study1_b.py").write_text("W = 7\n", encoding="utf-8")
        _git(repo, "mv", "scripts/study1_c.py", "scripts/study1_d.py")
        (repo / "scripts" / "study1_d.py").write_text(_RENAMED_TO, encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "edits")
        return repo, base

    def _generate(self, repo: Path, out: Path, *argv: str) -> list[dict[str, Any]]:
        """``generate.py`` as a campaign runs it: from the repository root, paths relative to it."""
        proc = subprocess.run(
            [
                sys.executable, str(REPO / "scripts" / "mutation" / "generate.py"),
                *argv, ".", str(out),
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )  # fmt: skip
        assert proc.returncode == 0, proc.stderr
        return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]

    def test_a_script_file_is_mutated_as_a_module_is(self, tmp_path: Path) -> None:
        repo, _ = self._repo(tmp_path)
        out = self._generate(repo, tmp_path / "m.jsonl", "scripts/study1_a.py")
        expected = [asdict(m) for m in collect_file(repo / "scripts" / "study1_a.py", repo)]
        assert expected and out == expected

    def test_since_keeps_exactly_the_mutants_on_added_lines(self, tmp_path: Path) -> None:
        repo, base = self._repo(tmp_path)
        files = ["scripts/study1_a.py", "scripts/study1_b.py", "scripts/study1_d.py"]
        everything = self._generate(repo, tmp_path / "all.jsonl", *files)
        kept = self._generate(repo, tmp_path / "since.jsonl", *files, "--since", base)
        added = {
            "scripts/study1_a.py": _ADDED,
            "scripts/study1_b.py": {1},
            "scripts/study1_d.py": {7},
        }
        expected = [
            m for m in everything if set(range(m["line"], m["end_line"] + 1)) & added[m["file"]]
        ]
        assert kept == expected
        # Every edited line yields a mutant, so none of them can be missing by accident.
        assert {(m["file"], m["line"]) for m in kept} == {
            (f, n) for f, lines in added.items() for n in lines
        }

    def test_a_path_that_is_not_there_is_refused(self, tmp_path: Path) -> None:
        """A mistyped driver added no mutant and the list was written regardless."""
        repo, _ = self._repo(tmp_path)
        proc = subprocess.run(
            [
                sys.executable, str(REPO / "scripts" / "mutation" / "generate.py"),
                "scripts/study1_a.py", "scripts/study1_zz.py", ".", str(tmp_path / "m.jsonl"),
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )  # fmt: skip
        assert proc.returncode != 0
        assert not (tmp_path / "m.jsonl").exists()

    def test_since_refuses_a_file_git_does_not_track(self, tmp_path: Path) -> None:
        """An untracked file has no diff, so its added lines are unknown, not none."""
        repo, base = self._repo(tmp_path)
        (repo / "scripts" / "study1_e.py").write_text("U = 1\n", encoding="utf-8")
        proc = subprocess.run(
            [
                sys.executable, str(REPO / "scripts" / "mutation" / "generate.py"),
                "scripts/study1_e.py", ".", str(tmp_path / "m.jsonl"), "--since", base,
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )  # fmt: skip
        assert proc.returncode != 0
        assert not (tmp_path / "m.jsonl").exists()
