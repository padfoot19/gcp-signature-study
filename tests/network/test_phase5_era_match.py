"""The era-augmented match in Phase 5 (§6.7, §10; amendment 2026-12-06, fourth entry).

§10 adopts §7.8-D2's era-augmented match "in every §4.5 match the main-set analyses make, Phase 3's
and Phase 5's", and §6.7, as amended: "both the exact-set match and its fallback are drawn from the
event's roster epoch". Three parts.

**The match**, through :func:`gcpsig.network.phase5_run.prepare_phase5` on an index built here, each
day's eggs chosen and every second of each valid, so where an event's exact active-egg set lies is
known by construction. Six weeks of 2010, Monday 2010-01-04 to Sunday 2010-02-14, in two epochs
split at 2010-01-25 (§4.5's candidates are on the event's weekday, so each event has three candidate
days in each epoch). Three events at 03:00, each a case:

- a Tuesday of the first epoch, every Tuesday holding all four eggs: its exact set lies in both;
- a Thursday of the second, whose epoch holds its exact set on two days and its ±2 count, without
  egg 4, on a third: the preference must pick the exact set from within the epoch;
- a Wednesday of the second, whose epoch holds no exact-set candidate (egg 4 reports there only
  during the event's own window, and not on the epoch's other Wednesdays): the preference must fall
  back to the ±2 count within the epoch, though the first epoch holds its exact set every Wednesday.

Oracles: the epoch each baseline starts in, by the calendar's own rule (``label_of``); each
baseline's active eggs, read from the index; and, as every case's positive control, the same match
without the epochs, whose baselines leave the event's epoch. Not adopted, the match is the one
``prepare_phase5`` drew before the era match existed: the call without the keyword.

**The era check's hold**, through ``scripts/study1_phase5_run.py``'s ``main``, as
``tests/supervised/phase3/test_era_hold.py`` drives Phase 3's: the Phase-1 hold released by a
reproduced verdict at ``HEAD``, the archive's cleaning stood in as read (it has its own tests in
``test_phase5_run.py``), the freeze HEAD commits stood in at ``committed_freeze`` by one built here
whose merged epochs are the calendar above, and the era verdict written as the era check's
``compose`` writes it. Each condition of the hold is one cell exiting 3 before the archive's first
read, with the faithful verdict as its mirror; a released run hands ``prepare_phase5`` the freeze's
merged epochs only when the verdict adopts the era match, and runs it on the index above.

**The job file**: ``scripts/hpc/phase5/study1_phase5_run.pbs`` run by ``bash`` at a stand-in R, as
``test_phase1_hold.py`` runs Phase 3's: a real run passes ``ERA_VERDICT`` and refuses without one.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls import era_freeze as ef
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import ACTIVE_EGG_TOLERANCE, MatchedWindow
from gcpsig.network import phase5_run as run
from gcpsig.registered import load_registered
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import HEAD, write_phase1_verdict
from tests.controls import era_records as er
from tests.supervised.phase3.test_phase1_hold import PinnedJob
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "study1_phase5_run.py"
_JOB = _ROOT / "scripts" / "hpc" / "phase5" / "study1_phase5_run.pbs"
HOLD_REFUSED = 3
T = 900

FIRST, LAST = date(2010, 1, 4), date(2010, 2, 14)
SPLIT = date(2010, 1, 25)
#: The merged epochs: the era check's freeze below merges every epoch after the first into the
#: second.
EPOCHS = RosterEpochs(labels=("e00", er.REST), starts=(FIRST, SPLIT), last_day=LAST)
#: The freeze's calendar before the merge: E = 10 epochs, the last nine merged by er.PLAN, the
#: eight after the second a day each from 2010-02-07.
CALENDAR = er.cut_at(
    er.EPOCH_COUNT,
    starts=(FIRST, SPLIT, *(date(2010, 2, d) for d in range(7, 15))),
    last_day=LAST,
)["calendar"]
ALL = (1, 2, 3, 4)
TUESDAY = datetime(2010, 1, 12, 3, tzinfo=UTC)
THURSDAY = datetime(2010, 1, 28, 3, tzinfo=UTC)
WEDNESDAY = datetime(2010, 1, 27, 3, tzinfo=UTC)
#: The second epoch's other Wednesdays, and one of its Thursdays: eggs 1 to 3, egg 4 not reporting.
WITHOUT_EGG_4 = frozenset({date(2010, 2, 3), date(2010, 2, 10), date(2010, 2, 11)})
CONFIG = run.Phase5Config(
    effect_floor=1e-3,
    period_floor=1.437e-3,
    B=99,
    bootstrap_resamples=99,
    null_draws=30,
    exploratory_reason="unit test of Phase 5's era-augmented match",
)


def _event(i: int, start: datetime) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(seconds=T - 1)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


REGISTRY = EventRegistry(events=(_event(1, TUESDAY), _event(2, WEDNESDAY), _event(3, THURSDAY)))


def _index() -> ArchiveIndex:
    """Each day's eggs, every second valid; on the Wednesday event's day egg 4 reports only during
    the event's own window, so no other window of that day holds the event's exact set."""
    days: dict[date, DayCells] = {}
    day = FIRST
    while day <= LAST:
        valid = np.ones((len(ALL), DAY_SECONDS), dtype=bool)
        eggs: tuple[int, ...] = ALL
        if day in WITHOUT_EGG_4:
            valid, eggs = valid[:3], ALL[:3]
        elif day == WEDNESDAY.date():
            valid[3] = False
            second = WEDNESDAY.hour * 3600
            valid[3, second : second + T] = True
        days[day] = DayCells(day=day, egg_ids=eggs, packed=np.packbits(valid, axis=1))
        day += timedelta(days=1)
    return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)


INDEX = _index()
#: The period rule's blocks: prepare_phase5 carries them to the run and reads only the tiles they
#: read once, for the record's disclosure (none here).
BLOCKS: Any = SimpleNamespace(
    event_ids=(1, 2, 3), sharing_record=lambda: {"read_once": [], "partial_overlaps": []}
)
#: The function itself, as imported: the driver's tests stand a recorder in its place.
PREPARE = run.prepare_phase5


def _prepare(epochs: RosterEpochs | None, **kw: Any) -> run.PreparedPhase5:
    """``epochs`` passed as ``era_epochs``; ``None`` passes nothing, as the call was made before."""
    given: dict[str, Any] = {} if epochs is None else {"era_epochs": epochs}
    return PREPARE(
        REGISTRY,
        BLOCKS,
        index=INDEX,
        first_day=FIRST,
        last_day=LAST,
        config=CONFIG,
        **given,
        **kw,
    )


def _by_start(prepared: run.PreparedPhase5) -> dict[datetime, MatchedWindow]:
    return {w.t_start: m for w, m in prepared.matched}


@pytest.fixture(scope="module")
def adopted() -> dict[datetime, MatchedWindow]:
    return _by_start(_prepare(EPOCHS))


@pytest.fixture(scope="module")
def unadopted() -> dict[datetime, MatchedWindow]:
    """The match as it was drawn before the era match: no ``era_epochs`` passed."""
    return _by_start(_prepare(None))


def _epochs_of(m: MatchedWindow) -> set[str]:
    return {EPOCHS.label_of(b) for b in m.baselines}


def _eggs_of(start: datetime) -> tuple[int, ...]:
    return INDEX.window(start, T).active_egg_ids


class TestTheMatch:
    def test_each_event_is_planned_at_its_registered_start(
        self, adopted: dict[datetime, MatchedWindow], unadopted: dict[datetime, MatchedWindow]
    ) -> None:
        """The construction's premise: each T-window is its event's registered window, so egg 4's
        cells on the Wednesday are exactly that window's."""
        assert sorted(adopted) == sorted(unadopted) == sorted([TUESDAY, WEDNESDAY, THURSDAY])
        assert _eggs_of(WEDNESDAY) == ALL
        assert _eggs_of(WEDNESDAY - timedelta(seconds=T)) == ALL[:3]

    @pytest.mark.parametrize(
        "event", [TUESDAY, WEDNESDAY, THURSDAY], ids=["tuesday", "wednesday", "thursday"]
    )
    def test_adopted_every_baseline_is_in_its_event_s_epoch(
        self,
        adopted: dict[datetime, MatchedWindow],
        unadopted: dict[datetime, MatchedWindow],
        event: datetime,
    ) -> None:
        assert adopted[event].baselines
        assert _epochs_of(adopted[event]) == {EPOCHS.label_of(event)}
        # The positive control: without the epochs the same event's baselines leave its epoch.
        assert _epochs_of(unadopted[event]) - {EPOCHS.label_of(event)}

    def test_the_exact_set_is_preferred_within_the_epoch(
        self, adopted: dict[datetime, MatchedWindow], unadopted: dict[datetime, MatchedWindow]
    ) -> None:
        """The Thursday: its epoch holds the exact set and a ±2 day; the baselines are all the
        exact set's, from the epoch, and the ±2 day was in the pool they were preferred over."""
        m = adopted[THURSDAY]
        assert m.exact_active_set is True
        assert {_eggs_of(b) for b in m.baselines} == {ALL}
        assert _epochs_of(m) == {er.REST}
        assert m.exact_pool_size is not None and m.pool_size > m.exact_pool_size > 0
        assert unadopted[THURSDAY].exact_active_set is True
        assert "e00" in _epochs_of(unadopted[THURSDAY])

    def test_the_fallback_is_drawn_within_the_epoch(
        self, adopted: dict[datetime, MatchedWindow], unadopted: dict[datetime, MatchedWindow]
    ) -> None:
        """The Wednesday: no exact-set candidate in its epoch, so §4.5's ±2 count, from the epoch,
        though the first epoch holds its exact set; without the epochs, the exact set is drawn
        there."""
        m = adopted[WEDNESDAY]
        assert m.exact_active_set is False and m.exact_pool_size == 0
        assert _epochs_of(m) == {er.REST}
        eggs = {_eggs_of(b) for b in m.baselines}
        assert eggs == {ALL[:3]} and abs(len(ALL[:3]) - len(ALL)) <= ACTIVE_EGG_TOLERANCE
        control = unadopted[WEDNESDAY]
        assert control.exact_active_set is True
        assert _epochs_of(control) == {"e00"} and {_eggs_of(b) for b in control.baselines} == {ALL}

    def test_not_adopted_the_match_is_the_one_drawn_before(self) -> None:
        """``era_epochs=None``, what a run whose era check did not adopt the match passes, draws
        the match field for field as the call without the keyword, on the same stream."""
        before = _prepare(None)
        assert _prepare(None, era_epochs=None) == before
        assert _prepare(EPOCHS).matched != before.matched


# --------------------------------------------------------------------------- the era check's hold


def _driver() -> ModuleType:
    sys.modules.pop("study1_phase5_run_era", None)
    spec = importlib.util.spec_from_file_location("study1_phase5_run_era", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase5_run_era"] = module
    spec.loader.exec_module(module)
    return module


drv = _driver()


class _ReachedError(Exception):
    """Raised at the archive's first read, or after the match: every hold before it let it pass."""


def _reached(*_a: object, **_k: object) -> Any:
    raise _ReachedError


@dataclass
class Run:
    tmp: Path
    registered: Path
    phase1: Path
    freeze: bytes

    def argv(self, *extra: str, era: Path | None = None) -> list[str]:
        return [
            "--processed",
            str(self.tmp / "processed"),
            "--registry",
            str(self.tmp / "registry.html"),
            "--registered",
            str(self.registered),
            "--out",
            str(self.tmp / "out"),
            "--first",
            FIRST.isoformat(),
            "--last",
            LAST.isoformat(),
            "--real",
            "--phase1-verdict",
            str(self.phase1),
            *(["--era-verdict", str(era)] if era is not None else []),
            *extra,
        ]

    def verdict(self, name: str = "era_check.json", **kw: Any) -> Path:
        freeze = kw.pop("freeze", self.freeze)
        return er.write_era_verdict(self.tmp / "era" / name, freeze, git_commit=HEAD, **kw)


@pytest.fixture
def job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    """K's values at E = 10 and c = 0.5, a releasing Phase-1 verdict, the freeze HEAD commits."""
    document = _document()
    document["era_check"] = {"epoch_count": er.EPOCH_COUNT}
    data = er.freeze_bytes(calendar=CALENDAR)
    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "committed_freeze", lambda _repo: data)
    monkeypatch.setattr(drv, "read_released_cleaning", lambda *_a, **_k: {})
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: REGISTRY)
    monkeypatch.setattr(drv, "build_archive_index", _reached)
    (tmp_path / "registry.html").write_bytes(b"<html>a registry stand-in</html>")
    return Run(
        tmp=tmp_path,
        registered=_written(document, tmp_path),
        phase1=write_phase1_verdict(tmp_path / "p1" / "phase1_reproduction.json", HEAD),
        freeze=data,
    )


def _exit_code(argv: list[str]) -> int:
    with pytest.raises(SystemExit) as stop:
        drv.main(argv)
    return stop.value.code if isinstance(stop.value.code, int) else 1


def _matched_by_the_run(job: Run, monkeypatch: pytest.MonkeyPatch, era: Path) -> Any:
    """Run ``main`` on the index above to its match, and return what ``prepare_phase5`` drew with
    the epochs it was handed; the run stops before its first window is read."""
    drawn: list[Any] = []
    real = PREPARE

    def recording(*a: Any, **kw: Any) -> run.PreparedPhase5:
        prepared = real(*a, **kw)
        drawn.append((kw["era_epochs"], prepared))
        return prepared

    monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: INDEX)
    monkeypatch.setattr(drv, "headline_period_blocks", lambda *_a, **_k: BLOCKS)
    monkeypatch.setattr(run, "prepare_phase5", recording)
    monkeypatch.setattr(run, "run_phase5_on_archive", _reached)
    with pytest.raises(_ReachedError):
        drv.main(job.argv(era=era))
    ((epochs, prepared),) = drawn
    return epochs, prepared


class TestAValidVerdictReleases:
    def test_a_passing_verdict_reaches_the_archive(self, job: Run) -> None:
        with pytest.raises(_ReachedError):
            drv.main(job.argv(era=job.verdict()))

    def test_adopted_the_run_matches_within_the_freeze_s_merged_epochs(
        self, job: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert ef.read_freeze(job.freeze).merged == EPOCHS  # the freeze's merge, by hand
        epochs, prepared = _matched_by_the_run(job, monkeypatch, job.verdict(failing=("e00",)))
        assert epochs == EPOCHS
        for w, m in prepared.matched:
            assert m.baselines and _epochs_of(m) == {EPOCHS.label_of(w.t_start)}
        # The fallback within the epoch reaches the run's match too.
        assert _by_start(prepared)[WEDNESDAY].exact_active_set is False

    def test_not_adopted_the_run_s_match_is_the_one_drawn_before(
        self, job: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        epochs, prepared = _matched_by_the_run(job, monkeypatch, job.verdict())
        config = run.Phase5Config.from_registered(load_registered(job.registered))
        before = PREPARE(
            REGISTRY, BLOCKS, index=INDEX, first_day=FIRST, last_day=LAST, config=config
        )
        assert epochs is None and prepared == before
        assert _by_start(prepared)[WEDNESDAY].exact_active_set is True

    @pytest.mark.parametrize("failing", [(), ("e00",)], ids=["passes", "adopts"])
    def test_the_record_carries_the_verdict_the_freeze_and_the_decision(
        self, job: Run, monkeypatch: pytest.MonkeyPatch, failing: tuple[str, ...]
    ) -> None:
        written: list[dict[str, Any]] = []
        result = SimpleNamespace(
            primary=SimpleNamespace(
                zone=SimpleNamespace(zone="z"), carrying=SimpleNamespace(carrier="c")
            ),
            refusals={},
        )
        monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: INDEX)
        monkeypatch.setattr(drv, "headline_period_blocks", lambda *_a, **_k: BLOCKS)
        monkeypatch.setattr(run, "run_phase5_on_archive", lambda *_a, **_k: result)
        monkeypatch.setattr(run, "phase5_record", lambda *_a: {})
        monkeypatch.setattr(
            run, "write_phase5_record", lambda body, _path, **_k: written.append(body)
        )
        path = job.verdict(failing=failing)
        assert drv.main(job.argv(era=path)) == 0
        (body,) = written
        era = body["era_check"]
        assert era["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert era["freeze_sha256"] == ef.read_freeze(job.freeze).sha256
        assert era["adopted"] is bool(failing) and era["failing_epochs"] == list(failing)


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
        self, job: Run, monkeypatch: pytest.MonkeyPatch, cell: str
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
            other = er.freeze_bytes(calendar=CALENDAR, parquet={"a.parquet": "9" * 64})
            era = job.verdict("other.json", freeze=other)
        elif cell == "no-committed-freeze":

            def none(_repo: Path) -> bytes:
                raise FileNotFoundError("HEAD commits no configs/era_freeze.json")

            monkeypatch.setattr(drv, "committed_freeze", none)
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
            monkeypatch.setattr(drv, "committed_freeze", lambda _repo: nine)
            era = job.verdict("nine.json", freeze=nine)
            document = _document()
            document["era_check"] = {"epoch_count": 9}
            job.registered = _written(document, job.tmp)
        elif cell == "decision":
            assert era is not None
            doc = json.loads(era.read_text())
            doc["result"]["check"]["adopt_era_augmented_match"] = True
            era.write_text(json.dumps(doc))
        assert _exit_code(job.argv(era=era)) == HOLD_REFUSED
        assert not (job.tmp / "out").exists()


class TestADryRun:
    def test_a_dry_run_takes_no_era_verdict(self, job: Run) -> None:
        argv = [
            "--processed",
            str(job.tmp / "processed"),
            "--registry",
            str(job.tmp / "registry.html"),
            "--registered",
            str(job.registered),
            "--out",
            str(job.tmp / "out"),
            "--synthetic-stand-in",
        ]
        with pytest.raises(_ReachedError):
            drv.main(argv)
        assert _exit_code([*argv, "--era-verdict", str(job.verdict())]) == 1


# ------------------------------------------------------------------------------------ the job file


@pytest.fixture
def pinned(tmp_path: Path) -> PinnedJob:
    """Phase 5's job at a stand-in R holding ``src/``, the driver and K's file (as
    ``test_phase1_hold.py`` pins Phase 3's), with an interpreter that records each driver call."""
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_phase5_run.py").write_text("# stand-in\n")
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
    text = _JOB.read_text(encoding="utf-8")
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


class TestTheJob:
    def test_a_real_run_passes_the_era_verdict(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(KIND="real", PHASE1_VERDICT="/p1.json", ERA_VERDICT="/era.json")
        assert code == 0 and len(calls) == 1
        assert calls[0][calls[0].index("--era-verdict") + 1] == "/era.json"
        assert calls[0][calls[0].index("--phase1-verdict") + 1] == "/p1.json"

    def test_a_real_run_without_an_era_verdict_runs_nothing(self, pinned: PinnedJob) -> None:
        """Unset, and set but empty: ``set -u`` passes the second, and ``:?`` refuses it."""
        code, calls = pinned.run(KIND="real", PHASE1_VERDICT="/p1.json")
        assert code != 0 and calls == []
        code, calls = pinned.run(KIND="real", PHASE1_VERDICT="/p1.json", ERA_VERDICT="")
        assert code != 0 and calls == []

    def test_a_dry_run_passes_no_era_verdict(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(KIND="dry", REGISTERED="/scratch.yaml")
        assert code == 0 and "--era-verdict" not in calls[0]
        code, calls = pinned.run(KIND="dry", REGISTERED="/scratch.yaml", ERA_VERDICT="/v.json")
        assert code != 0 and len(calls) == 1  # the earlier call only
