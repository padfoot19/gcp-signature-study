"""The era match in the supplementaries' and the battery's rebuilds (§10; amendment 2026-12-06, 4th).

§10 adopts §7.8-D2's era-augmented match, once any epoch fails, "in every §4.5 match the main-set
analyses make" (amendment 2026-12-06, fourth entry). The supplementaries' job
(``scripts/study1_supplementaries_run.py``) and the battery's (``scripts/study1_battery_run.py``)
each rebuild two from the archive, Phase 3's (``prepare_phase3``) and Phase 5's
(``prepare_phase5``), so each is released by the era check's verdict as Phase 3's and Phase 5's
jobs are. Three parts, each for both drivers.

**The era check's hold**, through each script's ``main``, as
``tests/network/test_phase5_era_match.py`` drives Phase 5's: the Phase-1 hold released by a
reproduced verdict at ``HEAD``, the archive's cleaning stood in as read (it has its own tests in
each driver's suite), the freeze HEAD commits stood in at ``committed_freeze`` by
:func:`tests.controls.era_records.freeze_bytes`'s, and the era verdict written as the era check's
``compose`` writes it (:func:`tests.controls.era_records.write_era_verdict`). Each condition of the
hold is one cell exiting 3 before the archive's first read, with the faithful verdict as its
mirror; the hold is met after the Phase-1 hold and the cleaning's check; a dry run given a verdict
is refused (exit 1, not the hold's 3), and without one reaches the archive.

**What reaches the matches**: a released run hands ``prepare_phase3`` and ``prepare_phase5`` (the
supplementaries' through ``run_supplementaries`` and ``lagged_correlation``, the battery's directly)
the freeze's merged epochs exactly when the verdict adopts the era match, and ``None`` otherwise.
Oracle: the merged epochs read from the freeze by :func:`gcpsig.controls.era_freeze.read_freeze`.
That the record carries the decision the hold returned is each driver suite's
(``test_supplementaries_run.py``, ``test_battery_run_driver.py``: ``era_check``).

**The job files**, run by ``bash`` at a stand-in R as ``test_phase1_hold.py`` runs Phase 3's: a real
run passes ``ERA_VERDICT`` and runs nothing without one; a dry run passes none and refuses one.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_run as br
from gcpsig.controls import era_freeze as ef
from gcpsig.supervised import supplementaries_run as sr
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import HEAD, write_phase1_verdict
from tests.controls import era_records as er
from tests.supervised.phase3.test_phase1_hold import PinnedJob
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[2]
DRIVERS = ("supplementaries", "battery")
_SCRIPTS = {
    "supplementaries": _ROOT / "scripts" / "study1_supplementaries_run.py",
    "battery": _ROOT / "scripts" / "study1_battery_run.py",
}
_JOBS = {
    "supplementaries": _ROOT
    / "scripts"
    / "hpc"
    / "supplementaries"
    / "study1_supplementaries_run.pbs",
    "battery": _ROOT / "scripts" / "hpc" / "battery" / "study1_battery_run.pbs",
}
HOLD_REFUSED = 3


def _load(name: str) -> ModuleType:
    key = f"rebuild_era_{name}"
    sys.modules.pop(key, None)
    spec = importlib.util.spec_from_file_location(key, _SCRIPTS[name])
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    spec.loader.exec_module(module)
    return module


class _ReachedError(Exception):
    """Raised at the archive's first read, or at a match: every hold before it let the run pass."""


def _reached(*_a: object, **_k: object) -> Any:
    raise _ReachedError


#: The Phase-3 record's carrying reading, as ``read_carrying_reading`` returns it, stood in: the
#: record's own checks have their tests in each driver's suite.
CARRYING = sr.CarryingReading(
    carrier="central",
    carrying_half="flip",
    period_event_ids=(),
    statistic=1.0,
    path="/p3/phase3_record.json",
    sha256="e" * 64,
)


@dataclass
class Job:
    name: str
    module: ModuleType
    tmp: Path
    registered: Path
    phase1: Path
    freeze: bytes

    def argv(self, *, era: Path | None = None, real: bool = True) -> list[str]:
        out = [
            "--processed",
            str(self.tmp / "processed"),
            "--registry",
            str(self.tmp / "registry.html"),
            "--registered",
            str(self.registered),
            "--phase3-record",
            str(self.tmp / "phase3_record.json"),
            "--out",
            str(self.tmp / "out"),
        ]
        if self.name == "battery":
            out += [
                "--phase5-record",
                str(self.tmp / "phase5_record.json"),
                "--egghosts",
                str(self.tmp / "egghosts.csv"),
                "--raster",
                str(self.tmp / "population.tif"),
            ]
        out += (
            ["--real", "--phase1-verdict", str(self.phase1)] if real else ["--synthetic-stand-in"]
        )
        return [*out, *(["--era-verdict", str(era)] if era is not None else [])]

    def verdict(self, name: str = "era_check.json", **kw: Any) -> Path:
        freeze = kw.pop("freeze", self.freeze)
        return er.write_era_verdict(self.tmp / "era" / name, freeze, git_commit=HEAD, **kw)


@pytest.fixture(params=DRIVERS)
def job(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Job:
    """K's values at E = 10 and c = 0.5, a releasing Phase-1 verdict at HEAD, the freeze HEAD
    commits, the Phase-3 (and the battery's Phase-5) record's reading stood in, and the archive's
    first read raising :class:`_ReachedError`. The battery's locked datasets are stood in as failing
    their checks, so none is read (§10 demotes their readers; their reading has its own tests)."""
    name = request.param
    module = _load(name)
    document = _document()
    document["era_check"] = {"epoch_count": er.EPOCH_COUNT}
    data = er.freeze_bytes()
    monkeypatch.setattr(module, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(module, "committed_freeze", lambda _repo: data)
    monkeypatch.setattr(module, "read_released_cleaning", lambda *_a, **_k: {})
    monkeypatch.setattr(module, "load_event_registry", lambda _path: "a registry")
    monkeypatch.setattr(module, "build_archive_index", _reached)
    monkeypatch.setattr(sr, "read_carrying_reading", lambda *_a, **_k: CARRYING)
    if name == "battery":
        monkeypatch.setattr(
            br,
            "read_phase5_carrier",
            lambda *_a, **_k: sr.Phase5Carrier(
                carrier="central",
                event_ids=(),
                period_event_ids=(),
                path="/p5/phase5_record.json",
                sha256="f" * 64,
            ),
        )
        monkeypatch.setattr(
            aux,
            "read_manifest",
            lambda _path: dict.fromkeys(("egghosts", "raster")) | {"event_category": None},
        )
        monkeypatch.setattr(
            aux, "check", lambda _path, _frozen: SimpleNamespace(failure="stood in: not read")
        )
    (tmp_path / "registry.html").write_bytes(b"<html>a registry stand-in</html>")
    return Job(
        name=name,
        module=module,
        tmp=tmp_path,
        registered=_written(document, tmp_path),
        phase1=write_phase1_verdict(tmp_path / "p1" / "phase1_reproduction.json", HEAD),
        freeze=data,
    )


def _exit_code(job: Job, argv: list[str]) -> int:
    with pytest.raises(SystemExit) as stop:
        job.module.main(argv)
    return stop.value.code if isinstance(stop.value.code, int) else 1


class TestAValidVerdictReleases:
    def test_a_passing_verdict_reaches_the_archive(self, job: Job) -> None:
        with pytest.raises(_ReachedError):
            job.module.main(job.argv(era=job.verdict()))

    def test_the_hold_is_met_after_the_phase1_hold_and_the_cleaning(
        self, job: Job, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Without a releasing Phase-1 verdict, the Phase-1 hold refuses (exit 3) and the era
        check's is not asked; with an archive that is not the verdict's cleaning, the cleaning's
        check refuses (exit 1) and it is not asked either."""
        asked: list[object] = []
        monkeypatch.setattr(job.module, "admit_era_verdict", lambda *a, **k: asked.append(a))
        argv = job.argv(era=job.verdict())
        no_verdict = (
            argv[: argv.index("--phase1-verdict")] + argv[argv.index("--phase1-verdict") + 2 :]
        )
        assert _exit_code(job, no_verdict) == HOLD_REFUSED

        def another(*_a: object, **_k: object) -> Any:
            raise ValueError("the archive is not the cleaning the verdict names")

        monkeypatch.setattr(job.module, "read_released_cleaning", another)
        assert _exit_code(job, argv) == 1
        assert asked == []


class TestAnInvalidVerdictHoldsTheRun:
    @pytest.mark.parametrize(
        "cell",
        [
            "none",
            "absent",
            "other-commit",
            "dry-run",
            "other-freeze",
            "no-committed-freeze",
            "archive",
            "c",
            "E",
            "E-not-ten",
            "decision",
        ],
    )
    def test_each_cell_exits_3_before_the_archive(
        self, job: Job, monkeypatch: pytest.MonkeyPatch, cell: str
    ) -> None:
        era: Path | None = job.verdict()
        if cell == "none":
            era = None
        elif cell == "absent":
            era = job.tmp / "era" / "nothing.json"
        elif cell == "other-commit":
            era = er.write_era_verdict(
                job.tmp / "era" / "other.json", job.freeze, git_commit="d" * 40
            )
        elif cell == "dry-run":
            era = job.verdict("dry.json", kind=ef.STAND_IN)
        elif cell == "other-freeze":
            other = er.freeze_bytes(parquet={"a.parquet": "9" * 64})
            era = job.verdict("other.json", freeze=other)
        elif cell == "no-committed-freeze":

            def none(_repo: Path) -> bytes:
                raise FileNotFoundError("HEAD commits no configs/era_freeze.json")

            monkeypatch.setattr(job.module, "committed_freeze", none)
        elif cell == "archive":
            (job.tmp / "processed").mkdir()
            (job.tmp / "processed" / "2001.parquet").write_bytes(b"not the frozen archive")
        elif cell == "c":
            era = job.verdict("c.json", c_phi=1.0)
        elif cell == "E":
            document = _document()
            document["era_check"] = {"epoch_count": er.EPOCH_COUNT - 1}
            job.registered = _written(document, job.tmp)
        elif cell == "E-not-ten":
            # The freeze and the run's file agree, at E = 9: E is ten by rule (amendment
            # 2026-12-08, seventh entry; review round 7's E guard).
            nine = er.freeze_bytes(**er.cut_at(9))
            monkeypatch.setattr(job.module, "committed_freeze", lambda _repo: nine)
            era = job.verdict("nine.json", freeze=nine)
            document = _document()
            document["era_check"] = {"epoch_count": 9}
            job.registered = _written(document, job.tmp)
        elif cell == "decision":
            assert era is not None
            doc = json.loads(era.read_text())
            doc["result"]["check"]["adopt_era_augmented_match"] = True
            era.write_text(json.dumps(doc))
        assert _exit_code(job, job.argv(era=era)) == HOLD_REFUSED
        assert not (job.tmp / "out").exists()


class TestADryRun:
    def test_a_dry_run_takes_no_era_verdict(
        self, job: Job, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        asked: list[object] = []
        monkeypatch.setattr(job.module, "admit_era_verdict", lambda *a, **k: asked.append(a))
        with pytest.raises(_ReachedError):
            job.module.main(job.argv(real=False))
        assert _exit_code(job, job.argv(real=False, era=job.verdict())) == 1
        assert asked == [] and not (job.tmp / "out").exists()


def _matched_by_the_run(job: Job, monkeypatch: pytest.MonkeyPatch, era: Path) -> dict[str, object]:
    """Run ``main`` to its rebuilt matches, and return the epochs each ``prepare`` was handed.

    The two prepares record their ``era_epochs``; Phase 3's returns a stand-in, and the run stops
    at Phase 5's. Between them the analyses that read Phase 3's matches are stood in: they read
    none of the epochs."""
    seen: dict[str, object] = {}

    def prepare3(*_a: Any, **kw: Any) -> Any:
        seen["phase3"] = kw["era_epochs"]
        return SimpleNamespace(period=SimpleNamespace(event_ids=()))

    def prepare5(*_a: Any, **kw: Any) -> Any:
        seen["phase5"] = kw["era_epochs"]
        raise _ReachedError

    monkeypatch.setattr(job.module, "build_archive_index", lambda *_a, **_k: "an index")
    monkeypatch.setattr(job.module, "prepare_phase3", prepare3)
    if job.name == "supplementaries":
        monkeypatch.setattr(sr, "per_event_reading", lambda *_a, **_k: None)
        monkeypatch.setattr(sr, "sub_window_scan", lambda *_a, **_k: (None, ()))
        monkeypatch.setattr(sr, "prepare_phase5", prepare5)
    else:
        monkeypatch.setattr(br, "headline_events", lambda *_a, **_k: [])
        monkeypatch.setattr(
            br, "central_battery_data", lambda *_a, **_k: SimpleNamespace(event_ids=())
        )
        monkeypatch.setattr(job.module, "prepare_phase5", prepare5)
    with pytest.raises(_ReachedError):
        job.module.main(job.argv(era=era))
    return seen


class TestWhatReachesTheMatches:
    def test_adopted_both_rebuilds_match_within_the_freeze_s_merged_epochs(
        self, job: Job, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        merged = ef.read_freeze(job.freeze).merged
        seen = _matched_by_the_run(job, monkeypatch, job.verdict(failing=("e00",)))
        assert seen == {"phase3": merged, "phase5": merged}

    def test_not_adopted_both_rebuilds_take_the_match_drawn_before(
        self, job: Job, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen = _matched_by_the_run(job, monkeypatch, job.verdict())
        assert seen == {"phase3": None, "phase5": None}


# ------------------------------------------------------------------------------------ the job file


@pytest.fixture(params=DRIVERS)
def pinned(request: pytest.FixtureRequest, tmp_path: Path) -> PinnedJob:
    """The driver's job at a stand-in R holding ``src/``, the driver and K's file (as
    ``test_phase1_hold.py`` pins Phase 3's), with an interpreter that records each driver call,
    and the records and datasets each job requires named."""
    name = request.param
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / _SCRIPTS[name].name).write_text("# stand-in\n")
    (repo / "configs").mkdir()
    (repo / "configs" / "registered.yaml").write_text("# K's file, a stand-in\n")
    (repo / ".gitignore").write_text(".venv/\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    text = _JOBS[name].read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    pbs = tmp_path / "job.pbs"
    pbs.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = repo / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
    )
    (venv / "python").chmod(0o755)
    return PinnedJob(job=pbs, calls=calls, tmp=tmp_path)


#: What each job requires beside its kind's verdicts: the two records, and the battery's datasets.
_REQUIRED = {
    "PHASE3_RECORD": "/p3.json",
    "PHASE5_RECORD": "/p5.json",
    "EGGHOSTS": "/egghosts.csv",
    "RASTER": "/population.tif",
    "NCPUS": "8",
}


class TestTheJob:
    def test_a_real_run_passes_the_era_verdict(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(
            KIND="real", PHASE1_VERDICT="/p1.json", ERA_VERDICT="/era.json", **_REQUIRED
        )
        assert code == 0 and len(calls) == 1
        assert calls[0][calls[0].index("--era-verdict") + 1] == "/era.json"
        assert calls[0][calls[0].index("--phase1-verdict") + 1] == "/p1.json"

    def test_a_real_run_without_an_era_verdict_runs_nothing(self, pinned: PinnedJob) -> None:
        """Unset, and set but empty: ``set -u`` passes the second, and ``:?`` refuses it."""
        code, calls = pinned.run(KIND="real", PHASE1_VERDICT="/p1.json", **_REQUIRED)
        assert code != 0 and calls == []
        code, calls = pinned.run(
            KIND="real", PHASE1_VERDICT="/p1.json", ERA_VERDICT="", **_REQUIRED
        )
        assert code != 0 and calls == []

    def test_a_dry_run_passes_no_era_verdict(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(KIND="dry", REGISTERED="/scratch.yaml", **_REQUIRED)
        assert code == 0 and "--era-verdict" not in calls[0]
        code, calls = pinned.run(
            KIND="dry", REGISTERED="/scratch.yaml", ERA_VERDICT="/v.json", **_REQUIRED
        )
        assert code != 0 and len(calls) == 1  # the earlier call only
