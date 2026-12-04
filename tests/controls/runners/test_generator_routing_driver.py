"""``scripts/study1_generator_routing.py`` and its lock-in job (``s1-generator-routing-at-zones``).

What is checked here is the run's plumbing, not the routing (``test_generator_routing.py``):

- **c is the event-set verdict's.** Oracle: the ``selected_c`` written into a stand-in verdict; the
  record ``task`` writes must carry it, and a verdict of another control, or one without a
  selection, must write nothing.
- **compose reads one run.** Records of two commits or two values of c are refused before routing.
- **The job** (``scripts/hpc/lockin/study1_generator_routing.pbs``) at a stand-in R: an interpreter
  that records each call it gets is the oracle for what the job runs, and for what it refuses to.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.runners.event_set_calibration import CONTROL_ID

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_generator_routing.py"
_JOB = _ROOT / "scripts" / "hpc" / "lockin" / "study1_generator_routing.pbs"
SELECTED_C = 1.5


def _driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_generator_routing", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _verdict(path: Path, *, control_id: str = CONTROL_ID, result: Any = None) -> Path:
    body = {"selection": {"selected_c": SELECTED_C}} if result is None else result
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "control_id": control_id,
                "timestamp": "2026-12-05T00:00:00+00:00",
                "git_commit": "0" * 40,
                "notes": "",
                "result": body,
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def driver(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The driver with the replicate stubbed to echo its spec's c, and the code-state reads off."""
    module = _driver()

    def replicate(spec: Any, *, label: str) -> dict[str, Any]:
        return {"arm": label, "replicate": spec.replicate, "c_phi": spec.c_phi}

    monkeypatch.setattr(module.gr, "routing_replicate", replicate)
    monkeypatch.setattr(module, "start_state", lambda driver: "a" * 40)
    monkeypatch.setattr(module, "unmoved", lambda commit, driver: None)
    return module


class TestTheSelectedC:
    def test_a_task_runs_at_the_verdict_s_c(self, driver: ModuleType, tmp_path: Path) -> None:
        verdict = _verdict(tmp_path / "event_set.json")
        out = tmp_path / "records"
        argv = ["task", "--index", "900", "--event-set-verdict", str(verdict), "--out", str(out)]
        assert driver.main(argv) == 0
        (record,) = out.glob("routing_*.json")
        doc = json.loads(record.read_text(encoding="utf-8"))
        assert doc["record"]["c_phi"] == SELECTED_C
        assert doc["record"]["arm"] == "ii"  # task 900: the null arm's 800, then (ii)'s

    @pytest.mark.parametrize(
        ("control_id", "result"),
        [
            ("§6.8.2 (shuffled-event)", None),
            (CONTROL_ID, {"selection": {}}),
            (CONTROL_ID, {"rows": []}),
        ],
    )
    def test_another_verdict_writes_nothing(
        self, driver: ModuleType, tmp_path: Path, control_id: str, result: Any
    ) -> None:
        verdict = _verdict(tmp_path / "v.json", control_id=control_id, result=result)
        out = tmp_path / "records"
        argv = ["task", "--index", "0", "--event-set-verdict", str(verdict), "--out", str(out)]
        with pytest.raises(SystemExit) as refused:
            driver.main(argv)
        assert refused.value.code not in (0, None)
        assert not out.exists()

    def test_a_task_needs_a_c(self, driver: ModuleType, tmp_path: Path) -> None:
        with pytest.raises(SystemExit) as refused:
            driver.main(["task", "--index", "0", "--out", str(tmp_path / "r")])
        assert refused.value.code == 2  # argparse: one of the two is required

    def test_the_plan_reads_the_verdict_too(
        self, driver: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        seen: list[float] = []
        real = driver.gr.arm_specs

        def arm_specs(label: str, **kw: Any) -> Any:
            seen.append(kw["c_phi"])
            return real(label, **kw)

        driver.gr.arm_specs = arm_specs
        try:
            verdict = _verdict(tmp_path / "v.json")
            assert driver.main(["plan", "--event-set-verdict", str(verdict)]) == 0
        finally:
            driver.gr.arm_specs = real
        assert set(seen) == {SELECTED_C}
        assert capsys.readouterr().out.splitlines()[-1] == "3400 tasks"


class TestCompose:
    def _records(self, tmp_path: Path, rows: list[tuple[str, float]]) -> Path:
        records = tmp_path / "records"
        records.mkdir()
        for i, (commit, c) in enumerate(rows):
            doc = {
                "record": {"arm": "null", "replicate": i, "c_phi": c, "test_c_fold_aucs": [0.5]},
                "provenance": {"git_head": commit},
            }
            (records / f"routing_null_{i:04d}.json").write_text(json.dumps(doc))
        return records

    @pytest.mark.parametrize(
        "rows",
        [
            [("a" * 40, 0.5), ("a" * 40, 1.0)],
            [("a" * 40, 0.5), ("b" * 40, 0.5)],
        ],
        ids=["two values of c", "two commits"],
    )
    def test_records_of_two_runs_are_refused(
        self, driver: ModuleType, tmp_path: Path, rows: list[tuple[str, float]]
    ) -> None:
        records = self._records(tmp_path, rows)
        zones = tmp_path / "zones.json"
        zones.write_text(
            json.dumps({"effect_threshold": 0.1, "auc_floor": 0.55, "phase5_floor": None})
        )
        out = tmp_path / "routing.json"
        argv = ["compose", "--records", str(records), "--zones", str(zones), "--out", str(out)]
        with pytest.raises(SystemExit) as refused:
            driver.main(argv)
        assert refused.value.code not in (0, None)
        assert not out.exists()

    def test_records_of_one_run_compose(self, driver: ModuleType, tmp_path: Path) -> None:
        """The control for the refusal above: the same records at one commit and one c pass."""
        records = self._records(tmp_path, [("a" * 40, 0.5), ("a" * 40, 0.5)])
        zones = tmp_path / "zones.json"
        zones.write_text(
            json.dumps({"effect_threshold": 0.1, "auc_floor": 0.55, "phase5_floor": None})
        )
        out = tmp_path / "routing.json"
        argv = ["compose", "--records", str(records), "--zones", str(zones), "--out", str(out)]
        assert driver.main(argv) == 0
        assert json.loads(out.read_text())["n_null"] == 2


# ------------------------------------------------------------------------------------ the job file


def _job_code() -> str:
    return "\n".join(
        line for line in _JOB.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    )


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding the driver's path, ``PRECOMMIT_SHA`` set to
    its commit, and an interpreter that records each script call (one line a call) and answers
    ``plan`` with the plan's last line."""

    job: Path
    calls: Path
    tmp: Path
    repo: Path

    def env(self, **extra: str) -> dict[str, str]:
        return {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.tmp),
            "REPO": str(self.repo),
            "OUTDIR": str(self.tmp / "out"),
            "CAL_VENV": str(self.tmp / "venv"),
            "WORKERS": "4",
            **extra,
        }

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        done = subprocess.run(
            ["bash", str(self.job)],
            env=self.env(**env),
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        text = self.calls.read_text() if self.calls.exists() else ""
        return done.returncode, [line.split(" ") for line in text.splitlines() if line]


def _git(repo: Path, tmp: Path, *args: str) -> str:
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp), "GIT_CONFIG_NOSYSTEM": "1"}
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    return subprocess.run(
        [*git, *args], env=env, check=True, capture_output=True, text=True, timeout=60
    ).stdout.strip()


@pytest.fixture
def pinned(tmp_path: Path) -> Iterator[PinnedJob]:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_generator_routing.py").write_text("# stand-in\n")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        _git(repo, tmp_path, *args)
    sha = _git(repo, tmp_path, "rev-parse", "HEAD")
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job = tmp_path / "job.pbs"
    job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$*\" >> {calls}\n"
        # The plan's last line, unless PLAN_ANSWER replaces the whole answer.
        'if [ "$2" = "plan" ]; then printf "${PLAN_ANSWER-null 800\\n3400 tasks\\n}"; fi\n'
    )
    (venv / "python").chmod(0o755)
    (tmp_path / "event_set.json").write_text("{}")
    yield PinnedJob(job=job, calls=calls, tmp=tmp_path, repo=repo)


def _tasks(calls: list[list[str]]) -> list[list[str]]:
    return [c for c in calls if c[1] == "task"]


class TestTheJob:
    def test_an_unpinned_job_runs_nothing(self, tmp_path: Path) -> None:
        """``PRECOMMIT_SHA`` is set by editing the file at R; until then the job exits 3 before it
        starts the interpreter. Oracle: a stand-in interpreter that records any call."""
        venv = tmp_path / "venv" / "bin"
        venv.mkdir(parents=True)
        marker = tmp_path / "python_ran"
        (venv / "python").write_text(f"#!/bin/sh\ntouch {marker}\n")
        (venv / "python").chmod(0o755)
        (tmp_path / "repo").mkdir()
        done = subprocess.run(
            ["bash", str(_JOB)],
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": str(tmp_path),
                "REPO": str(tmp_path / "repo"),
                "OUTDIR": str(tmp_path / "out"),
                "CAL_VENV": str(tmp_path / "venv"),
                "STEP": "check",
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The post-lock jobs' pattern (``scripts/hpc/lockin/study1_period_floors.pbs``)."""
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'PRECOMMIT_SHA="set-at-R"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER"' in code
        assert 'git diff --quiet HEAD -- src "$DRIVER"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$DRIVER"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert "DRIVER=scripts/study1_generator_routing.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")
        assert "--c-phi" not in code  # c is read from the verdict, never typed

    def test_a_pack_runs_its_tasks_at_the_verdict(self, pinned: PinnedJob) -> None:
        """The last pack, 3,240 .. 3,399: each task once, each passed the verdict."""
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="9", EVENT_SET_VERDICT=verdict)
        assert code == 0
        tasks = _tasks(calls)
        assert sorted(int(c[c.index("--index") + 1]) for c in tasks) == list(range(3240, 3400))
        assert all(c[c.index("--event-set-verdict") + 1] == verdict for c in tasks)
        plan = [c for c in calls if c[1] == "plan"]
        assert plan == [
            ["scripts/study1_generator_routing.py", "plan", "--event-set-verdict", verdict]
        ]

    def test_the_pilot_runs_its_indices_alone(self, pinned: PinnedJob) -> None:
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(
            STEP="task", PACK="0", INDICES="0 1 800 2501", EVENT_SET_VERDICT=verdict
        )
        assert code == 0
        assert sorted(int(c[c.index("--index") + 1]) for c in _tasks(calls)) == [0, 1, 800, 2501]

    @pytest.mark.parametrize("verdict", [None, "missing.json"])
    def test_a_task_without_the_verdict_runs_nothing(
        self, pinned: PinnedJob, verdict: str | None
    ) -> None:
        env = {"STEP": "task", "PBS_ARRAY_INDEX": "0"}
        if verdict is not None:
            env["EVENT_SET_VERDICT"] = str(pinned.tmp / verdict)
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    def test_a_pack_past_the_plan_runs_nothing(self, pinned: PinnedJob) -> None:
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="10", EVENT_SET_VERDICT=verdict)
        assert code == 2 and _tasks(calls) == []

    @pytest.mark.parametrize("answer", ["", "no plan\\n"])
    def test_a_plan_without_a_count_runs_nothing(self, pinned: PinnedJob, answer: str) -> None:
        """A plan step that exits 0 without its count: the pack is not guessed."""
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(
            STEP="task", PBS_ARRAY_INDEX="0", EVENT_SET_VERDICT=verdict, PLAN_ANSWER=answer
        )
        assert code == 2 and _tasks(calls) == []

    def test_a_pin_that_is_not_a_commit_runs_nothing(self, pinned: PinnedJob) -> None:
        """``HEAD`` passes every git guard trivially (R is HEAD, so nothing differs from it); the
        pin must be a commit's hash."""
        text = pinned.job.read_text(encoding="utf-8")
        start = text.index('PRECOMMIT_SHA="') + len('PRECOMMIT_SHA="')
        pinned.job.write_text(text[:start] + "HEAD" + text[text.index('"', start) :])
        verdict = str(pinned.tmp / "event_set.json")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="0", EVENT_SET_VERDICT=verdict)
        assert code == 3 and calls == []

    @pytest.mark.parametrize("change", ["tracked", "untracked", "committed"])
    def test_code_that_moved_since_r_runs_nothing(self, pinned: PinnedJob, change: str) -> None:
        """Through the job: src/ changed in the tree, beside it, or in a commit after R."""
        verdict = str(pinned.tmp / "event_set.json")
        if change == "untracked":
            (pinned.repo / "src" / "gcpsig" / "shadow.py").write_text("")
        else:
            (pinned.repo / "src" / "gcpsig" / "__init__.py").write_text("x = 1\n")
        if change == "committed":
            _git(pinned.repo, pinned.tmp, "commit", "-q", "-am", "after R")
        code, calls = pinned.run(STEP="task", PBS_ARRAY_INDEX="0", EVENT_SET_VERDICT=verdict)
        assert code == 3 and calls == []

    def test_compose_reads_the_records_and_the_zones(self, pinned: PinnedJob) -> None:
        zones = str(pinned.tmp / "zones.json")
        Path(zones).write_text("{}")
        code, calls = pinned.run(STEP="compose", ZONES=zones)
        out = pinned.tmp / "out"
        assert code == 0
        assert calls == [
            [
                "scripts/study1_generator_routing.py",
                "compose",
                "--records",
                str(out / "records"),
                "--zones",
                zones,
                "--out",
                str(out / "routing.json"),
            ]
        ]

    @pytest.mark.parametrize("zones", [None, "", "missing.json"])
    def test_compose_without_zones_runs_nothing(self, pinned: PinnedJob, zones: str | None) -> None:
        env = {"STEP": "compose"}
        if zones is not None:
            env["ZONES"] = str(pinned.tmp / zones) if zones else ""
        code, calls = pinned.run(**env)
        assert code == 2 and calls == []

    def test_another_step_runs_nothing(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="fetch")
        assert code == 2 and calls == []
