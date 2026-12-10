"""The post-K jobs hold ``configs/`` to K (review round 11, C1).

**Why this file exists.** Every job that runs after the calibration commit K held ``src/`` and its
driver to R (``PRECOMMIT_SHA``) and nothing held ``configs/``: in a toy repository, edits committed
after K to ``rotten_eggs.json`` and to the results page's correspondence passed the guard while an
``src/`` edit was refused (Fable K4; the owner approved "the step guard also holds configs/ to K"
on 2026-12-07). Each job now reads K as the drivers' lock state does, the commit that first added
``configs/registered.yaml`` (:func:`gcpsig.audit.post_lock_freeze.calibration_commit`), and
refuses when a path under ``configs/`` is not K's, committed or in the working tree, but §7.8-D2's
freeze, which F adds after K (amendment 2026-12-05, second entry). Before K nothing is held.
The drivers' half, :func:`gcpsig.acquisition.phase1_run.configs_failures`, is tested through the
Phase-1 driver in ``tests/acquisition/test_phase1_run_driver.py``.

**How.** Each real job file is run by ``bash`` on a scratch repository with ``PRECOMMIT_SHA`` set
to its R, and an interpreter standing in for Python that records each call. The guards before
the interpreter's import check are the pin, R in HEAD's history, ``src/`` and the driver R's, and
this one; every cell changes only ``configs/`` (or a document) and the order of K, so where a job
stops tells the guards apart (``docs/testing_instructions.md`` §2.6): refused is exit 3 with the
import check never run, reached is the import check run, whatever the job does after it (the
stand-in is no driver, and some jobs then stop on a variable this file does not set).
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from gcpsig.audit.post_lock_freeze import ERA_FREEZE_REL
from tests._system_path import SYSTEM_PATH
from tests.audit.rprime_history import FIX_ENTRY, header

_ROOT = Path(__file__).resolve().parents[2]

#: Each job run after K, and the driver it holds to R beside ``src/``.
JOBS: dict[str, str] = {
    "scripts/hpc/phase1/study1_phase1_run.pbs": "scripts/study1_phase1_run.py",
    "scripts/hpc/lockin/study1_era_check.pbs": "scripts/study1_era_check.py",
    "scripts/hpc/phase3/study1_phase3_run.pbs": "scripts/study1_phase3_run.py",
    "scripts/hpc/phase4/study1_phase4_run.pbs": "scripts/study1_phase4_run.py",
    "scripts/hpc/phase4/study1_phase4_arms.pbs": "scripts/study1_phase4_arms.py",
    "scripts/hpc/phase5/study1_phase5_run.pbs": "scripts/study1_phase5_run.py",
    "scripts/hpc/battery/study1_battery_run.pbs": "scripts/study1_battery_run.py",
    "scripts/hpc/supplementaries/study1_supplementaries_run.pbs": (
        "scripts/study1_supplementaries_run.py"
    ),
}

#: Jobs that read K's ``configs/registered.yaml`` unconditionally, so refuse before K on that
#: alone: the cells before K do not apply to them.
NEEDS_K = frozenset({"scripts/hpc/lockin/study1_era_check.pbs"})

_EDIT: dict[str, str | None] = {"configs/rotten_eggs.json": '["edited"]\n'}

#: Each cell: (K committed before the change, the change, whether it is committed, reached).
#: Oracle: the owner's approval of C1, "the step guard also holds configs/ to K", with the brief's
#: "Leave untouched any step that runs before K, where configs/ may still legitimately change",
#: and the freeze's place after K (amendment 2026-12-05, second entry).
CELLS: dict[str, tuple[bool, Mapping[str, str | None], bool, bool]] = {
    "an_edit_after_k": (True, _EDIT, True, False),
    "the_correspondence_after_k": (
        True,
        {"configs/published_results_correspondence.json": "{}\n"},
        True,
        False,
    ),
    "a_deletion_after_k": (True, {"configs/rotten_eggs.json": None}, True, False),
    "an_uncommitted_edit_after_k": (True, _EDIT, False, False),
    "an_untracked_file_after_k": (True, {"configs/added.json": "{}\n"}, False, False),
    "the_freeze_after_k": (True, {ERA_FREEZE_REL: "{}\n"}, True, True),
    "the_freeze_and_an_edit_after_k": (True, {ERA_FREEZE_REL: "{}\n", **_EDIT}, True, False),
    "a_document_after_k": (True, {"docs/notes.md": "after K\n"}, True, True),
    "the_edit_before_k": (False, _EDIT, True, True),
}
#: Cells with no K at all, for the jobs that can run before it: an edit, committed or not, is
#: not held.
BEFORE_K: dict[str, bool] = {"committed": True, "uncommitted": False}


@dataclass
class Scratch:
    root: Path
    tmp: Path
    r: str

    def git(self, *args: str) -> str:
        env = {"PATH": SYSTEM_PATH, "HOME": str(self.tmp), "GIT_CONFIG_NOSYSTEM": "1"}
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=self.root,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()

    def change(self, changes: Mapping[str, str | None], *, commit: bool) -> None:
        for rel, text in changes.items():
            path = self.root / rel
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        if commit:
            self.git("add", "-A")
            self.git("commit", "-q", "-m", "a change")

    def calibrate(self) -> None:
        self.change({"configs/registered.yaml": "schema_version: 1\n"}, commit=True)

    def run(self, job: str, **extra: str) -> tuple[int, bool]:
        """Run the real job at R, with ``extra`` added to its environment; return its exit status
        and whether it reached the import check."""
        text = (_ROOT / job).read_text(encoding="utf-8")
        assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
        pinned = self.tmp / "job.pbs"
        pinned.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{self.r}"'))
        calls = self.tmp / "calls"
        calls.unlink(missing_ok=True)
        for venv in (self.root / ".venv", self.tmp / "venv"):
            (venv / "bin").mkdir(parents=True, exist_ok=True)
            python = venv / "bin" / "python"
            python.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$@\" >> {calls}\nexit 0\n")
            python.chmod(0o755)
        out = self.tmp / "out"
        values = {
            "REPO": str(self.root),
            "OUT": str(out),
            "OUTDIR": str(out),
            "STEP": "stand-in",
            "KIND": "stand-in",
            "ARM": "error_list",
            "SPAN": "tuning",
            "PROCESSED": "/processed",
            "REGISTRY": "/registry.html",
            "ARCHIVE": "/archive",
            "CALENDAR": "/calendar.json",
            "PHASE3_RECORD": "/p3.json",
            "PHASE5_RECORD": "/p5.json",
            "EGGHOSTS": "/egghosts",
            "RASTER": "/raster",
            "CAL_VENV": str(self.tmp / "venv"),
        }
        env = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "GIT_CONFIG_NOSYSTEM": "1",
            **values,
            **extra,
        }
        done = subprocess.run(
            ["bash", str(pinned)],
            cwd=self.tmp,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        reached = calls.exists() and "gcpsig.__file__" in calls.read_text()
        return done.returncode, reached


@pytest.fixture
def scratch(tmp_path: Path) -> Scratch:
    root = tmp_path / "repo"
    (root / "src" / "gcpsig").mkdir(parents=True)
    (root / "src" / "gcpsig" / "__init__.py").write_text("")
    for driver in JOBS.values():
        (root / driver).parent.mkdir(parents=True, exist_ok=True)
        (root / driver).write_text("# stand-in\n")
    (root / "configs").mkdir()
    (root / "configs" / "rotten_eggs.json").write_text("[]\n")
    (root / "configs" / "published_results_correspondence.json").write_text("[]\n")
    (root / ".gitignore").write_text(".venv/\n")
    scratch = Scratch(root, tmp_path, "")
    scratch.git("init", "-q")
    scratch.git("add", "-A")
    scratch.git("commit", "-q", "-m", "R")
    scratch.r = scratch.git("rev-parse", "HEAD")
    return scratch


@pytest.mark.parametrize("cell", list(CELLS), ids=list(CELLS))
@pytest.mark.parametrize("job", list(JOBS), ids=[Path(j).stem for j in JOBS])
def test_configs_after_k(scratch: Scratch, job: str, cell: str) -> None:
    k_first, changes, committed, reached = CELLS[cell]
    if k_first:
        scratch.calibrate()
        scratch.change(changes, commit=committed)
    else:
        scratch.change(changes, commit=committed)
        scratch.calibrate()
    status, ran = scratch.run(job)
    if reached:
        assert ran, f"{job} stopped before its import check (exit {status})"
    else:
        assert (status, ran) == (3, False)


@pytest.mark.parametrize("committed", list(BEFORE_K.values()), ids=list(BEFORE_K))
@pytest.mark.parametrize(
    "job",
    [j for j in JOBS if j not in NEEDS_K],
    ids=[Path(j).stem for j in JOBS if j not in NEEDS_K],
)
def test_before_k_configs_is_not_held(scratch: Scratch, job: str, committed: bool) -> None:
    """With no K, a dry run's scratch values (``REGISTERED``) read, so the jobs that hold K's file
    only for a real run are not refused on its absence."""
    scratch.change(_EDIT, commit=committed)
    status, ran = scratch.run(job, REGISTERED=str(scratch.tmp / "scratch_registered.yaml"))
    assert ran, f"{job} stopped before its import check (exit {status})"


def test_every_post_k_job_is_here() -> None:
    """A job that reads K's ``configs/registered.yaml`` and is pinned at R is a post-K job; each is
    in :data:`JOBS`, so a new one cannot run with ``configs/`` unheld."""
    found = {
        path.relative_to(_ROOT).as_posix()
        for path in (_ROOT / "scripts" / "hpc").rglob("*.pbs")
        if "is not K's committed file" in path.read_text(encoding="utf-8")
    }
    assert found <= set(JOBS), sorted(found - set(JOBS))


# ------------------------------------------------------------ after a new registration commit R′
# The Lock-in clause, "How R′ is made, recorded and checked" (amendment 2026-12-10, seventh entry):
# R′ is recorded in the header after R and is in force; K′, the first commit after R′ that adds
# configs/registered.yaml, is the calibration commit in force, and none until it is made. Each job
# reads the header as committed at HEAD. The history: R (the fixture), the header recording R, K,
# the freeze F; R′ from F with K's file and the freeze removed and a fix; the header recording R′
# after R; the jobs pinned at R′. K′'s registered.yaml differs from K's, so a job still reading K
# refuses at K′ and before it, where configs/ is R′'s and not K's.

#: Each cell: (K′ made, the change after it, reached).
RPRIME_CELLS: dict[str, tuple[bool, Mapping[str, str | None], bool]] = {
    "before_k_prime": (False, {}, True),
    "at_k_prime": (True, {}, True),
    "an_edit_after_k_prime": (True, _EDIT, False),
    "the_freeze_after_k_prime": (True, {ERA_FREEZE_REL: "{}\n"}, True),
}


def _through_r_prime(scratch: Scratch) -> None:
    r = scratch.r
    scratch.change({"docs/pre_registration.md": header((r, None))}, commit=True)
    scratch.calibrate()
    scratch.change({ERA_FREEZE_REL: "{}\n"}, commit=True)
    scratch.change(
        {"configs/registered.yaml": None, ERA_FREEZE_REL: None, "src/gcpsig/fix.py": "fixed\n"},
        commit=True,
    )
    scratch.r = scratch.git("rev-parse", "HEAD")
    scratch.change(
        {"docs/pre_registration.md": header((r, None), (scratch.r, FIX_ENTRY))}, commit=True
    )


#: Every job in every cell, but before K′ the jobs that read K's file unconditionally.
_RPRIME_RUNS = [
    (job, cell)
    for job in JOBS
    for cell, (k_prime, _changes, _reached) in RPRIME_CELLS.items()
    if k_prime or job not in NEEDS_K
]


@pytest.mark.parametrize(
    ("job", "cell"), _RPRIME_RUNS, ids=[f"{Path(j).stem}-{c}" for j, c in _RPRIME_RUNS]
)
def test_after_r_prime_configs_is_held_to_k_prime(scratch: Scratch, job: str, cell: str) -> None:
    k_prime, changes, reached = RPRIME_CELLS[cell]
    _through_r_prime(scratch)
    if k_prime:
        scratch.change({"configs/registered.yaml": "schema_version: 1\nat: K-prime\n"}, commit=True)
    if changes:
        scratch.change(changes, commit=True)
    status, ran = scratch.run(job, REGISTERED=str(scratch.tmp / "scratch_registered.yaml"))
    if reached:
        assert ran, f"{job} stopped before its import check (exit {status})"
    else:
        assert (status, ran) == (3, False)


@pytest.mark.parametrize("job", list(JOBS), ids=[Path(j).stem for j in JOBS])
def test_with_r_alone_k_is_read_as_before(scratch: Scratch, job: str) -> None:
    """With R alone recorded, K is the first commit that adds the file, unbounded, as before R′
    was built: here R itself, so an edit after it is held. A reading bounded at R from the first
    registration on would find no K and hold nothing."""
    scratch.change({"configs/registered.yaml": "schema_version: 1\n"}, commit=False)
    scratch.git("add", "-A")
    scratch.git("commit", "-q", "--amend", "-m", "R, holding registered.yaml")
    scratch.r = scratch.git("rev-parse", "HEAD")
    scratch.change({"docs/pre_registration.md": header((scratch.r, None))}, commit=True)
    scratch.change(_EDIT, commit=True)
    assert scratch.run(job) == (3, False)
