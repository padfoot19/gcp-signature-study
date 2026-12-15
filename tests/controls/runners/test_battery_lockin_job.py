"""The ``run`` step of §9.4's battery job shares one round's commands between subjobs.

``scripts/hpc/lockin/study1_battery_lockin.pbs`` runs ``OUTDIR/owed.txt``, one harness command a
line, as one job or as an array of ``TASKS`` subjobs (2026-12-15: a 50-core job seldom fits Vanda's
free nodes, and a one-core one does). The shipped file runs here under bash, its commit pinned to a
stand-in repository's, with a stand-in interpreter that leaves one file a call. The subjobs of an
array run at the same time, as the scheduler runs them.

Oracle: the list itself. Over an array's subjobs each of its lines is called exactly once, whatever
the split; a share depends on the line's place and the split alone. An array that would run lines
twice or leave some out (no ``TASKS``, or an index outside it) is refused before any line runs. The
driver, which writes the list, is tested in ``test_battery_lockin_driver.py``.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from gcpsig.controls.runners import battery_lockin as bl
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[3]
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_battery_lockin.pbs"
_GUARDED = (
    "study1_battery_lockin.py",
    "study1_battery_calibration.py",
    "study1_period_battery_calibration.py",
    "study1_period_rule.py",
)


def _git(repo: Path, home: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        env={"PATH": SYSTEM_PATH, "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1"},
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done.stdout.strip()


@dataclass
class Job:
    """The shipped job at a stand-in R. ``calls`` is what the stand-in interpreter was asked to run,
    one string a call; a call whose arguments hold ``fails`` exits 1."""

    tmp: Path

    @property
    def out(self) -> Path:
        return self.tmp / "out"

    def owe(self, lines: list[str]) -> None:
        self.out.mkdir(exist_ok=True)
        (self.out / "owed.txt").write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")

    def start(self, **env: str) -> subprocess.Popen[str]:
        base = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp),
            "USER": "t",
            "GIT_CONFIG_NOSYSTEM": "1",
            "REPO": str(self.tmp / "repo"),
            "OUTDIR": str(self.out),
            "CAL_VENV": str(self.tmp / "venv"),
            "STEP": "run",
            "WORKERS": "2",
        }
        merged = {k: v for k, v in {**base, **env}.items() if v != "<unset>"}
        return subprocess.Popen(
            ["bash", str(self.tmp / "job.pbs")],
            env=merged,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )

    def run(self, **env: str) -> int:
        return self.start(**env).wait(timeout=120)

    def array(self, tasks: int, **env: str) -> list[int]:
        """Every subjob of ``qsub -J 0-(tasks-1) -v TASKS=tasks``, started together."""
        subjobs = [
            self.start(TASKS=str(tasks), PBS_ARRAY_INDEX=str(k), **env) for k in range(tasks)
        ]
        return [s.wait(timeout=120) for s in subjobs]

    @property
    def calls(self) -> list[str]:
        return sorted(p.read_text(encoding="utf-8") for p in (self.tmp / "calls").iterdir())

    @property
    def xargs(self) -> list[str]:
        """The arguments of the last ``xargs`` the job started."""
        return (self.tmp / "xargs").read_text(encoding="utf-8").split("\n")


@pytest.fixture
def job(tmp_path: Path) -> Job:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    for name in _GUARDED:
        (repo / "scripts" / name).write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")

    # /usr/bin/time, which a minimal host may lack, becomes a wrapper that keeps xargs's arguments.
    timed = tmp_path / "timed"
    timed.write_text(f'#!/bin/bash\nprintf "%s\\n" "$@" > {tmp_path}/xargs\nexec "$@"\n')
    timed.chmod(0o755)
    text = _JOB.read_text(encoding="utf-8")
    for old, new in (
        ('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'),
        ("/usr/bin/time -v xargs", f"{timed} xargs"),
    ):
        assert text.count(old) == 1
        text = text.replace(old, new)
    (tmp_path / "job.pbs").write_text(text, encoding="utf-8")

    calls = tmp_path / "calls"
    calls.mkdir()
    python = tmp_path / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(
        "#!/bin/bash\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'  # the job's check that gcpsig is the clone's
        f'printf "%s" "$*" > "$(mktemp {calls}/XXXXXXXXXX)"\n'
        'case "$*" in *fails*) exit 1 ;; esac\n'
    )
    python.chmod(0o755)
    return Job(tmp_path)


def _lines(n: int) -> list[str]:
    return [f"python /clone/scripts/harness.py task --index {i} --out /d/records" for i in range(n)]


def _asked(lines: list[str]) -> list[str]:
    """What the interpreter is given for ``lines``: each line without its leading ``python``."""
    return sorted(x.removeprefix("python ") for x in lines)


@pytest.mark.parametrize("tasks", [1, 2, 3, 7, 10, 13])
def test_an_array_runs_every_owed_command_exactly_once(job: Job, tasks: int) -> None:
    """10 commands over 1 to 13 subjobs: splits that divide 10, do not, and leave subjobs idle."""
    lines = _lines(10)
    job.owe(lines)
    assert job.array(tasks) == [0] * tasks
    assert job.calls == _asked(lines)


def test_the_real_first_round_is_run_exactly_once(
    job: Job, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The list the driver's own ``owed`` step writes first: the outage ladder's shares and the
    period rule's sizing, whose lines carry each harness's real arguments."""
    from tests.controls.runners import test_battery_lockin_driver as lt

    g = lt._period_geometry()
    by_name = {bl.GATE_GEOMETRY: g, bl.UNTHINNED_GEOMETRY: lt._unthinned(g)}
    monkeypatch.setattr(lt.d, "_period_geometry", lambda lock, name="main": by_name[name])
    job.out.mkdir()
    lt._lock(job.out)
    assert lt.d.main(["owed", "--out", str(job.out)]) == 0
    lines = (job.out / lt.d.OWED_FILE).read_text("utf-8").splitlines()
    assert len(lines) > 2 * lt.cal.OUTAGE_LADDER_REPLICATES
    assert len(set(lines)) == len(lines)
    assert job.array(8, WORKERS="4") == [0] * 8
    assert job.calls == _asked(lines)


def test_one_job_without_tasks_runs_every_command(job: Job) -> None:
    """The submission the file has always taken: no array, no ``TASKS``."""
    lines = _lines(5)
    job.owe(lines)
    assert job.run() == 0
    assert job.calls == _asked(lines)


def test_a_share_is_the_same_whenever_its_subjob_runs(job: Job) -> None:
    """Subjob 1 of 4 alone runs places 1, 5 and 9, and its list file names them."""
    lines = _lines(10)
    job.owe(lines)
    assert job.run(TASKS="4", PBS_ARRAY_INDEX="1") == 0
    share = [lines[1], lines[5], lines[9]]
    assert job.calls == _asked(share)
    assert (job.out / "logs" / "battery_run_01.txt").read_text("utf-8").splitlines() == share


def test_task_names_a_subjob_without_an_array(job: Job) -> None:
    """``TASK`` in place of the scheduler's index, as the other lock-in jobs take it."""
    lines = _lines(6)
    job.owe(lines)
    assert job.run(TASKS="3", TASK="2") == 0
    assert job.calls == _asked([lines[2], lines[5]])


@pytest.mark.parametrize(
    "env",
    [
        {"PBS_ARRAY_INDEX": "0"},  # an array that did not say how many: each would run every line
        {"TASK": "1"},
        {"TASKS": "4"},  # shared, but no share named
        {"TASKS": "4", "PBS_ARRAY_INDEX": "4"},  # -J 1-4 for -J 0-3
        {"TASKS": "0", "PBS_ARRAY_INDEX": "0"},
        {"TASKS": "four", "PBS_ARRAY_INDEX": "0"},
        {"TASKS": "4", "TASK": "-1"},
    ],
    ids=lambda env: ",".join(f"{k}={v}" for k, v in env.items()),
)
def test_a_split_that_would_repeat_or_lose_commands_is_refused(
    job: Job, env: dict[str, str]
) -> None:
    job.owe(_lines(8))
    assert job.run(**env) == 2
    assert job.calls == []


def test_a_pilot_shares_out_the_first_commands_alone(job: Job) -> None:
    lines = _lines(9)
    job.owe(lines)
    assert job.array(3, PILOT="5") == [0] * 3
    assert job.calls == _asked(lines[:5])


def test_an_empty_round_runs_nothing_and_ends_well(job: Job) -> None:
    job.owe([])
    assert job.array(2) == [0, 0]
    assert job.calls == []


def test_a_failed_command_fails_its_own_subjob_after_the_rest_of_its_share(job: Job) -> None:
    lines = _lines(6)
    lines[1] += " --fails"
    job.owe(lines)
    ended = job.array(2)
    assert ended[0] == 0 and ended[1] != 0
    assert job.calls == _asked(lines)


@pytest.mark.parametrize(
    ("env", "workers"),
    [
        ({"WORKERS": "<unset>", "NCPUS": "12"}, "12"),  # the cores the scheduler gave
        ({"WORKERS": "3", "NCPUS": "12"}, "3"),
        ({"WORKERS": "<unset>"}, "50"),  # the file's own request
    ],
    ids=["the job's cores", "named", "neither"],
)
def test_a_smaller_job_runs_no_more_at_once_than_its_cores(
    job: Job, env: dict[str, str], workers: str
) -> None:
    job.owe(_lines(2))
    assert job.run(**env) == 0
    assert job.xargs[job.xargs.index("-P") + 1] == workers


@pytest.mark.parametrize(
    ("loads", "status"),
    [("git/2.45.1-GCCcore-13.3.0", 0), ("git/2.40.0", 0), ("none", 3)],
    ids=["the free nodes' module", "the paid nodes' module", "no module has it"],
)
def test_a_node_without_git_takes_it_from_whichever_module_has_it(
    job: Job, loads: str, status: int
) -> None:
    """Vanda's free-queue nodes have no git of their own. ``module`` here is a shell function, as
    the cluster's is: it puts git on PATH for the one name that node has, and fails for another."""
    tools, held = job.tmp / "tools", job.tmp / "held"
    tools.mkdir()
    held.mkdir()
    for name in "awk bash cat date head hostname mkdir mktemp sed tee wc xargs".split():
        found = shutil.which(name, path=SYSTEM_PATH)
        assert found is not None
        (tools / name).symlink_to(found)
    git = shutil.which("git", path=SYSTEM_PATH)
    assert git is not None
    (held / "git").symlink_to(git)
    module = f'() {{ [ "$2" = "{loads}" ] && export PATH="$PATH:{held}"; }}'
    lines = _lines(3)
    job.owe(lines)
    assert job.run(PATH=str(tools), **{"BASH_FUNC_module%%": module}) == status
    assert job.calls == (_asked(lines) if status == 0 else [])
