"""The Phase-1 run's steps, through the driver's command line, and its job file.

Every step is driven through ``scripts/study1_phase1_run.py``'s ``main``, with three things
substituted: the commit checks (``start_state``, ``unmoved``), the lock state (``read_lock_state``,
which ``tests/acquisition/test_phase1_run.py`` checks against git), and the server
(``phase1_run.download_archive``, by :class:`~tests.acquisition.phase1_days.FakeServer`). An
autouse fixture puts a raiser where the server goes, so no test reaches the network by forgetting.

A guard is shown to fire by **where** the step stopped (``docs/testing_instructions.md`` §2.5 and
§2.6): the server, the cleaning (``phase1_run.clean_archive``) or the reproduction
(``phase1_run.reproduce_published_result``) is replaced by a stub that raises
:class:`~tests.acquisition.phase1_days.ReachedError`, so a refusal is an exit before it, and every
refusal has a mirror that reaches the stub. An order refusal exits 3, any other refusal 1, so the
two kinds of guard are told apart by type, not by wording.

Oracles: the Lock-in clause for the order, quoted where a test turns on it; the bytes the
substituted server sent, hashed here, for the manifest; ``clean_archive`` run directly on the same
files for the cleaning; the seconds each synthetic day was written with, by set arithmetic, for the
coverage; and ``reproduce_published_result`` run directly on the same inputs for the reproduction's
report, which is self-consistency (§3): it shows the driver records the module's report unchanged
and that coverage changes no Z, and leaves §11's arithmetic to ``test_reproduction.py``.
"""

from __future__ import annotations

import functools
import gzip
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest
import requests
import requests_mock as rm_module

from gcpsig.acquisition import failure_disclosed, phase1_run, reproduction
from gcpsig.acquisition.clean import clean_archive
from gcpsig.acquisition.day_of_year import (
    archive_day_statistics,
    calendar_profile,
    new_year_departure,
)
from gcpsig.acquisition.days_not_held import load_days_not_held
from gcpsig.acquisition.download import DAILY_URL_TEMPLATE, download_archive
from gcpsig.acquisition.phase1_run import (
    CLEAN_RECORD,
    DAY_OF_YEAR_CONTROL_ID,
    DAY_OF_YEAR_DECIDES,
    DAY_OF_YEAR_FILE,
    FETCH_COMPLETENESS,
    FETCH_MANIFEST,
    VERDICT_FILE,
    LockState,
    day_of_year_construction,
    departure_record,
    read_manifest,
)
from gcpsig.acquisition.registry import load_event_registry
from gcpsig.acquisition.reproduction import (
    load_published_correspondence,
    load_published_results,
    reproduce_published_result,
    reproduction_report,
)
from gcpsig.acquisition.rotten_list import PROSE_ARM_SPEC_PATH
from gcpsig.audit import post_lock_freeze
from gcpsig.audit.post_lock_freeze import ERA_FREEZE_REL
from gcpsig.controls.phase4_run import build_main_set_clone
from gcpsig.controls.runners._verdict import read_verdict_envelope
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import (
    AFTER_K,
    AFTER_R,
    BROKEN_RELEASES,
    DRAFT,
    EGGS,
    HEAD,
    FakeServer,
    ReachedError,
    break_release,
    day_bytes,
    write_phase1_verdict,
    write_release,
)
from tests.acquisition.test_phase1_run import _record_r, _Repo
from tests.controls.gcp_days import write_gcp_day
from tests.test_registered import _document, _written

UTC = timezone.utc
_ROOT = Path(__file__).resolve().parents[2]
_DRIVER = _ROOT / "scripts" / "study1_phase1_run.py"
_JOB = _ROOT / "scripts" / "hpc" / "phase1" / "study1_phase1_run.pbs"

#: The spans, shrunk to four days around the sets' boundary, the sets still tiling the span.
TUNING = (date(1999, 12, 30), date(1999, 12, 31))
MAIN = (date(2000, 1, 1), date(2000, 1, 2))
#: Each day's seconds from midnight: the second main-set day has a 300-second hole.
SECONDS: dict[date, list[int]] = {
    date(1999, 12, 30): list(range(1200)),
    date(1999, 12, 31): list(range(1200)),
    date(2000, 1, 1): list(range(2000)),
    date(2000, 1, 2): [*range(600), *range(900, 1200)],
}
OSF = "osf.io/abcde, the update filing K"


def _load_driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase1_run", _DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


drv = _load_driver()


#: ``requests``' own send, kept for the tests that answer GCP's route with ``requests_mock``.
_REQUEST = requests.Session.request


def _refuse_network(*_args: object, **_kwargs: object) -> Any:
    raise AssertionError("a Phase-1 test reached the network or a fetcher it did not substitute")


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(phase1_run, "download_archive", _refuse_network)
    monkeypatch.setattr(requests.Session, "request", _refuse_network)
    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    monkeypatch.setitem(phase1_run.SPANS, "tuning", TUNING)
    monkeypatch.setitem(phase1_run.SPANS, "main", MAIN)
    monkeypatch.setitem(phase1_run.SPANS, "archive", (TUNING[0], MAIN[1]))


def _at(monkeypatch: pytest.MonkeyPatch, state: LockState) -> None:
    monkeypatch.setattr(drv, "read_lock_state", lambda _repo, driver: state)


def run(*argv: str) -> int:
    """Run the driver; a refusal's exit status (an order refusal 3, any other 1)."""
    try:
        return int(drv.main(list(argv)))
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> FakeServer:
    fake = FakeServer()
    for day, seconds in SECONDS.items():
        fake.serve([day], seconds)
    monkeypatch.setattr(phase1_run, "download_archive", fake)
    return fake


def _stub(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    def reached(*_args: object, **_kwargs: object) -> Any:
        raise ReachedError(name)

    monkeypatch.setattr(phase1_run, name, reached)


def _days(span: tuple[date, date]) -> list[date]:
    return [span[0] + timedelta(days=i) for i in range((span[1] - span[0]).days + 1)]


def _fetch_all(monkeypatch: pytest.MonkeyPatch, raw: Path) -> None:
    _at(monkeypatch, AFTER_R)
    assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
    _at(monkeypatch, AFTER_K)
    assert run("fetch", "--raw", str(raw), "--span", "main", "--k-osf-update", OSF) == 0


def _build_clone(raw: Path, tmp: Path, git_head: str = HEAD) -> Path:
    """The main-set clone, built by the Phase-4 driver's construction at ``git_head``."""
    clone_archive = tmp / "clone_archive"
    build_main_set_clone(raw, tmp / "clone_raw", clone_archive, git_head=git_head)
    return clone_archive


# -------------------------------------------------------------------------------------- the fetch


class TestTheFetch:
    def test_before_r_the_fetch_requests_nothing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """The Lock-in clause: "the tuning set's files, which are read only after registration"."""
        _at(monkeypatch, DRAFT)
        assert run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning") == 3
        assert server.calls == []
        assert not (tmp_path / "raw").exists()
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning") == 0
        assert server.calls == _days(TUNING)

    def test_the_main_set_waits_for_k(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """ "Before any main-set file is read: K's hash and the manifest are filed on OSF"."""
        raw = str(tmp_path / "raw")
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", raw, "--span", "main", "--k-osf-update", OSF) == 3
        assert server.calls == []
        _at(monkeypatch, AFTER_K)
        assert run("fetch", "--raw", raw, "--span", "main", "--k-osf-update", OSF) == 0
        assert server.calls == _days(MAIN)

    @pytest.mark.parametrize("osf", [None, "", "   "], ids=["unnamed", "empty", "blank"])
    def test_the_main_set_needs_the_osf_update_named(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer, osf: str | None
    ) -> None:
        _at(monkeypatch, AFTER_K)
        argv = ["fetch", "--raw", str(tmp_path / "raw"), "--span", "main"]
        assert run(*argv, *([] if osf is None else ["--k-osf-update", osf])) == 3
        assert server.calls == []

    def test_each_day_is_recorded_with_the_bytes_the_server_sent(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _fetch_all(monkeypatch, raw)
        manifest = read_manifest(raw)
        assert set(manifest) == set(SECONDS)
        for day, rec in manifest.items():
            assert rec.status == "fetched"
            assert rec.sha256 == hashlib.sha256(server.served[day]).hexdigest()
            assert rec.size == len(server.served[day])
        runs = [json.loads(line) for line in (raw / FETCH_MANIFEST).read_text().splitlines()]
        runs = [doc for doc in runs if doc["kind"] == "run"]
        assert [(doc["span"], doc["osf_k_update"]) for doc in runs] == [
            ("tuning", None),
            ("main", OSF),
        ]
        assert runs[1]["lock_state"]["calibration_commit"] == AFTER_K.calibration_commit

    def test_a_second_fetch_asks_only_for_what_is_missing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = str(tmp_path / "raw")
        late = TUNING[1]
        served = server.served.pop(late)
        server.failing.add(late)
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", raw, "--span", "tuning") == 0
        assert read_manifest(Path(raw))[late].status == "failed"
        server.failing.clear()
        server.served[late] = served
        server.calls.clear()
        assert run("fetch", "--raw", raw, "--span", "tuning") == 0
        assert server.calls == [late]
        assert read_manifest(Path(raw))[late].status == "fetched"
        server.calls.clear()
        assert run("fetch", "--raw", raw, "--span", "tuning") == 0
        assert server.calls == []

    def test_an_absent_day_is_asked_for_again(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = str(tmp_path / "raw")
        server.served.pop(TUNING[0])
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", raw, "--span", "tuning") == 0
        assert read_manifest(Path(raw))[TUNING[0]].status == "absent"
        server.calls.clear()
        assert run("fetch", "--raw", raw, "--span", "tuning") == 0
        assert server.calls == [TUNING[0]]

    def test_a_recorded_file_that_is_gone_stops_the_fetch(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        (raw / f"basketdata-{TUNING[0].isoformat()}.csv.gz").unlink()
        server.calls.clear()
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 1
        assert server.calls == []

    def test_a_killed_write_is_cut_before_the_next_line(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """A run killed mid-line leaves an unfinished last line; the next run cuts it, so its own
        first line is not glued to the fragment and the manifest reads whole."""
        raw = tmp_path / "raw"
        server.failing.add(TUNING[1])
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        manifest = raw / FETCH_MANIFEST
        whole = manifest.read_text()
        manifest.write_text(whole + '{"kind": "day", "day": "1999-12-31", "sta')
        server.failing.clear()
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        text = manifest.read_text()
        assert text.startswith(whole) and '"sta{' not in text and text.endswith("\n")
        assert read_manifest(raw)[TUNING[1]].status == "fetched"

    def test_the_completeness_report_covers_the_whole_span(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        report = json.loads((raw / FETCH_COMPLETENESS).read_text())
        assert report["span"] == "archive"
        assert report["counts"] == {"fetched": 2, "absent": 0, "failed": 0, "not_requested": 2}
        assert [m["day"] for m in report["missing"]] == [d.isoformat() for d in _days(MAIN)]


# ----------------------------------------------------------------------------------- the cleaning


def _url(day: date) -> str:
    return DAILY_URL_TEMPLATE.format(year=day.year, month=day.month, day=day.day)


class TestWhyADayFailed:
    """Through the driver's fetch and clean with the real fetcher
    (:func:`~gcpsig.acquisition.download.download_archive`, one attempt a request), GCP's route
    answered by ``requests_mock`` (review round 11). 2014-01-01 passes the cleaning only when it
    failed as the 46-byte body the server sent on 2026-11-07, not as a timeout or a status
    (F-S-D = F-I1); a truncated body is recorded failed, not fetched, so the next fetch asks for
    it again (O-I3). Where the cleaning stopped is read as elsewhere here: passed reaches the
    stubbed ``clean_archive``, refused exits 1 before it."""

    @pytest.fixture
    def route(
        self, monkeypatch: pytest.MonkeyPatch, requests_mock: rm_module.Mocker
    ) -> rm_module.Mocker:
        monkeypatch.setattr(requests.Session, "request", _REQUEST)
        fetcher = functools.partial(download_archive, max_retries=0)
        monkeypatch.setattr(phase1_run, "download_archive", fetcher)
        _at(monkeypatch, AFTER_R)
        return requests_mock

    @pytest.mark.parametrize(
        ("response", "passes"),
        [
            ({"content": b"<html>no such day</html>".ljust(46, b" ")}, True),
            ({"exc": requests.ConnectTimeout}, False),
            ({"status_code": 503}, False),
        ],
        ids=["the_46_byte_body", "a_timeout", "a_5xx"],
    )
    def test_2014_01_01_passes_the_cleaning_only_as_the_body_measured(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        route: rm_module.Mocker,
        response: dict[str, Any],
        passes: bool,
    ) -> None:
        days = (date(2013, 12, 31), date(2014, 1, 1), date(2014, 1, 2))
        monkeypatch.setitem(phase1_run.SPANS, "tuning", (days[0], days[-1]))
        for day in (days[0], days[2]):
            route.get(_url(day), content=day_bytes(day, range(1200), seed=1))
        route.get(_url(days[1]), **response)
        raw, out = tmp_path / "raw", tmp_path / "tuning"
        assert run("fetch", "--raw", str(raw), "--span", "tuning", "--rate-limit-bps", "0") == 0
        assert read_manifest(raw)[days[1]].status == "failed"
        _stub(monkeypatch, "clean_archive")
        argv = ("clean", "--raw", str(raw), "--out", str(out), "--span", "tuning")
        if passes:
            with pytest.raises(ReachedError):
                run(*argv)
        else:
            assert run(*argv) == 1
            assert not out.exists()

    def test_a_truncated_body_is_failed_and_asked_for_again(
        self, tmp_path: Path, route: rm_module.Mocker
    ) -> None:
        day, other = TUNING
        whole = day_bytes(day, range(1200), seed=1)
        route.get(_url(other), content=day_bytes(other, range(1200), seed=1))
        route.get(_url(day), content=whole[:-100])
        raw = tmp_path / "raw"
        argv = ("fetch", "--raw", str(raw), "--span", "tuning", "--rate-limit-bps", "0")
        assert run(*argv) == 0
        rec = read_manifest(raw)[day]
        assert (rec.status, rec.reason, rec.body_bytes) == (
            "failed",
            "incomplete_gzip",
            len(whole) - 100,
        )
        assert not (raw / f"basketdata-{day.isoformat()}.csv.gz").exists()
        route.get(_url(day), content=whole)
        assert run(*argv) == 0
        rec = read_manifest(raw)[day]
        assert rec.status == "fetched" and rec.sha256 == hashlib.sha256(whole).hexdigest()
        assert [r.url for r in route.request_history].count(_url(day)) == 2


#: A change committed after R, and whether the tuning set still opens. Oracle: the Lock-in
#: clause's condition as ``phase1_run``'s docstring states it, "the step's commit must contain R,
#: and ``src/`` and the driver must be R's"; a document, and nothing, are the mirrors.
CHANGED_AFTER_R: dict[str, tuple[str | None, bool]] = {
    "nothing": (None, True),
    "a_document": ("docs/notes.md", True),
    "the_driver": ("scripts/study1_phase1_run.py", False),
    "src": ("src/gcpsig/moved.py", False),
}


def test_the_drivers_root_is_the_repositorys_top_level() -> None:
    """V2: ``_REPO``, the root the script reads its lock state from, is the project's top level,
    found here from this file's own place in it, and holds the two things read relative to it.
    One directory off either way (``parents[0]``, ``parents[2]``) is not."""
    assert drv._REPO == _ROOT
    assert (drv._REPO / "src" / "gcpsig").is_dir()
    assert (drv._REPO / "docs" / "pre_registration.md").is_file()


class TestTheOrderAsTheRepositoryRecordsIt:
    """The lock state read by the driver's own ``read_lock_state``, not substituted, from a scratch
    repository standing for the project, with the driver's file in it (review round 11). R is the
    header's as committed at the step's commit, not the working tree's (F-I3); K is a commit after
    R, not R itself (O-I4). Each through the fetch step: a refusal exits 3 and requests nothing,
    the mirror fetches the span."""

    @pytest.fixture
    def repo(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Repo:
        repo = _Repo(tmp_path / "repo")
        monkeypatch.setattr(drv, "_REPO", repo.root)
        monkeypatch.setattr(drv, "__file__", str(repo.driver))
        return repo

    @pytest.mark.parametrize("committed", [False, True], ids=["in_the_working_tree", "committed"])
    def test_r_is_the_headers_as_committed(
        self, repo: _Repo, tmp_path: Path, server: FakeServer, committed: bool
    ) -> None:
        head = repo.commit("a draft")
        repo.header(f"the registration commit R `{head}`, filed on OSF")
        if committed:
            repo.commit("record R")
        status = run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning")
        if committed:
            assert status == 0 and server.calls == _days(TUNING)
        else:
            assert status == 3 and server.calls == []
            assert not (tmp_path / "raw").exists()

    @pytest.mark.parametrize("k_is_r", [True, False], ids=["k_is_r", "k_after_r"])
    def test_k_is_a_commit_after_r(
        self, repo: _Repo, tmp_path: Path, server: FakeServer, k_is_r: bool
    ) -> None:
        def calibrate() -> None:
            (repo.root / "configs").mkdir()
            (repo.root / "configs" / "registered.yaml").write_text("schema_version: 1\n")

        if k_is_r:
            calibrate()
        r = repo.commit("R")
        _record_r(repo, r)
        if not k_is_r:
            calibrate()
            repo.commit("K")
        argv = ["fetch", "--raw", str(tmp_path / "raw"), "--span", "main", "--k-osf-update", OSF]
        status = run(*argv)
        if k_is_r:
            assert status == 3 and server.calls == []
        else:
            assert status == 0 and server.calls == _days(MAIN)

    @pytest.mark.parametrize("change", list(CHANGED_AFTER_R), ids=list(CHANGED_AFTER_R))
    def test_src_and_the_driver_must_be_rs(
        self, repo: _Repo, tmp_path: Path, server: FakeServer, change: str
    ) -> None:
        """Round 11's test-vacuity lens, V2: no test edited the driver, or ``src/``, after R through
        the script, so the script's ``driver=Path(__file__)`` could name any path with the suite
        green. Oracle: :data:`CHANGED_AFTER_R`."""
        path, opens = CHANGED_AFTER_R[change]
        _record_r(repo, repo.commit("R"))
        if path is not None:
            (repo.root / path).write_text("# changed after R\n")
            repo.commit(f"{change} changed after R")
        status = run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning")
        if opens:
            assert status == 0 and server.calls == _days(TUNING)
        else:
            assert status == 3 and server.calls == []

    @pytest.mark.parametrize("src_moved", [False, True], ids=["nothing_moved", "src_moved"])
    def test_a_root_below_the_top_level_is_refused(
        self,
        repo: _Repo,
        tmp_path: Path,
        server: FakeServer,
        monkeypatch: pytest.MonkeyPatch,
        src_moved: bool,
    ) -> None:
        """V2's second half: read from the ``scripts/`` directory, the script's root one level too
        deep (``parents[0]``), the pathspec ``src`` named ``scripts/src``, which does not exist, so
        ``src/`` moved after R read as R's and the tuning set opened. The lock state now refuses a
        root that is not the repository's top level, a refusal of the step (exit 1), whether or not
        anything moved. The mirror is :meth:`test_src_and_the_driver_must_be_rs` at the top
        level, which fetches with nothing moved and refuses ``src/`` moved by the order (exit 3)."""
        _record_r(repo, repo.commit("R"))
        if src_moved:
            (repo.root / "src" / "gcpsig" / "moved.py").write_text("# after R\n")
            repo.commit("src/ changed after R")
        monkeypatch.setattr(drv, "_REPO", repo.root / "scripts")
        assert run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning") == 1
        assert server.calls == []

    def test_check_1_runs_in_the_draft_and_after_r_says_so(
        self, repo: _Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§11's check 1 "is run before this document is registered" (review round 11, B3): with
        the real lock state, the step runs in the draft and at R itself, whose header is still a
        draft as committed, and records ``before_registration``; once a commit records R it still
        runs, and says it ran after."""
        registry, published = _snapshots(tmp_path, monkeypatch)
        r = repo.commit("R")
        assert run(*_check_argv(registry, published, tmp_path / "at_r")) == 0
        assert _check_record(tmp_path / "at_r")["result"]["before_registration"] is True
        _record_r(repo, r)
        assert run(*_check_argv(registry, published, tmp_path / "after")) == 0
        result = _check_record(tmp_path / "after")["result"]
        assert result["before_registration"] is False
        assert result["inputs"]["lock_state"]["registration_commit"] == r


#: Each change to ``configs/`` committed after K, and whether a step at that commit may still read
#: the archive. Oracle: the owner's approval of round 11's C1 (2026-12-07), "the step guard also
#: holds configs/ to K", and §7.8-D2's freeze, the one ``configs/`` path added after K, at F
#: (amendment 2026-12-05, second entry). A change outside ``configs/`` and ``src/`` (a document)
#: is the mirror: the guard reads ``configs/`` and nothing beside it.
CONFIGS_AFTER_K: dict[str, tuple[dict[str, str | None], bool]] = {
    "an_edit": ({"configs/rotten_eggs.json": '["edited"]\n'}, False),
    "the_correspondence_edited": ({"configs/published_results_correspondence.json": "{}\n"}, False),
    "a_new_file": ({"configs/added.json": "{}\n"}, False),
    "a_deletion": ({"configs/rotten_eggs.json": None}, False),
    "the_freeze": ({ERA_FREEZE_REL: "{}\n"}, True),
    "the_freeze_and_an_edit": (
        {ERA_FREEZE_REL: "{}\n", "configs/rotten_eggs.json": '["edited"]\n'},
        False,
    ),
    "a_document": ({"docs/notes.md": "after K\n"}, True),
}


class TestConfigsHeldToK:
    """Review round 11, C1: the step guard held ``src/`` and the driver to R and not ``configs/``,
    so edits after K to GCP's error list and the results page's correspondence passed in a toy
    repository while an ``src/`` edit was refused. Here with the driver's own ``read_lock_state``
    on a scratch repository, as :class:`TestTheOrderAsTheRepositoryRecordsIt` reads it: a refusal
    exits 3 and requests nothing, the mirror fetches the span."""

    @pytest.fixture
    def repo(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Repo:
        repo = _Repo(tmp_path / "repo")
        (repo.root / "configs").mkdir()
        (repo.root / "configs" / "rotten_eggs.json").write_text("[]\n")
        (repo.root / "configs" / "published_results_correspondence.json").write_text("[]\n")
        monkeypatch.setattr(drv, "_REPO", repo.root)
        monkeypatch.setattr(drv, "__file__", str(repo.driver))
        return repo

    @staticmethod
    def _change(repo: _Repo, changes: dict[str, str | None], message: str) -> str:
        for rel, text in changes.items():
            path = repo.root / rel
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        return repo.commit(message)

    @staticmethod
    def _calibrate(repo: _Repo) -> str:
        (repo.root / "configs" / "registered.yaml").write_text("schema_version: 1\n")
        return repo.commit("K")

    @pytest.mark.parametrize("cell", list(CONFIGS_AFTER_K), ids=list(CONFIGS_AFTER_K))
    def test_a_change_after_k(
        self, repo: _Repo, tmp_path: Path, server: FakeServer, cell: str
    ) -> None:
        changes, allowed = CONFIGS_AFTER_K[cell]
        _record_r(repo, repo.commit("R"))
        self._calibrate(repo)
        self._change(repo, changes, "after K")
        argv = ["fetch", "--raw", str(tmp_path / "raw"), "--span", "main", "--k-osf-update", OSF]
        status = run(*argv)
        if allowed:
            assert status == 0 and server.calls == _days(MAIN)
        else:
            assert status == 3 and server.calls == []
            assert not (tmp_path / "raw").exists()

    def test_the_tuning_set_after_k_is_held_too(
        self, repo: _Repo, tmp_path: Path, server: FakeServer
    ) -> None:
        """Every step that reads ``configs/`` after K, the tuning set's among them."""
        _record_r(repo, repo.commit("R"))
        self._calibrate(repo)
        self._change(repo, CONFIGS_AFTER_K["an_edit"][0], "after K")
        assert run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning") == 3
        assert server.calls == []

    def test_the_same_edit_before_k_is_not_held(
        self, repo: _Repo, tmp_path: Path, server: FakeServer
    ) -> None:
        """Before K ``configs/`` may still change: the edit after R and before K is K's own, and a
        step before K and one after it both run."""
        _record_r(repo, repo.commit("R"))
        self._change(repo, CONFIGS_AFTER_K["an_edit"][0], "after R, before K")
        assert run("fetch", "--raw", str(tmp_path / "raw"), "--span", "tuning") == 0
        assert server.calls == _days(TUNING)
        self._calibrate(repo)
        argv = ["fetch", "--raw", str(tmp_path / "raw"), "--span", "main", "--k-osf-update", OSF]
        assert run(*argv) == 0
        assert server.calls == _days(TUNING) + _days(MAIN)

    def test_check_1_reads_configs_and_is_held_after_k(
        self, repo: _Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """check-published reads the correspondence from ``configs/`` and no archive file: before K
        an edit there leaves it running, after K it exits 3 with no record written."""
        registry, published = _snapshots(tmp_path, monkeypatch)
        _record_r(repo, repo.commit("R"))
        edit = CONFIGS_AFTER_K["the_correspondence_edited"][0]
        self._change(repo, edit, "after R, before K")
        assert run(*_check_argv(registry, published, tmp_path / "before_k")) == 0
        self._calibrate(repo)
        self._change(repo, {"configs/rotten_eggs.json": '["after K"]\n'}, "after K")
        _stub(monkeypatch, "read_pinned_snapshots")
        assert run(*_check_argv(registry, published, tmp_path / "after_k")) == 3
        assert not (tmp_path / "after_k").exists()


class TestTheCleaning:
    def test_before_r_the_cleaning_reads_nothing(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "tuning"]
        _at(monkeypatch, DRAFT)
        assert run(*argv) == 3
        assert not (tmp_path / "out").exists()
        _at(monkeypatch, AFTER_R)
        with pytest.raises(ReachedError):
            run(*argv)

    def test_the_whole_span_waits_for_k(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _fetch_all(monkeypatch, raw)
        clone = _build_clone(raw, tmp_path)
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "archive"]
        _at(monkeypatch, AFTER_R)
        assert run(*argv, "--clone-archive", str(clone)) == 3
        _at(monkeypatch, AFTER_K)
        with pytest.raises(ReachedError):
            run(*argv, "--clone-archive", str(clone))

    def test_the_whole_span_waits_for_the_main_set_clone(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """The Lock-in clause: "The first read of the main set's files after K builds a
        pseudorandom clone of the main set". A clone built at another commit, or a directory that
        is not one, is not that build."""
        raw = tmp_path / "raw"
        _fetch_all(monkeypatch, raw)
        elsewhere = _build_clone(raw, tmp_path / "other", git_head="e" * 40)
        unlabelled = tmp_path / "unlabelled"
        unlabelled.mkdir()
        _stub(monkeypatch, "clean_archive")
        _at(monkeypatch, AFTER_K)
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "archive"]
        assert run(*argv) == 3
        assert run(*argv, "--clone-archive", str(unlabelled)) == 3
        assert run(*argv, "--clone-archive", str(elsewhere)) == 3
        here = _build_clone(raw, tmp_path / "here")
        with pytest.raises(ReachedError):
            run(*argv, "--clone-archive", str(here))

    def test_a_clone_built_between_two_passes_of_the_fetch_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """The whole span's cleaning waits for the clone of the main set as fetched (review round
        11, F-S-B). A clone built while a main-set day had failed, then fetched by a second pass,
        is of fewer days than the cleaning reads: refused as the order refuses, before any daily
        file is read. The mirror, the clone built again after the second pass, reaches the
        cleaning. Oracle: the days the server answered on each pass."""
        raw = tmp_path / "raw"
        server.failing.add(MAIN[1])
        _fetch_all(monkeypatch, raw)
        partial = _build_clone(raw, tmp_path / "partial")
        server.failing.clear()
        assert run("fetch", "--raw", str(raw), "--span", "main", "--k-osf-update", OSF) == 0
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "archive"]
        assert run(*argv, "--clone-archive", str(partial)) == 3
        assert not (tmp_path / "out").exists()
        whole = _build_clone(raw, tmp_path / "whole")
        with pytest.raises(ReachedError):
            run(*argv, "--clone-archive", str(whole))

    def test_a_clone_of_a_day_the_fetch_does_not_hold_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """The other side of F-S-B: a daily file in the raw directory that the fetch did not
        write, a main-set day past the shrunk span here, is cloned by the clone's builder, which
        lists the directory, and is not cleaned. That clone is not of the main set as fetched."""
        raw = tmp_path / "raw"
        _fetch_all(monkeypatch, raw)
        stray = MAIN[1] + timedelta(days=1)
        (raw / f"basketdata-{stray.isoformat()}.csv.gz").write_bytes(
            day_bytes(stray, range(60), seed=1)
        )
        with_stray = _build_clone(raw, tmp_path / "with_stray")
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "archive"]
        assert run(*argv, "--clone-archive", str(with_stray)) == 3

    def test_the_tuning_set_takes_no_clone(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "tuning"]
        assert run(*argv, "--clone-archive", str(tmp_path)) == 1

    def test_a_used_directory_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw, out = tmp_path / "raw", tmp_path / "out"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        out.mkdir()
        (out / "2001.parquet").write_bytes(b"a previous run's")
        argv = ["clean", "--raw", str(raw), "--out", str(out), "--span", "tuning"]
        assert run(*argv) == 1
        (out / "2001.parquet").unlink()
        with pytest.raises(ReachedError):
            run(*argv)

    def test_an_unfinished_fetch_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """A day failed, or never asked for, is not cleaned around: the fetch is run again."""
        raw = tmp_path / "raw"
        server.failing.add(TUNING[1])
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "tuning"]
        assert run(*argv) == 1
        server.failing.clear()
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        with pytest.raises(ReachedError):
            run(*argv)

    def test_an_absent_day_is_cleaned_around_only_if_it_is_a_measured_gap(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """1998-08-04 is among the days GCP's server did not serve on 2026-11-07; 1998-08-05 is
        not, so its 404 stops the cleaning and 08-04's does not."""
        _stub(monkeypatch, "clean_archive")
        _at(monkeypatch, AFTER_R)
        monkeypatch.setitem(phase1_run.SPANS, "tuning", (date(1998, 8, 4), date(1998, 8, 6)))
        out = str(tmp_path / "out")
        unmeasured = FakeServer()
        unmeasured.serve([date(1998, 8, 6)], range(60))  # 08-04 and 08-05 answer 404
        monkeypatch.setattr(phase1_run, "download_archive", unmeasured)
        assert run("fetch", "--raw", str(tmp_path / "a"), "--span", "tuning") == 0
        assert run("clean", "--raw", str(tmp_path / "a"), "--out", out, "--span", "tuning") == 1
        measured = FakeServer()
        measured.serve([date(1998, 8, 5), date(1998, 8, 6)], range(60))  # 08-04 answers 404
        monkeypatch.setattr(phase1_run, "download_archive", measured)
        assert run("fetch", "--raw", str(tmp_path / "b"), "--span", "tuning") == 0
        with pytest.raises(ReachedError):
            run("clean", "--raw", str(tmp_path / "b"), "--out", out, "--span", "tuning")

    def test_a_file_changed_since_the_fetch_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        target = raw / f"basketdata-{TUNING[0].isoformat()}.csv.gz"
        data = bytearray(target.read_bytes())
        data[-9] ^= (
            0xFF  # the deflate stream's last byte, before the 8-byte trailer: same size, other bytes
        )
        target.write_bytes(bytes(data))
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "tuning"]
        assert run(*argv) == 1
        data[-9] ^= 0xFF
        target.write_bytes(bytes(data))
        with pytest.raises(ReachedError):
            run(*argv)

    def test_the_cleaning_reads_exactly_the_spans_fetched_files(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """A tuning-set cleaning beside main-set files in the raw directory reads the tuning set's
        files alone: its parquet is ``clean_archive``'s of a directory holding only them."""
        raw, out = tmp_path / "raw", tmp_path / "out"
        _fetch_all(monkeypatch, raw)
        _at(monkeypatch, AFTER_R)
        assert run("clean", "--raw", str(raw), "--out", str(out), "--span", "tuning") == 0
        alone = tmp_path / "alone"
        alone.mkdir()
        for day in _days(TUNING):
            name = f"basketdata-{day.isoformat()}.csv.gz"
            shutil.copy(raw / name, alone / name)
        expected = tmp_path / "expected"
        clean_archive(alone, expected)
        assert sorted(p.name for p in out.glob("*.parquet")) == ["1999.parquet"]
        pd.testing.assert_frame_equal(
            pq.read_table(out / "1999.parquet").to_pandas(),
            pq.read_table(expected / "1999.parquet").to_pandas(),
        )
        record = json.loads((out / CLEAN_RECORD).read_text())
        assert record["span"] == "tuning" and record["complete"] is True
        assert record["raw_sha256"] == {d.isoformat(): server.sha256(d) for d in _days(TUNING)}
        assert record["parquet_sha256"] == {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob("*.parquet")
        }
        assert record["main_set_clone"] is None
        assert record["counts"]["total_seconds"] == sum(len(SECONDS[d]) for d in _days(TUNING))

    def test_the_record_carries_both_out_of_bound_counts_and_the_days_not_held(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """§4.1 (amendment 2026-12-08, first and second entries): the cleaning's record cites the
        record of the days not held by its sha256, and reports the out-of-bound trials of the
        stream as served and of the cleaned archive, each zero read on its own count. The served
        days hold no out-of-bound trial (Binomial(200, ½) is 45 from its mean at 6.4σ), so the
        cleaning's two counts are set apart here, 7 and 3, to show which feeds which reading."""
        raw, out = tmp_path / "raw", tmp_path / "out"
        _fetch_all(monkeypatch, raw)
        real = clean_archive

        def counted(*args: Any, **kwargs: Any) -> Any:
            report = real(*args, **kwargs)
            return replace(report, out_of_bound_trials=7, out_of_bound_retained_trials=3)

        monkeypatch.setattr(phase1_run, "clean_archive", counted)
        _at(monkeypatch, AFTER_R)
        assert run("clean", "--raw", str(raw), "--out", str(out), "--span", "tuning") == 0
        record = json.loads((out / CLEAN_RECORD).read_text())
        counts = record["counts"]
        assert (counts["out_of_bound_trials"], counts["out_of_bound_retained_trials"]) == (7, 3)
        assert record["out_of_bound"] == {
            "served": 7,
            "retained": 3,
            "stream_may_be_cleaned_upstream": False,
            "nothing_to_act_on": False,
        }
        assert record["days_not_held"] == load_days_not_held().citation()
        assert record["listed_days_served"] == []

    def test_the_whole_span_records_the_clone_it_waited_for(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw, out = tmp_path / "raw", tmp_path / "out"
        _fetch_all(monkeypatch, raw)
        clone = _build_clone(raw, tmp_path)
        _at(monkeypatch, AFTER_K)
        argv = ["clean", "--raw", str(raw), "--out", str(out), "--span", "archive"]
        assert run(*argv, "--clone-archive", str(clone)) == 0
        record = json.loads((out / CLEAN_RECORD).read_text())
        label = (clone / "PSEUDORANDOM_CLONE.json").read_bytes()
        assert record["main_set_clone"]["label_sha256"] == hashlib.sha256(label).hexdigest()
        assert sorted(p.name for p in out.glob("*.parquet")) == ["1999.parquet", "2000.parquet"]
        assert record["lock_state"]["calibration_commit"] == AFTER_K.calibration_commit


#: An egg §8's arm excludes for the whole span: errors.html's prose, "All data recorded from egg 223
#: must be discarded" (amendment 2026-11-05, third entry). GCP's list alone excludes it from
#: 2000-01-01 (its row ``47,2000-01-01 00:00:00,2005-12-31 23:59:59,223``), so on these four days
#: the two lists differ on the 1999 days and agree on the 2000 ones.
PROSE_EGG = 223


def _with_prose_egg(server: FakeServer) -> None:
    """Every day served again with the prose's egg reporting beside the others."""
    for day, seconds in SECONDS.items():
        server.served[day] = day_bytes(day, seconds, seed=1, eggs=(1, 2, PROSE_EGG))


def _day_bytes_with_a_null(day: date, seconds: list[int], *, second: int, egg_column: int) -> bytes:
    """:func:`~tests.acquisition.phase1_days.day_bytes`'s day, by its own draw, with one trial
    null: the egg's field at ``seconds[second]`` left empty, as GCP writes a null trial. The
    second keeps its row, its other eggs' values."""
    rng = np.random.default_rng([1, day.toordinal()])
    values = rng.binomial(200, 0.5, size=(len(seconds), len(EGGS))).astype(np.float64)
    values[second, egg_column] = np.nan
    with tempfile.TemporaryDirectory() as scratch:
        csv = write_gcp_day(Path(scratch), day, seconds, values, EGGS)
        return gzip.compress(csv.read_bytes(), mtime=0)


def _egg_values(archive: Path, egg: int) -> pd.Series:
    frames = [pq.read_table(p).to_pandas() for p in sorted(archive.glob("*.parquet"))]
    table = pd.concat(frames, ignore_index=True)
    return table.loc[table["egg_id"] == egg, "trial_sum"]


class TestTheErrorListArm:
    """§8's error-list arm: the whole span cleaned a second time under the arm's list. Oracles:
    ``clean_archive`` run directly on the span's files under ``PROSE_ARM_SPEC_PATH``; the prose's
    egg 223, which the arm must discard on every second and the primary cleaning keep; and the
    list's bytes, hashed here, for the record."""

    def _clean(self, raw: Path, out: Path, clone: Path, *extra: str) -> int:
        argv = ["clean", "--raw", str(raw), "--out", str(out), "--span", "archive"]
        return run(*argv, "--clone-archive", str(clone), *extra)

    def test_the_arm_is_the_span_cleaned_under_the_arms_list(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        _with_prose_egg(server)
        raw, arm, primary = tmp_path / "raw", tmp_path / "arm", tmp_path / "primary"
        _fetch_all(monkeypatch, raw)
        clone = _build_clone(raw, tmp_path)
        _at(monkeypatch, AFTER_K)
        assert self._clean(raw, arm, clone, "--arm", "error_list") == 0
        assert self._clean(raw, primary, clone) == 0
        alone = tmp_path / "alone"
        alone.mkdir()
        for day in _days((TUNING[0], MAIN[1])):
            name = f"basketdata-{day.isoformat()}.csv.gz"
            shutil.copy(raw / name, alone / name)
        expected = tmp_path / "expected"
        clean_archive(alone, expected, rotten_egg_spec=PROSE_ARM_SPEC_PATH)
        for name in ("1999.parquet", "2000.parquet"):
            pd.testing.assert_frame_equal(
                pq.read_table(arm / name).to_pandas(), pq.read_table(expected / name).to_pandas()
            )
        n_seconds = sum(len(seconds) for seconds in SECONDS.values())
        only_prose = sum(len(seconds) for day, seconds in SECONDS.items() if day.year == 1999)
        in_arm, in_primary = _egg_values(arm, PROSE_EGG), _egg_values(primary, PROSE_EGG)
        assert len(in_arm) == len(in_primary) == n_seconds
        assert in_arm.isna().all()
        assert int(in_primary.notna().sum()) == only_prose > 0
        arm_record = json.loads((arm / CLEAN_RECORD).read_text())
        primary_record = json.loads((primary / CLEAN_RECORD).read_text())
        assert (arm_record["arm"], primary_record["arm"]) == ("error_list", "primary")
        listed = hashlib.sha256(PROSE_ARM_SPEC_PATH.read_bytes()).hexdigest()
        assert arm_record["rotten_egg_spec"]["sha256"] == listed
        assert primary_record["rotten_egg_spec"]["sha256"] != listed
        assert arm_record["counts"]["rotten_egg_seconds"] == (
            primary_record["counts"]["rotten_egg_seconds"] + only_prose
        )
        assert arm_record["raw_sha256"] == primary_record["raw_sha256"]
        assert arm_record["main_set_clone"] == primary_record["main_set_clone"]

    def test_the_arm_waits_for_k_and_the_clone(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """The arm reads the main set's files as the primary cleaning does, so in the same order."""
        raw = tmp_path / "raw"
        _fetch_all(monkeypatch, raw)
        clone = _build_clone(raw, tmp_path)
        _stub(monkeypatch, "clean_archive")
        out = tmp_path / "out"
        argv = ["clean", "--raw", str(raw), "--out", str(out), "--span", "archive"]
        _at(monkeypatch, AFTER_R)
        assert run(*argv, "--arm", "error_list", "--clone-archive", str(clone)) == 3
        _at(monkeypatch, AFTER_K)
        assert run(*argv, "--arm", "error_list") == 3
        with pytest.raises(ReachedError):
            run(*argv, "--arm", "error_list", "--clone-archive", str(clone))

    def test_the_arm_is_not_a_tuning_cleaning(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "tuning"]
        assert run(*argv, "--arm", "error_list") == 1
        assert not (tmp_path / "out").exists()
        with pytest.raises(ReachedError):
            run(*argv, "--arm", "primary")

    def test_an_arm_the_step_does_not_know_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        """The command line offers the two arms; the step refuses any other before it reads."""
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(raw), "--out", str(tmp_path / "out"), "--span", "tuning"]
        assert run(*argv, "--arm", "prose") == 2
        with pytest.raises(ValueError):
            phase1_run.clean_span(
                raw, tmp_path / "out", "tuning", state=AFTER_R, git_head=HEAD, arm="prose"
            )
        with pytest.raises(ReachedError):
            phase1_run.clean_span(raw, tmp_path / "out", "tuning", state=AFTER_R, git_head=HEAD)

    def test_the_status_names_the_arm(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        server: FakeServer,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        raw, arm = tmp_path / "raw", tmp_path / "arm"
        _fetch_all(monkeypatch, raw)
        clone = _build_clone(raw, tmp_path)
        _at(monkeypatch, AFTER_K)
        assert self._clean(raw, arm, clone, "--arm", "error_list") == 0
        capsys.readouterr()
        assert run("status", "--archive", str(arm)) == 0
        assert json.loads(capsys.readouterr().out)["clean"]["arm"] == "error_list"

    def test_the_records_reader_tells_the_arms_apart(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw, arm = tmp_path / "raw", tmp_path / "arm"
        _fetch_all(monkeypatch, raw)
        clone = _build_clone(raw, tmp_path)
        _at(monkeypatch, AFTER_K)
        assert self._clean(raw, arm, clone, "--arm", "error_list") == 0
        read = phase1_run.read_clean_record(arm, span="archive", git_head=HEAD, arm="error_list")
        assert read["arm"] == "error_list"
        with pytest.raises(ValueError):
            phase1_run.read_clean_record(arm, span="archive", git_head=HEAD)
        with pytest.raises(ValueError):
            phase1_run.read_clean_record(arm, span="archive", git_head=HEAD, arm="prose")
        moved = tmp_path / "moved.json"
        moved.write_bytes(PROSE_ARM_SPEC_PATH.read_bytes() + b"\n")
        monkeypatch.setattr(
            phase1_run, "CLEAN_ARMS", {**phase1_run.CLEAN_ARMS, "error_list": moved}
        )
        with pytest.raises(ValueError):
            phase1_run.read_clean_record(arm, span="archive", git_head=HEAD, arm="error_list")


# ------------------------------------------------------------------------------ the reproduction


def _registry_html(rows: list[list[str]]) -> str:
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<html><body><table id="registry"><tbody>{body}</tbody></table></body></html>'


def _results_html(z: dict[int, float], days: dict[int, date]) -> str:
    """GCP's per-event table in the columns the reader reads: each row titled as the registry
    titles its event, ``synthetic <n>``, and dated by its window's first day, so check 1's
    same-event rule (amendment 2026-12-08, fifth entry) reads every row as its own number's
    event; a row with no event in ``days`` is titled ``unregistered <n>`` and dated 2001-06-01."""
    rows = "".join(
        f"<tr><td>{i}</td><td>{'synthetic' if i in days else 'unregistered'} {i}</td>"
        f"<td>{days.get(i, date(2001, 6, 1)):%Y%m%d}</td><td>{v:.3f}</td></tr>"
        for i, v in z.items()
    )
    head = "<tr><th>Event</th><th>Description</th><th>Timeframe</th><th>Z-score</th></tr>"
    return f"<html><body><table>{head}{rows}</table></body></html>"


def _event_days() -> dict[int, date]:
    """Each of :data:`EVENTS`' first day."""
    return {i: datetime.fromisoformat(b).date() for i, b, _, _, _ in EVENTS}


#: (id, begin, end, recipe, include). Ids above the registry's, so no committed override applies.
EVENTS: list[tuple[int, str, str, str, str]] = [
    (901, "1999-12-30 00:00:00", "1999-12-30 00:09:59", "Stouffer Z Meanshift", "Yes"),
    (902, "1999-12-31 00:05:00", "1999-12-31 00:24:59", "Stouffer Z Meanshift", "Yes?"),
    (903, "2000-01-01 00:00:00", "2000-01-01 00:29:59", "Sum Variance", "Yes"),
    (904, "2000-01-02 00:00:00", "2000-01-02 00:19:59", "Stouffer Z Meanshift", "Yes"),
    (905, "2000-01-03 00:00:00", "2000-01-03 00:09:59", "Stouffer Z Meanshift", "Yes"),
    (906, "1999-12-30 00:10:00", "1999-12-30 00:14:59", "Device Variance", "Yes"),
    (907, "1999-12-30 00:20:00", "1999-12-30 00:24:59", "Stouffer Z Meanshift", "No"),
]
#: The Resolution cell of a recipe the pipeline computes at another block than one second.
_BLOCK: dict[str, str] = {"Sum Variance": "15-min"}
#: The accepted events' published values: ΣZ/√6 = 17.906/√6 = 7.3101, within check 1's 0.002 of
#: 7.310, so check 1 names a composition and check 2 is computed. Six values are not 500, so check 1
#: fails on its count, and the verdict reads not reproduced.
PUBLISHED_Z: dict[int, float] = {901: 3.0, 902: 3.0, 903: 3.0, 904: 3.0, 905: 3.0, 906: 2.906}


def _expected_seconds(begin: str, end: str) -> tuple[int, int]:
    """Registered and held seconds of a window, from the seconds each day was written with."""
    start = datetime.fromisoformat(begin).replace(tzinfo=UTC)
    stop = datetime.fromisoformat(end).replace(tzinfo=UTC)
    registered = int((stop - start).total_seconds()) + 1
    held: set[int] = set()
    for day, seconds in SECONDS.items():
        midnight = datetime(day.year, day.month, day.day, tzinfo=UTC)
        held.update(int((midnight + timedelta(seconds=s)).timestamp()) for s in seconds)
    window = range(int(start.timestamp()), int(stop.timestamp()) + 1)
    return registered, len(held.intersection(window))


@dataclass
class Prepared:
    archive: Path
    registry: Path
    published: Path
    out: Path
    #: §8's error-list arm's cleaning of the whole span, which the verdict names beside the archive.
    error_list: Path

    def argv(self, *, error_list: Path | None = None) -> list[str]:
        return [
            "reproduce",
            "--archive",
            str(self.archive),
            "--error-list",
            str(self.error_list if error_list is None else error_list),
            "--registry",
            str(self.registry),
            "--published",
            str(self.published),
            "--out",
            str(self.out),
        ]


def _snapshots(
    tmp: Path, monkeypatch: pytest.MonkeyPatch, *, table_only: dict[int, float] | None = None
) -> tuple[Path, Path]:
    """The two snapshots, written here, with the pins moved onto them.

    ``table_only`` adds published rows the registry holds no row for, named so in the
    correspondence, as the committed one names table rows 347 and 508."""
    table_only = table_only or {}
    registry = tmp / "pred_formal.html"
    # Each event at the block its recipe is computed at, so check 2's first reason leaves out
    # only the recipe the pipeline does not implement (amendment 2026-12-08, third entry).
    rows = [
        [str(i), f"synthetic {i}", b, e, _BLOCK.get(rec, "1-sec"), rec, "Chisquare", inc]
        for i, b, e, rec, inc in EVENTS
    ]
    registry.write_text(_registry_html(rows))
    published = tmp / "results.html"
    published.write_text(_results_html({**PUBLISHED_Z, **table_only}, _event_days()))
    corr = tmp / "correspondence.json"
    corr.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_sha256": hashlib.sha256(published.read_bytes()).hexdigest(),
                "renumbered": [],
                "published_without_registry_row": [
                    {"table": n, "rationale": "no registry row"} for n in sorted(table_only)
                ],
                "accepted_without_published_value": [],
            }
        )
    )
    monkeypatch.setattr(
        phase1_run, "REGISTRY_SNAPSHOT_SHA256", hashlib.sha256(registry.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(phase1_run, "CORRESPONDENCE_PATH", corr)
    return registry, published


def _prepare(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, table_only: dict[int, float] | None = None
) -> Prepared:
    """The whole span fetched from the substituted server, its clone built, cleaned after K under
    each arm's list, as the Phase-1 job cleans it before the reproduction; the snapshots pinned."""
    raw, archive = tmp_path / "raw", tmp_path / "archive"
    error_list = tmp_path / "error_list"
    _fetch_all(monkeypatch, raw)
    clone = _build_clone(raw, tmp_path)
    _at(monkeypatch, AFTER_K)
    argv = ["clean", "--raw", str(raw), "--out", str(archive), "--span", "archive"]
    assert run(*argv, "--clone-archive", str(clone)) == 0
    argv = ["clean", "--raw", str(raw), "--out", str(error_list), "--span", "archive"]
    assert run(*argv, "--clone-archive", str(clone), "--arm", "error_list") == 0
    registry, published = _snapshots(tmp_path, monkeypatch, table_only=table_only)
    return Prepared(archive, registry, published, tmp_path / "out", error_list)


@pytest.fixture
def prepared(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer) -> Prepared:
    """:func:`_prepare` on the server's days as :data:`SECONDS` writes them."""
    return _prepare(monkeypatch, tmp_path)


@pytest.fixture
def settled(monkeypatch: pytest.MonkeyPatch) -> None:
    """§11's timing settled, as amendment 2026-11-29 (eighth entry) ships it."""
    monkeypatch.setattr(phase1_run, "SECTION_11_TIMING_SETTLED", True)


class TestTheReproductionsOrder:
    def test_the_shipped_code_settles_section_11s_timing(self) -> None:
        """A change-detector, labelled: amendment 2026-11-29 (eighth entry) settles when §11's
        whole-archive reproduction runs, after K once the main-set clone is built, so the shipped
        value is ``True``. Changing it back is an amendment, and this test is updated with it."""
        assert phase1_run.SECTION_11_TIMING_SETTLED is True

    def test_before_k_the_reproduction_reads_nothing(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        _stub(monkeypatch, "reproduce_published_result")
        _at(monkeypatch, AFTER_R)
        assert run(*prepared.argv()) == 3
        _at(monkeypatch, AFTER_K)
        with pytest.raises(ReachedError):
            run(*prepared.argv())

    def test_an_unsettled_timing_refuses_before_any_read(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """With the timing unsettled the step stops before reading the archive: given no archive at
        all, it exits 3. Settled, as amendment 2026-11-29 (eighth entry) ships it, the same call
        passes the order and is refused by the next guard, the archive's record (exit 1)."""
        _stub(monkeypatch, "reproduce_published_result")
        _at(monkeypatch, AFTER_K)
        argv = Prepared(
            tmp_path / "none", tmp_path / "r", tmp_path / "p", tmp_path / "o", tmp_path / "el"
        ).argv()
        monkeypatch.setattr(phase1_run, "SECTION_11_TIMING_SETTLED", False)
        assert run(*argv) == 3
        monkeypatch.setattr(phase1_run, "SECTION_11_TIMING_SETTLED", True)
        assert run(*argv) == 1


class TestTheReproduction:
    def test_the_archive_must_be_this_runs_whole_span(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None, tmp_path: Path
    ) -> None:
        _stub(monkeypatch, "reproduce_published_result")
        record = prepared.archive / CLEAN_RECORD
        original = record.read_text()
        for change in (
            {"span": "tuning"},
            {"git_head": "f" * 40},
            {"complete": False},
            {"arm": "error_list"},
            {"rotten_egg_spec": {"path": str(PROSE_ARM_SPEC_PATH), "sha256": "0" * 64}},
        ):
            record.write_text(json.dumps({**json.loads(original), **change}))
            assert run(*prepared.argv()) == 1, change
        record.write_text(original)
        parquet = prepared.archive / "2000.parquet"
        kept = parquet.read_bytes()
        parquet.write_bytes(kept + b"\0")
        assert run(*prepared.argv()) == 1
        parquet.write_bytes(kept)
        with pytest.raises(ReachedError):
            run(*prepared.argv())

    @pytest.mark.parametrize(
        "broken",
        [
            "the_primary_cleaning",
            "another_commit",
            "another_span",
            "not_complete",
            "no_record",
            "parquet_rewritten",
        ],
    )
    def test_the_error_list_archive_must_be_the_arms_whole_span_cleaning(
        self,
        monkeypatch: pytest.MonkeyPatch,
        prepared: Prepared,
        settled: None,
        broken: str,
    ) -> None:
        """§8's error-list arm's cleaning, which the verdict names beside the archive the checks
        read: Phase 1's cleaning of the whole span under the arm's list at this commit, its parquet
        the parquet its record lists. Anything else exits 1 before §11 is computed and writes no
        verdict; the mirror, the cleaning as the fixture made it, reaches the reproduction."""
        _stub(monkeypatch, "reproduce_published_result")
        record = prepared.error_list / CLEAN_RECORD
        doc = json.loads(record.read_text())
        given = prepared.error_list
        if broken == "the_primary_cleaning":
            given = prepared.archive  # a valid cleaning of the span, under the headline's list
        elif broken == "another_commit":
            record.write_text(json.dumps({**doc, "git_head": "f" * 40}))
        elif broken == "another_span":
            record.write_text(json.dumps({**doc, "span": "tuning"}))
        elif broken == "not_complete":
            record.write_text(json.dumps({**doc, "complete": False}))
        elif broken == "no_record":
            record.unlink()
        else:
            parquet = next(iter(sorted(prepared.error_list.glob("*.parquet"))))
            parquet.write_bytes(parquet.read_bytes() + b"\0")
        assert run(*prepared.argv(error_list=given)) == 1
        assert not (prepared.out / VERDICT_FILE).exists()

    def test_the_mirror_of_the_error_list_archive_reaches_the_reproduction(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        _stub(monkeypatch, "reproduce_published_result")
        with pytest.raises(ReachedError):
            run(*prepared.argv())

    @pytest.mark.parametrize(
        "cell", ["another_fetch_other_bytes", "the_manifest_moved_between", "a_day_read_elsewhere"]
    )
    def test_the_arm_must_be_cleaned_from_the_primarys_fetch(
        self,
        monkeypatch: pytest.MonkeyPatch,
        prepared: Prepared,
        settled: None,
        tmp_path: Path,
        cell: str,
    ) -> None:
        """§8's arm differs from the primary analysis by its list alone only if both cleanings read
        one fetch (review round 11, O-S3): the same fetch manifest by sha256, and the same file on
        every day both cleaned. An arm cleaned from another fetch whose server sent other bytes for
        one day, one cleaned after the fetch ran again (its manifest moved, its files not), and one
        whose record reads one day from other bytes, each exit 1 before §11 is computed. The
        mirror, the arm the fixture cleaned from the primary's fetch, reaches it
        (:meth:`test_the_mirror_of_the_error_list_archive_reaches_the_reproduction`)."""
        _stub(monkeypatch, "reproduce_published_result")
        arm = prepared.error_list
        if cell != "a_day_read_elsewhere":
            raw = tmp_path / "raw"
            if cell == "another_fetch_other_bytes":
                other = FakeServer()
                for day, seconds in SECONDS.items():
                    other.serve([day], seconds, seed=2 if day == MAIN[0] else 1)
                monkeypatch.setattr(phase1_run, "download_archive", other)
                raw = tmp_path / "raw_again"
                _fetch_all(monkeypatch, raw)
            else:
                assert run("fetch", "--raw", str(raw), "--span", "main", "--k-osf-update", OSF) == 0
            _at(monkeypatch, AFTER_K)
            arm = tmp_path / "arm_again"
            argv = ["clean", "--raw", str(raw), "--out", str(arm), "--span", "archive"]
            argv += ["--clone-archive", str(tmp_path / "clone_archive"), "--arm", "error_list"]
            assert run(*argv) == 0
        else:
            record = arm / CLEAN_RECORD
            doc = json.loads(record.read_text())
            doc["raw_sha256"][MAIN[0].isoformat()] = "0" * 64
            record.write_text(json.dumps(doc))
        assert run(*prepared.argv(error_list=arm)) == 1
        assert not (prepared.out / VERDICT_FILE).exists()

    @pytest.mark.parametrize("which", ["the_arms", "the_primarys"])
    def test_a_record_listing_no_raw_file_is_refused_not_raised(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None, which: str
    ) -> None:
        """The two cleanings are compared day by day by their raw files' sha256 (review round 11,
        O-S3), so a record that lists none cannot be compared. ``read_clean_record`` does not read
        that field, so a record edited by hand reaches the comparison, which refuses it with the
        ``ValueError`` its Raises section documents: one of the driver's refusals, so the step
        exits 1 before §11 is computed and writes no verdict. Another type would escape the driver
        as a traceback. Either record, since the comparison reads both. Oracle: ``_same_fetch``'s
        Raises section and the driver's ``_REFUSED``. Mirror: both records as cleaned reach the
        reproduction (:meth:`test_the_mirror_of_the_error_list_archive_reaches_the_reproduction`).
        """
        _stub(monkeypatch, "reproduce_published_result")
        record = (prepared.error_list if which == "the_arms" else prepared.archive) / CLEAN_RECORD
        doc = json.loads(record.read_text())
        del doc["raw_sha256"]
        record.write_text(json.dumps(doc))
        assert run(*prepared.argv()) == 1
        assert not (prepared.out / VERDICT_FILE).exists()

    def test_the_reproduction_takes_the_error_list_archive(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """Without one the verdict could name no cleaning for the arm, which its runs are held
        to: the command line refuses it (argparse's usage error), and so does the step."""
        _stub(monkeypatch, "reproduce_published_result")
        argv = prepared.argv()
        at = argv.index("--error-list")
        assert run(*argv[:at], *argv[at + 2 :]) == 2
        with pytest.raises(TypeError):
            phase1_run.reproduce(  # type: ignore[call-arg]
                prepared.archive,
                prepared.registry,
                prepared.published,
                prepared.out,
                state=AFTER_K,
                git_head=HEAD,
            )

    def test_the_verdict_names_both_cleanings(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """The verdict names the cleaning its checks read and the error-list arm's beside it, each
        by its record's sha256, under the keys a released run's reading looks them up by. Oracle:
        each record's bytes, hashed here."""
        assert run(*prepared.argv()) == 0
        inputs = read_verdict_envelope(prepared.out / VERDICT_FILE)["result"]["inputs"]
        primary = hashlib.sha256((prepared.archive / CLEAN_RECORD).read_bytes()).hexdigest()
        arm = hashlib.sha256((prepared.error_list / CLEAN_RECORD).read_bytes()).hexdigest()
        assert inputs["clean_record_sha256"] == primary
        assert inputs["error_list_clean_record_sha256"] == arm
        assert primary != arm
        assert inputs["error_list_archive"] == str(prepared.error_list.resolve())

    def test_the_snapshots_must_be_the_pinned_ones(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        _stub(monkeypatch, "reproduce_published_result")
        for path in (prepared.registry, prepared.published):
            kept = path.read_bytes()
            path.write_bytes(kept + b"\n")
            assert run(*prepared.argv()) == 1, path.name
            path.write_bytes(kept)
        with pytest.raises(ReachedError):
            run(*prepared.argv())

    def test_a_verdict_is_written_once(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """Refused before §11 is computed again, not after: the reproduction is not reached."""
        assert run(*prepared.argv()) == 0
        _stub(monkeypatch, "reproduce_published_result")
        assert run(*prepared.argv()) == 1

    @pytest.mark.parametrize("out", ["made_by_the_job", "nested_and_new"])
    def test_an_out_directory_holding_no_verdict_reaches_the_reproduction(
        self,
        monkeypatch: pytest.MonkeyPatch,
        prepared: Prepared,
        settled: None,
        tmp_path: Path,
        out: str,
    ) -> None:
        """``reproduce`` refuses a verdict already written, not the directory it is written under.
        The Phase-1 job makes ``$OUTDIR/logs`` before every step and then runs this one with
        ``--out "$OUTDIR"`` (``scripts/hpc/phase1/study1_phase1_run.pbs``), so the directory
        exists whenever the job runs it; and ``--out`` may name a directory whose parent is new.
        Each reaches §11's computation. Oracle: ``reproduce``'s Raises section (``FileExistsError``
        only for a written verdict) and the job file. Mirror: a written verdict is refused before
        the reproduction (:meth:`test_a_verdict_is_written_once`)."""
        _stub(monkeypatch, "reproduce_published_result")
        given = prepared
        if out == "made_by_the_job":
            (prepared.out / "logs").mkdir(parents=True)
        else:
            given = replace(prepared, out=tmp_path / "nested" / "out")
            assert not given.out.parent.exists()
        with pytest.raises(ReachedError):
            run(*given.argv())

    def test_the_verdict_reports_each_events_coverage(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        reads: list[object] = []
        real_reader = drv.read_phase1_verdict

        def spy(envelope: dict[str, Any]) -> Any:
            reads.append(envelope)
            return real_reader(envelope)

        monkeypatch.setattr(drv, "read_phase1_verdict", spy)
        assert run(*prepared.argv()) == 0
        assert len(reads) == 1  # the driver read its verdict back
        envelope = read_verdict_envelope(prepared.out / VERDICT_FILE)
        result = envelope["result"]
        rows = {row["event_id"]: row for row in result["window_coverage"]}
        assert sorted(rows) == [901, 902, 903, 904, 905, 906]  # check 1's: 907 is rejected
        for event_id, begin, end, _recipe, include in EVENTS:
            if include == "No":
                continue
            registered, held = _expected_seconds(begin, end)
            assert (rows[event_id]["seconds_registered"], rows[event_id]["seconds_present"]) == (
                registered,
                held,
            )
        assert {i: rows[i]["coverage"] for i in rows} == {
            901: "full",
            902: "partial",
            903: "full",
            904: "partial",
            905: "none",
            906: "full",
        }
        assert {i for i in rows if rows[i]["compared"]} == {901, 902, 903, 904}
        reading = real_reader(envelope)
        assert reading.partly_covered_compared == (902, 904)
        assert reading.reproduced is False and reading.published_record_passed is False

    def test_coverage_changes_no_z(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """The verdict's §11 report is the module's report on the same inputs, unchanged."""
        assert run(*prepared.argv()) == 0
        written = read_verdict_envelope(prepared.out / VERDICT_FILE)["result"]["reproduction"]
        correspondence = load_published_correspondence(phase1_run.CORRESPONDENCE_PATH)
        direct = reproduction_report(
            reproduce_published_result(
                prepared.archive,
                load_event_registry(prepared.registry),
                load_published_results(
                    prepared.published, expected_sha256=correspondence.snapshot_sha256
                ),
                correspondence,
                days_not_held=load_days_not_held(),
            )
        )
        assert written == json.loads(json.dumps(direct))
        assert written["pipeline"]["n_compared"] == 4

    def test_check_2_reads_the_record_of_the_days_not_held_when_it_runs(
        self,
        monkeypatch: pytest.MonkeyPatch,
        prepared: Prepared,
        settled: None,
        tmp_path: Path,
    ) -> None:
        """§11, check 2 (ii): "The count is taken when check 2 runs, from §4.1's record of the
        days not held". The record is changed after the cleaning to list 2000-01-02, a day the
        cleaned archive holds: event 904 is left out for it, and the verdict cites the record
        read, by its sha256, in its inputs and in check 2."""
        record = tmp_path / "days_not_held_later.csv"
        record.write_text("day,outcome,seen,evidence\n2000-01-02,absent,2026-12-10,HTTP 404\n")
        monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", record)
        assert run(*prepared.argv()) == 0
        envelope = read_verdict_envelope(prepared.out / VERDICT_FILE)
        pipeline = envelope["result"]["reproduction"]["pipeline"]
        assert [c["event_id"] for c in pipeline["compared"]] == [901, 902, 903]
        left_out = {row["event_id"]: row["reason_class"] for row in pipeline["left_out"]}
        assert left_out[904] == "day_not_held"
        sha = hashlib.sha256(record.read_bytes()).hexdigest()
        assert pipeline["days_not_held_sha256"] == sha
        assert envelope["result"]["inputs"]["days_not_held"]["sha256"] == sha

    def test_the_open_items_are_disclosed(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """Every second of 903's window is measured, so the two Recipe #2 formulas agree on it
        and it is not among the events the choice can move."""
        assert run(*prepared.argv()) == 0
        disclosures = read_verdict_envelope(prepared.out / VERDICT_FILE)["result"]["disclosures"]
        assert disclosures["s1-hedged-include-verdict"]["events"] == [902]
        assert disclosures["s1-recipe2-coverage-bias"]["compared_recipe_2_events"] == [903]
        assert disclosures["s1-recipe2-coverage-bias"]["formulas_differ"] == []
        assert "s1-clean-archive-output-scope" in disclosures

    def test_a_fully_covered_event_with_a_null_trial_is_one_the_formulas_differ_on(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        server: FakeServer,
        settled: None,
    ) -> None:
        """Round 11's C3: the disclosure named the partly covered events as the ones the two
        Recipe #2 formulas differ on, and a window every second of which has a row can still hold
        a null trial. Oracle: amendment 2026-12-04 (second entry), the recipe's block sum over
        √900 against the corrected one over √k, k its measured seconds: one null trial in 903's
        first block leaves 899 measured seconds in one (block, egg) cell, so the two differ there
        (the report's own two Z, read as the precondition), and every second of the window still
        has a row (coverage ``full``). The disclosure must name 903; the test above is its
        mirror, the same event with no null trial, not named."""
        day = MAIN[0]
        server.served[day] = _day_bytes_with_a_null(day, SECONDS[day], second=10, egg_column=0)
        prepared = _prepare(monkeypatch, tmp_path)
        assert run(*prepared.argv()) == 0
        result = read_verdict_envelope(prepared.out / VERDICT_FILE)["result"]
        row = next(r for r in result["window_coverage"] if r["event_id"] == 903)
        assert row["coverage"] == "full" and row["compared"] is True
        (event,) = result["reproduction"]["pipeline"]["recipe_2"]["events"]
        assert event["event_id"] == 903 and event["recipe_z"] != event["corrected_z"]
        disclosed = result["disclosures"]["s1-recipe2-coverage-bias"]
        assert disclosed["compared_recipe_2_events"] == [903]
        assert disclosed["formulas_differ"] == [903]

    def test_the_count_is_check_1s_and_every_event_it_counted_is_compared_or_left_out(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        server: FakeServer,
        settled: None,
    ) -> None:
        """Round 11's I5 and K2. §11, check 1: the published values "must number 500", and they
        include "a published event the registry holds no row for, which is composed into the
        500"; check 2: "The events left out, each with its reason ... are reported". Oracle: the
        fixture's pages, counted by hand: six registry events with a value and one table row,
        908, with no registry row (its value keeps the seven composing to 7.310, so check 2 is
        computed). The report's count is the seven check 1 compared with 500, the six and the one
        beside it; check 2 compares 901-904 and leaves out 905, 906 and the table's 908, by its
        table number, so compared and left out together are the seven."""
        prepared = _prepare(monkeypatch, tmp_path, table_only={908: 1.435})
        assert run(*prepared.argv()) == 0
        envelope = read_verdict_envelope(prepared.out / VERDICT_FILE)
        report = envelope["result"]["reproduction"]
        record, pipeline = report["published_record"], report["pipeline"]
        assert record["composition"] == "stouffer"
        count = (record["count"], record["expected_count"], record["count_matches"])
        assert count == (7, 500, False)
        assert (record["count_registry_events"], record["count_without_registry_row"]) == (6, 1)
        assert [c["event_id"] for c in pipeline["compared"]] == [901, 902, 903, 904]
        registry_rows = [row for row in pipeline["left_out"] if row["event_id"] is not None]
        table_rows = [row for row in pipeline["left_out"] if row["event_id"] is None]
        # 905's window, 2000-01-03, is past the span cleaned; 906's recipe is not implemented
        # (§11, check 2's (ii) and (i)); the table's row has no registry row and no reason class.
        assert [(row["event_id"], row["reason_class"]) for row in registry_rows] == [
            (905, "day_not_held"),
            (906, "recipe_not_implemented"),
        ]
        assert table_rows == [
            {
                "event_id": None,
                "table_number": 908,
                "reason_class": None,
                "reason": reproduction.NO_REGISTRY_ROW,
            }
        ]
        # The first two reasons leave four, all compared: ⌈95% of 4⌉ = 4.
        assert (pipeline["n_eligible"], pipeline["floor"]) == (4, 4)
        assert len(pipeline["compared"]) + len(pipeline["left_out"]) == record["count"]
        reading = drv.read_phase1_verdict(envelope)
        assert (reading.n_compared, reading.n_left_out) == (4, 3)

    @pytest.mark.parametrize(
        ("value_908", "composite", "beyond"),
        [(1.435, 19.341 / 7**0.5, False), (1.438, 19.344 / 7**0.5, True)],
        ids=["within_rounding", "beyond_rounding"],
    )
    def test_the_departure_beside_rounding_is_disclosed_and_read_back(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        server: FakeServer,
        settled: None,
        value_908: float,
        composite: float,
        beyond: bool,
    ) -> None:
        """Round 11's K7 = C4. §11, check 1: the 2026-11-13 composite's departure, "within the band
        by 0.0019. Rounding alone would put them within about 0.001 ... this is reported beside
        the check". Oracle: the fixture's seven published values worked by hand, 17.906 and the
        table-only row 908 over √7: 19.341/√7 = 7.31021, 0.00021 from 7.310, within rounding;
        19.344/√7 = 7.31134, 0.00134 from it, inside the 0.002 band and beyond the 0.001 of
        rounding alone. Written by the driver's reproduce step as typed fields of the verdict's
        disclosure, read back by the verdict's reader."""
        prepared = _prepare(monkeypatch, tmp_path, table_only={908: value_908})
        assert run(*prepared.argv()) == 0
        envelope = read_verdict_envelope(prepared.out / VERDICT_FILE)
        disclosed = envelope["result"]["disclosures"][phase1_run.ROUNDING_EXCESS_DISCLOSURE]
        excess = disclosed["rounding_excess"]
        assert excess["composition"] == "stouffer"
        assert excess["composite"] == pytest.approx(composite, abs=1e-12)
        assert excess["departure"] == pytest.approx(composite - 7.31, abs=1e-12)
        assert (excess["total"], excess["rounding_alone"]) == (7.31, 0.001)
        assert excess["beyond_rounding"] is beyond
        reading = drv.read_phase1_verdict(envelope).rounding_excess
        assert reading.composition is reproduction.Composition.STOUFFER
        assert reading.departure == pytest.approx(composite - 7.31, abs=1e-12)
        assert reading.beyond_rounding is beyond

    @pytest.mark.parametrize(
        "edit", ["beyond_rounding", "departure", "composite", "the_block", "the_disclosures"]
    )
    def test_a_rounding_disclosure_its_figures_do_not_give_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None, edit: str
    ) -> None:
        """The reader re-derives the disclosure from check 1's own composition and composites; an
        edited one, or none, is not a Phase-1 verdict. The unedited verdict reads (the mirror)."""
        assert run(*prepared.argv()) == 0
        envelope = read_verdict_envelope(prepared.out / VERDICT_FILE)
        assert phase1_run.phase1_verdict_failures(envelope) == []
        disclosures = envelope["result"]["disclosures"]
        excess = disclosures[phase1_run.ROUNDING_EXCESS_DISCLOSURE]["rounding_excess"]
        if edit == "beyond_rounding":
            excess["beyond_rounding"] = not excess["beyond_rounding"]
        elif edit in ("departure", "composite"):
            excess[edit] += 0.001
        elif edit == "the_block":
            del disclosures[phase1_run.ROUNDING_EXCESS_DISCLOSURE]
        else:
            del envelope["result"]["disclosures"]
        assert len(phase1_run.phase1_verdict_failures(envelope)) == 1
        with pytest.raises(ValueError):
            drv.read_phase1_verdict(envelope)

    def test_the_verdict_records_the_span_the_hold_reads(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """The verdict names the cleaned archive's span, and the Phase-1 hold reads it there.

        Oracle: the span the fixture cleaned, (``TUNING[0]``, ``MAIN[1]``). This run's verdict does
        not reproduce (check 1 counts six values, not 500), so it is made to reproduce here, the
        two checks' figures, their passes and their combination together, to isolate the span:
        against the real main set
        it is a dry run's verdict and the hold refuses it on that alone; against a main set of the
        fixture's own it releases.
        """
        assert run(*prepared.argv()) == 0
        envelope = read_verdict_envelope(prepared.out / VERDICT_FILE)
        assert envelope["result"]["inputs"]["span"] == {
            "first_day": TUNING[0].isoformat(),
            "last_day": MAIN[1].isoformat(),
        }
        report = envelope["result"]["reproduction"]
        record, pipeline = report["published_record"], report["pipeline"]
        record.update(count=record["expected_count"], count_matches=True, passed=True)
        pipeline.update(
            published_composite=pipeline["pipeline_composite"], within_band=True, passed=True
        )
        report["reproduced"] = True
        assert phase1_run.phase1_verdict_failures(envelope) == []
        assert len(phase1_run.phase1_hold_failures(envelope, git_head=HEAD)) == 1
        monkeypatch.setattr(phase1_run, "MAIN_SET", MAIN)
        assert phase1_run.phase1_hold_failures(envelope, git_head=HEAD) == []

    def test_a_verdict_that_does_not_read_exits_1(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        """A coverage report missing its compared events is written, and the read-back refuses it."""
        monkeypatch.setattr(phase1_run, "window_coverage", lambda *_a, **_k: [])
        assert run(*prepared.argv()) == 1
        assert (prepared.out / VERDICT_FILE).is_file()


# ------------------------------------------------------------- check 1, before registration

#: 500 accepted events whose published values compose to 7.310 as ΣZ/√n: 499 at 0.327 and one at
#: 0.284, so ΣZ = 163.457 and ΣZ/√500 = 7.31002, within check 1's 0.002 of 7.310 (§11). Numbers
#: above the registry's, so no committed window override applies.
FIVE_HUNDRED: dict[int, float] = {**{1000 + i: 0.327 for i in range(1, 500)}, 1500: 0.284}


def _five_hundred_pages(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A registry of :data:`FIVE_HUNDRED`'s events, one accepted hour a day, and the results page
    giving each its value, with the pins moved onto both (as :func:`_snapshots` moves them)."""
    first = datetime(2001, 1, 1, tzinfo=UTC)
    rows = []
    for k, i in enumerate(FIVE_HUNDRED):
        begin = first + timedelta(days=k)
        end = begin + timedelta(seconds=3599)
        rows.append(
            [
                str(i),
                f"synthetic {i}",
                begin.strftime("%Y-%m-%d %H:%M:%S"),
                end.strftime("%Y-%m-%d %H:%M:%S"),
                "1-sec",
                "Stouffer Z Meanshift",
                "Chisquare",
                "Yes",
            ]
        )
    registry = tmp / "pred_formal_500.html"
    registry.write_text(_registry_html(rows))
    published = tmp / "results_500.html"
    days = {i: (first + timedelta(days=k)).date() for k, i in enumerate(FIVE_HUNDRED)}
    published.write_text(_results_html(FIVE_HUNDRED, days))
    corr = tmp / "correspondence_500.json"
    corr.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_sha256": hashlib.sha256(published.read_bytes()).hexdigest(),
                "renumbered": [],
                "published_without_registry_row": [],
                "accepted_without_published_value": [],
            }
        )
    )
    monkeypatch.setattr(
        phase1_run, "REGISTRY_SNAPSHOT_SHA256", hashlib.sha256(registry.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(phase1_run, "CORRESPONDENCE_PATH", corr)
    return registry, published


def _check_argv(registry: Path, published: Path, out: Path) -> list[str]:
    return [
        "check-published",
        "--registry",
        str(registry),
        "--published",
        str(published),
        "--out",
        str(out),
    ]


def _check_record(out: Path) -> dict[str, Any]:
    return read_verdict_envelope(out / phase1_run.CHECK_PUBLISHED_FILE)


class TestCheckOneBeforeRegistration:
    """§11, check 1: "This check reads GCP's published results and no RNG data. It is run before
    this document is registered" (review round 11, B3 = F-K1: its only production caller ran after
    K). Each through the driver's ``check-published`` step. Oracles: §11's rule for the pass (500
    values composing to 7.310 within 0.002), worked by hand on the pages written here; the pages'
    bytes, hashed here, for the pins; and, labelled self-consistency (§3), check 1 run directly on
    the same pages for the record's block, which shows the step records the module's check
    unchanged."""

    def test_it_runs_in_a_draft_and_passes_on_gcps_count(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        registry, published = _five_hundred_pages(tmp_path, monkeypatch)
        _at(monkeypatch, DRAFT)
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 0
        envelope = _check_record(out)
        result = envelope["result"]
        block = result["checks"]["published_record"]
        assert result["passed"] is True and block["passed"] is True
        assert result["before_registration"] is True
        assert (block["count"], block["count_matches"], block["composition"]) == (
            500,
            True,
            "stouffer",
        )
        assert block["composites"]["stouffer"] == pytest.approx(163.457 / 500**0.5, abs=1e-12)
        assert (
            result["inputs"]["registry_sha256"] == hashlib.sha256(registry.read_bytes()).hexdigest()
        )
        assert (
            result["inputs"]["published_sha256"]
            == hashlib.sha256(published.read_bytes()).hexdigest()
        )
        assert envelope["git_commit"] == HEAD
        reading = phase1_run.read_check_published(envelope)
        assert (reading.passed, reading.before_registration, reading.count) == (True, True, 500)

    def test_it_fails_on_another_count_and_records_the_check_unchanged(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """The fixture's six values compose to 7.3101 and are not 500: check 1 fails, and the
        record is written, for the failure is diagnosed from it."""
        registry, published = _snapshots(tmp_path, monkeypatch)
        _at(monkeypatch, DRAFT)
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 0
        result = _check_record(out)["result"]
        block = result["checks"]["published_record"]
        assert result["passed"] is False and block["passed"] is False
        assert (block["count"], block["count_matches"], block["composition"]) == (
            6,
            False,
            "stouffer",
        )
        correspondence = load_published_correspondence(phase1_run.CORRESPONDENCE_PATH)
        direct = reproduction.published_record_report(
            reproduction.check_published_record(
                load_published_results(published, expected_sha256=correspondence.snapshot_sha256),
                load_event_registry(registry),
                correspondence,
            )
        )
        assert block == json.loads(json.dumps(direct))

    @pytest.mark.parametrize(
        ("state", "before"),
        [(DRAFT, True), (AFTER_R, False), (AFTER_K, False)],
        ids=["draft", "after_r", "after_k"],
    )
    def test_the_record_says_whether_it_ran_before_registration(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, state: LockState, before: bool
    ) -> None:
        """No contact order holds the step (it reads no archive file); its record says whether
        the header named R when it ran, which is what §11's "before this document is registered"
        asks of the run."""
        registry, published = _snapshots(tmp_path, monkeypatch)
        _at(monkeypatch, state)
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 0
        result = _check_record(out)["result"]
        assert result["before_registration"] is before
        assert result["inputs"]["lock_state"] == state.as_record()

    @pytest.mark.parametrize("page", ["registry", "published"])
    def test_a_snapshot_off_its_pin_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, page: str
    ) -> None:
        """A page one newline longer still parses (checked here, so nothing but the pin can refuse
        it, ``docs/testing_instructions.md`` §2.6); its sha256 is not the pin, and the step exits 1
        before any check is computed or any record written. The mirror, the pinned pages, reaches
        check 1."""
        registry, published = _snapshots(tmp_path, monkeypatch)
        path = registry if page == "registry" else published
        kept = path.read_bytes()
        path.write_bytes(kept + b"\n")
        assert load_event_registry(registry).events
        assert reproduction.parse_published_results_html(published.read_bytes()).z_by_event
        _at(monkeypatch, DRAFT)
        _stub(monkeypatch, "check_published_record")
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 1
        assert not (out / phase1_run.CHECK_PUBLISHED_FILE).exists()
        path.write_bytes(kept)
        with pytest.raises(ReachedError):
            run(*_check_argv(registry, published, out))

    def test_the_record_is_written_once(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Refused before check 1 is computed again: the check is not reached."""
        registry, published = _snapshots(tmp_path, monkeypatch)
        _at(monkeypatch, DRAFT)
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 0
        written = (out / phase1_run.CHECK_PUBLISHED_FILE).read_bytes()
        _stub(monkeypatch, "check_published_record")
        assert run(*_check_argv(registry, published, out)) == 1
        assert (out / phase1_run.CHECK_PUBLISHED_FILE).read_bytes() == written

    @pytest.mark.parametrize(
        "edit",
        [
            "passed",
            "check_passed",
            "check_count",
            "before_registration",
            "lock_state_names_r",
            "a_check_missing",
            "another_check",
            "another_registry",
            "another_commit",
        ],
    )
    def test_the_reader_re_derives_the_record(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, edit: str
    ) -> None:
        """Each pass is re-derived from the figures stored beside it, and ``before_registration``
        from the lock state: an edited record is refused, and through the driver's read-back
        (which reads what it wrote) the unedited one reads."""
        registry, published = _five_hundred_pages(tmp_path, monkeypatch)
        _at(monkeypatch, DRAFT)
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 0
        envelope = _check_record(out)
        assert phase1_run.check_published_failures(envelope) == []
        result = envelope["result"]
        block = result["checks"]["published_record"]
        if edit == "passed":
            result["passed"] = False
        elif edit == "check_passed":
            block["passed"] = False
        elif edit == "check_count":
            block["count"] = 499
        elif edit == "before_registration":
            result["before_registration"] = False
        elif edit == "lock_state_names_r":
            result["inputs"]["lock_state"]["registration_commit"] = "a" * 40
        elif edit == "a_check_missing":
            result["checks"] = {}
        elif edit == "another_check":
            result["checks"]["renumberings"] = {"passed": True}
        elif edit == "another_registry":
            result["inputs"]["registry_sha256"] = "0" * 64
        else:
            envelope["git_commit"] = "abc123"
        assert phase1_run.check_published_failures(envelope)
        with pytest.raises(ValueError):
            phase1_run.read_check_published(envelope)


# --------------------------------------------------------------- the era check's commit chain

#: Each change from C, the commit Phase 1's clone and cleanings are made at, to F, the commit a step
#: after §7.8-D2's freeze runs at, and whether that step reads C's artefacts. Oracle: the owner's
#: decision (``docs/preregistration_design_notes.md`` 2026-12-06, fourth entry, item 2), "accepts
#: an earlier commit whose only difference from the freeze commit F is the freeze file ... strict
#: about everything else"; the brief's five cells. The rest of the chain's truth table is
#: ``tests/audit/test_post_lock_freeze.py``'s, on the function itself.
F_CELLS: dict[str, tuple[dict[str, str], bool]] = {
    "the_same_commit": ({}, True),
    "the_freeze_only": ({ERA_FREEZE_REL: "{}\n"}, True),
    "the_freeze_and_code": ({ERA_FREEZE_REL: "{}\n", "src/gcpsig/__init__.py": "X = 1\n"}, False),
    "code_only": ({"src/gcpsig/__init__.py": "X = 1\n"}, False),
    "the_freeze_at_another_path": ({"configs/era_freeze_v2.json": "{}\n"}, False),
}


@dataclass
class Chained:
    """Phase 1's clone and both cleanings, made at C, a commit of a scratch repository."""

    repo: _Repo
    c: str
    raw: Path
    clone: Path
    prepared: Prepared

    def at_f(self, monkeypatch: pytest.MonkeyPatch, changes: dict[str, str]) -> str:
        """Commit ``changes`` on C (none: run at C itself), and run the driver's next step there."""
        f = self.c
        if changes:
            for rel, text in changes.items():
                (self.repo.root / rel).parent.mkdir(parents=True, exist_ok=True)
                (self.repo.root / rel).write_text(text)
            f = self.repo.commit("F")
        monkeypatch.setattr(drv, "start_state", lambda _driver: f)
        return f


@pytest.fixture
def chained(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer) -> Chained:
    """As :func:`prepared`, at C: the whole span fetched, the clone built and both arms cleaned, the
    snapshots pinned. The chain reads the scratch repository (``post_lock_freeze``'s root, read at
    call time, moved onto it), so C and F are real commits git compares."""
    repo = _Repo(tmp_path / "repo")
    c = repo.commit("C")
    monkeypatch.setattr(post_lock_freeze, "_REPO_ROOT", repo.root)
    monkeypatch.setattr(drv, "start_state", lambda _driver: c)
    raw, archive, error_list = tmp_path / "raw", tmp_path / "archive", tmp_path / "error_list"
    _fetch_all(monkeypatch, raw)
    clone = _build_clone(raw, tmp_path, git_head=c)
    _at(monkeypatch, AFTER_K)
    argv = ["clean", "--raw", str(raw), "--out", str(archive), "--span", "archive"]
    assert run(*argv, "--clone-archive", str(clone)) == 0
    argv = ["clean", "--raw", str(raw), "--out", str(error_list), "--span", "archive"]
    assert run(*argv, "--clone-archive", str(clone), "--arm", "error_list") == 0
    registry, published = _snapshots(tmp_path, monkeypatch)
    return Chained(
        repo, c, raw, clone, Prepared(archive, registry, published, tmp_path / "out", error_list)
    )


class TestTheEraCommitChain:
    """The freeze is committed between the cleaning and the reproduction (amendment 2026-12-05,
    second entry), so the steps after it run at F and read the clone and cleanings made at C: the
    reproduction reads both cleanings (:func:`~gcpsig.acquisition.phase1_run.read_clean_record`,
    which the released runs of Phases 3 to 5 read them through too), and a cleaning at F reads the
    clone's label (:func:`~gcpsig.controls.phase4_run.read_clone_label`, which the Phase-4 real fit
    reads it through too). Each through the driver's ``main``, where it stopped read as elsewhere in
    this file: accepted reaches the stubbed computation, refused exits before it."""

    @pytest.mark.parametrize("cell", sorted(F_CELLS))
    def test_the_reproduction_at_f_reads_the_cleanings_made_at_c(
        self, monkeypatch: pytest.MonkeyPatch, chained: Chained, settled: None, cell: str
    ) -> None:
        changes, accepted = F_CELLS[cell]
        chained.at_f(monkeypatch, changes)
        _stub(monkeypatch, "reproduce_published_result")
        if accepted:
            with pytest.raises(ReachedError):
                run(*chained.prepared.argv())
        else:
            assert run(*chained.prepared.argv()) == 1
        assert not (chained.prepared.out / VERDICT_FILE).exists()

    @pytest.mark.parametrize("cell", sorted(F_CELLS))
    def test_a_cleaning_at_f_reads_the_clone_built_at_c(
        self, monkeypatch: pytest.MonkeyPatch, chained: Chained, tmp_path: Path, cell: str
    ) -> None:
        changes, accepted = F_CELLS[cell]
        chained.at_f(monkeypatch, changes)
        _stub(monkeypatch, "clean_archive")
        argv = ["clean", "--raw", str(chained.raw), "--out", str(tmp_path / "again")]
        argv += ["--span", "archive", "--clone-archive", str(chained.clone)]
        if accepted:
            with pytest.raises(ReachedError):
                run(*argv)
        else:
            assert run(*argv) == 3

    def test_a_cleaning_made_after_f_is_not_read_at_f(
        self, monkeypatch: pytest.MonkeyPatch, chained: Chained, settled: None
    ) -> None:
        """The chain runs one way: the reproduction at C does not read a cleaning made at F, though
        the two differ by the freeze alone."""
        f = chained.at_f(monkeypatch, {ERA_FREEZE_REL: "{}\n"})
        for where in (chained.prepared.archive, chained.prepared.error_list):
            record = where / CLEAN_RECORD
            record.write_text(json.dumps({**json.loads(record.read_text()), "git_head": f}))
        _stub(monkeypatch, "reproduce_published_result")
        with pytest.raises(ReachedError):
            run(*chained.prepared.argv())
        monkeypatch.setattr(drv, "start_state", lambda _driver: chained.c)
        assert run(*chained.prepared.argv()) == 1


# ----------------------------------------------------------- §6.6's day-of-year diagnostic

#: The day-of-year step's main set, shrunk: 1-4 January are §6.6's window, 5-8 January its
#: baseline, and 6 January a measured gap the server does not serve. The tuning set's two days, 30
#: and 31 December, are window days by date that the step must not read.
DOY_MAIN = (date(2000, 1, 1), date(2000, 1, 8))
DOY_GAP = date(2000, 1, 6)
#: The seconds each main-set day beyond :data:`SECONDS`'s is served with.
DOY_SECONDS = 1500
#: K's A_W in the fixture's registered.yaml: ``tests/test_registered.py``'s document's.
UNIT = 1.5745e-2


@dataclass
class Released:
    """A whole span cleaned after K, a reproduced Phase-1 verdict naming that cleaning, and K."""

    archive: Path
    error_list: Path
    verdict: Path
    registered: Path
    out: Path
    tmp: Path

    def argv(
        self, *, verdict: Path | None = None, archive: Path | None = None, out: Path | None = None
    ) -> list[str]:
        return [
            "day-of-year",
            "--archive",
            str(self.archive if archive is None else archive),
            "--phase1-verdict",
            str(self.verdict if verdict is None else verdict),
            "--registered",
            str(self.registered),
            "--out",
            str(self.out if out is None else out),
        ]

    def verdict_with(self, name: str, **changes: Any) -> Path:
        """Another Phase-1 verdict, ``changes`` made (:func:`write_phase1_verdict`'s)."""
        given: dict[str, Any] = {
            "first_day": TUNING[0],
            "last_day": DOY_MAIN[1],
            "clean_record_sha256": _sha(self.archive / CLEAN_RECORD),
            "error_list_clean_record_sha256": _sha(self.error_list / CLEAN_RECORD),
        }
        path = write_phase1_verdict(self.tmp / name / VERDICT_FILE, HEAD, **{**given, **changes})
        # The main set here is eight days, one of them listed as not held.
        write_release(path, days=8, left_out=1)
        return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _registered(directory: Path, unit: float) -> Path:
    """K's registered.yaml, its every other key ``tests/test_registered.py``'s, A_W ``unit``."""
    document = _document()
    document["day_of_year"]["fixed_date_unit"] = unit
    directory.mkdir(parents=True, exist_ok=True)
    return _written(document, directory)


@pytest.fixture
def released(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer) -> Released:
    """The whole span fetched and cleaned after K under each arm's list, as the Phase-1 job cleans
    it, with the main set moved onto :data:`DOY_MAIN`; a Phase-1 verdict at this commit that covers
    the main set and names both cleanings, as ``reproduce`` names them, with the release beside it;
    K's file."""
    monkeypatch.setitem(phase1_run.SPANS, "main", DOY_MAIN)
    monkeypatch.setitem(phase1_run.SPANS, "archive", (TUNING[0], DOY_MAIN[1]))
    # §4.1's record lists the gap, as an amendment would once it stayed absent.
    record = tmp_path / "days_not_held.csv"
    record.write_text(
        f"day,outcome,seen,evidence\n{DOY_GAP.isoformat()},absent,2026-12-10,HTTP 404\n"
    )
    monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", record)
    server.serve(
        [d for d in _days(DOY_MAIN) if d not in SECONDS and d != DOY_GAP], range(DOY_SECONDS)
    )
    raw, archive, error_list = tmp_path / "raw", tmp_path / "archive", tmp_path / "error_list"
    _fetch_all(monkeypatch, raw)
    clone = _build_clone(raw, tmp_path)
    _at(monkeypatch, AFTER_K)
    for out, arm in ((archive, "primary"), (error_list, "error_list")):
        argv = ["clean", "--raw", str(raw), "--out", str(out), "--span", "archive"]
        assert run(*argv, "--clone-archive", str(clone), "--arm", arm) == 0
    monkeypatch.setattr(phase1_run, "MAIN_SET", DOY_MAIN)
    monkeypatch.setattr(failure_disclosed, "MAIN_SET", DOY_MAIN)
    given = Released(
        archive, error_list, tmp_path, _registered(tmp_path / "k", UNIT), tmp_path / "doy", tmp_path
    )
    given.verdict = given.verdict_with("p1")
    return given


class TestTheDayOfYearDiagnostic:
    """§6.6's day-of-year diagnostic, "a label-free Phase-1 profile" deciding nothing, as its own
    step of the Phase-1 driver (the owner's decision of 2026-12-06,
    ``docs/preregistration_design_notes.md`` fourth entry, item 1), through the driver's ``main``.

    Each refusal is shown to stop before the archive is read: ``archive_day_statistics``, the
    step's one read of a trial value, is replaced by a stub that raises
    :class:`~tests.acquisition.phase1_days.ReachedError`, and each has a mirror that reaches it. An
    order refusal and the Phase-1 hold exit 3, any other refusal 1. Oracles: the days served, by
    hand, for what the step reads; :mod:`gcpsig.acquisition.day_of_year` called directly on the
    same archive for its figures (self-consistency, §3: §6.6's arithmetic is
    ``tests/acquisition/test_day_of_year.py``'s).
    """

    def test_the_record_profiles_the_main_sets_days(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """Hand oracle for what is read: the window is 1-4 January, the tuning set's 30 and 31
        December left out though their dates are the window's; the baseline 5, 7 and 8 January; the
        gap listed unreported. Each day's seconds are the seconds it was served with."""
        assert run(*released.argv()) == 0
        envelope = read_verdict_envelope(released.out / DAY_OF_YEAR_FILE)
        assert envelope["control_id"] == DAY_OF_YEAR_CONTROL_ID
        assert envelope["git_commit"] == HEAD
        result = envelope["result"]
        assert result["span"] == {"first_day": "2000-01-01", "last_day": "2000-01-08"}
        assert result["fixed_date_unit"] == UNIT
        assert result["days_unreported"] == ["2000-01-06"]
        served = {
            date(2000, 1, 1): 2000,
            date(2000, 1, 2): 900,
            **{date(2000, 1, d): DOY_SECONDS for d in (3, 4, 5, 7, 8)},
        }
        departure = result["departure"]
        window = [d for d in served if d.day <= 4]
        assert (departure["window_days"], departure["window_seconds"]) == (
            4,
            sum(served[d] for d in window),
        )
        assert (departure["baseline_days"], departure["baseline_seconds"]) == (
            3,
            sum(served[d] for d in served if d not in window),
        )
        assert [
            (r["month"], r["day"], r["n_seconds"], r["n_days"]) for r in result["calendar_profile"]
        ] == [(d.month, d.day, served[d], 1) for d in sorted(served)]
        days = archive_day_statistics(released.archive, *DOY_MAIN)
        assert departure == json.loads(
            json.dumps(departure_record(new_year_departure(days, fixed_date_unit=UNIT)))
        )
        assert result["calendar_profile"] == [
            {"month": m, "day": d, "mean_sq": mean, "n_seconds": s, "n_days": n}
            for (m, d), (mean, s, n) in calendar_profile(days).items()
        ]
        assert result["construction"] == json.loads(json.dumps(day_of_year_construction()))
        assert result["decides"] == DAY_OF_YEAR_DECIDES

    def test_the_record_names_what_released_it(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """The verdict by its path, sha256 and commit, and the cleaning it read by its record's
        sha256, as the real Phases 3-5 name them; K's file by its sha256. Oracle: the files' bytes,
        hashed here."""
        assert run(*released.argv()) == 0
        envelope = read_verdict_envelope(released.out / DAY_OF_YEAR_FILE)
        doc = json.loads((released.out / DAY_OF_YEAR_FILE).read_text())
        assert doc["phase1_verdict"]["sha256"] == _sha(released.verdict)
        assert doc["phase1_verdict"]["git_commit"] == HEAD
        assert set(doc["phase1_cleaning"]) == {"primary"}
        assert doc["phase1_cleaning"]["primary"]["record_sha256"] == _sha(
            released.archive / CLEAN_RECORD
        )
        assert envelope["result"]["inputs"]["registered"]["sha256"] == _sha(released.registered)

    def test_the_record_names_the_code_it_imported(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """Its import manifest lists files, by their blobs. The manifest reads this checkout's git
        state and is empty without one (``import_manifest``), as in the mutation harness's working
        copies, which carry no ``.git``: there the case cannot be read, and is skipped."""
        if not (_ROOT / ".git").exists():
            pytest.skip("the import manifest reads this checkout's git state, which a copy lacks")
        assert run(*released.argv()) == 0
        doc = json.loads((released.out / DAY_OF_YEAR_FILE).read_text())
        assert doc["import_manifest"]["files"]

    def test_a_w_is_the_one_in_ks_file(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """The unit is read from the file the step is given, not held anywhere else: a K at twice
        the unit gives the same variance ratio and half the estimate. The default is the
        repository's ``configs/registered.yaml``."""
        assert run(*released.argv()) == 0
        doubled = _registered(released.tmp / "k2", 2 * UNIT)
        other = released.tmp / "doy2"
        argv = released.argv(out=other)
        argv[argv.index("--registered") + 1] = str(doubled)
        assert run(*argv) == 0
        one, two = (
            read_verdict_envelope(out / DAY_OF_YEAR_FILE)["result"] for out in (released.out, other)
        )
        assert two["fixed_date_unit"] == 2 * UNIT
        assert two["departure"]["ratio_departure"] == one["departure"]["ratio_departure"]
        assert two["departure"]["estimate"] == one["departure"]["ratio_departure"] / (2 * UNIT)
        default = released.tmp / "doy3"
        argv = released.argv(out=default)
        at = argv.index("--registered")
        monkeypatch.setattr(drv, "DEFAULT_REGISTERED_PATH", doubled)
        assert run(*argv[:at], *argv[at + 2 :]) == 0
        assert read_verdict_envelope(default / DAY_OF_YEAR_FILE)["result"]["fixed_date_unit"] == (
            2 * UNIT
        )

    def test_before_k_it_reads_nothing(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """The Lock-in clause: no main-set file is read before K."""
        _stub(monkeypatch, "archive_day_statistics")
        _at(monkeypatch, AFTER_R)
        assert run(*released.argv()) == 3
        _at(monkeypatch, DRAFT)
        assert run(*released.argv()) == 3
        _at(monkeypatch, AFTER_K)
        with pytest.raises(ReachedError):
            run(*released.argv())

    @pytest.mark.parametrize(
        "verdict",
        [
            *BROKEN_RELEASES,
            "another_commit",
            "short_of_the_main_set",
            "no_file",
            "not_a_verdict",
        ],
    )
    def test_the_phase1_hold_releases_it(
        self, monkeypatch: pytest.MonkeyPatch, released: Released, verdict: str
    ) -> None:
        """Held as the real Phases 3-5 are (:func:`gcpsig.acquisition.failure_disclosed.
        require_disclosed_release`, which the driver stands in for the registered hold): a verdict
        with no release that holds on it, written at another commit, or that does not cover the main
        set exits 3, as does a path with no verdict. The mirror,
        :meth:`test_the_hold_s_mirror_reaches_the_archive`."""
        _stub(monkeypatch, "archive_day_statistics")
        if verdict in BROKEN_RELEASES:
            path = released.verdict_with("v")
            break_release(path, verdict)
        elif verdict == "another_commit":
            path = write_phase1_verdict(
                released.tmp / "v" / VERDICT_FILE,
                "f" * 40,
                first_day=TUNING[0],
                last_day=DOY_MAIN[1],
                clean_record_sha256=_sha(released.archive / CLEAN_RECORD),
            )
        elif verdict == "short_of_the_main_set":
            path = released.verdict_with("v", last_day=DOY_MAIN[1] - timedelta(days=1))
        elif verdict == "no_file":
            path = released.tmp / "absent.json"
        else:
            path = released.tmp / "junk.json"
            path.write_text("[]")
        assert run(*released.argv(verdict=path)) == 3
        assert not released.out.exists()

    def test_the_hold_s_mirror_reaches_the_archive(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """Whether check 2 passes decides nothing (§11)."""
        _stub(monkeypatch, "archive_day_statistics")
        for name, reproduced in (("passes", True), ("fails", False)):
            path = released.verdict_with(name, reproduced=reproduced)
            with pytest.raises(ReachedError):
                run(*released.argv(verdict=path))

    @pytest.mark.parametrize(
        "broken", ["the_arms_cleaning", "a_cleaning_the_verdict_does_not_name", "parquet_rewritten"]
    )
    def test_the_archive_is_the_cleaning_the_verdict_names(
        self, monkeypatch: pytest.MonkeyPatch, released: Released, broken: str
    ) -> None:
        """The whole span's primary cleaning at this commit, and the one the verdict names
        (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`): §8's error-list arm's
        cleaning, a valid cleaning of the span, is refused, as is the primary one under a verdict
        naming another record. Each exits 1 before the archive is read."""
        _stub(monkeypatch, "archive_day_statistics")
        argv = released.argv()
        if broken == "the_arms_cleaning":
            argv = released.argv(archive=released.error_list)
        elif broken == "a_cleaning_the_verdict_does_not_name":
            argv = released.argv(verdict=released.verdict_with("v", clean_record_sha256="0" * 64))
        else:
            parquet = next(iter(sorted(released.archive.glob("*.parquet"))))
            parquet.write_bytes(parquet.read_bytes() + b"\0")
        assert run(*argv) == 1
        assert not released.out.exists()

    @pytest.mark.parametrize("k", ["absent", "a_unit_of_zero", "not_yaml"])
    def test_k_s_file_must_hold_a_unit(
        self, monkeypatch: pytest.MonkeyPatch, released: Released, k: str
    ) -> None:
        """Pre-lock the repository's file is absent by design; a file the loader refuses
        (:class:`gcpsig.registered.RegisteredValuesError`) exits 1 likewise, before the archive."""
        _stub(monkeypatch, "archive_day_statistics")
        if k == "absent":
            released.registered = released.tmp / "no_k.yaml"
        elif k == "a_unit_of_zero":
            released.registered = _registered(released.tmp / "k0", 0.0)
        else:
            released.registered.write_text("{not: [yaml")
        assert run(*released.argv()) == 1
        assert not released.out.exists()

    def test_its_record_is_written_once(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """Refused before the archive is read again, not after."""
        assert run(*released.argv()) == 0
        written = (released.out / DAY_OF_YEAR_FILE).read_bytes()
        _stub(monkeypatch, "archive_day_statistics")
        assert run(*released.argv()) == 1
        assert (released.out / DAY_OF_YEAR_FILE).read_bytes() == written

    def test_code_that_moved_writes_no_record(
        self, monkeypatch: pytest.MonkeyPatch, released: Released
    ) -> None:
        """The driver's end check (``unmoved``) runs before the record is written; the mirror is
        every passing run above, where it is substituted by a no-op."""

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("the code moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        assert run(*released.argv()) == 1
        assert not (released.out / DAY_OF_YEAR_FILE).exists()


def _moved(_commit: str, _driver: Path) -> None:
    raise RuntimeError("the code moved")


class TestEveryStepChecksItsCodeBeforeItRecords:
    """The driver's end check (``unmoved``, :func:`gcpsig.controls.runners._verdict.unmoved`)
    refuses a record whose code moved since the step started. It is wired into every step that
    records, and until round 11's test-vacuity lens (V1) was tested on the day-of-year step alone
    (:class:`TestTheDayOfYearDiagnostic`), so the fetch, the cleaning and the reproduction could
    each drop it with the suite green. Each step here meets an end check that raises: it exits 1
    (a refusal of the step, not of the order) and writes no record. The mirror is every passing
    run of that step in this file, where the check is a no-op."""

    def test_check_published_code_that_moved_writes_no_record(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        registry, published = _five_hundred_pages(tmp_path, monkeypatch)
        _at(monkeypatch, DRAFT)
        monkeypatch.setattr(drv, "unmoved", _moved)
        out = tmp_path / "check1"
        assert run(*_check_argv(registry, published, out)) == 1
        assert not (out / phase1_run.CHECK_PUBLISHED_FILE).exists()

    def test_fetch_code_that_moved_writes_no_line(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        monkeypatch.setattr(drv, "unmoved", _moved)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 1
        manifest = raw / FETCH_MANIFEST
        lines = manifest.read_text().splitlines() if manifest.exists() else []
        assert [line for line in lines if '"day"' in line] == []

    def test_clean_code_that_moved_writes_no_record(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: FakeServer
    ) -> None:
        raw, out = tmp_path / "raw", tmp_path / "out"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        monkeypatch.setattr(drv, "unmoved", _moved)
        assert run("clean", "--raw", str(raw), "--out", str(out), "--span", "tuning") == 1
        assert not (out / CLEAN_RECORD).exists()

    def test_reproduce_code_that_moved_writes_no_verdict(
        self, monkeypatch: pytest.MonkeyPatch, prepared: Prepared, settled: None
    ) -> None:
        monkeypatch.setattr(drv, "unmoved", _moved)
        assert run(*prepared.argv()) == 1
        assert not (prepared.out / VERDICT_FILE).exists()


class TestTheStatus:
    def test_the_status_reads_no_trial_value_and_runs_before_r(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        server: FakeServer,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        raw = tmp_path / "raw"
        _at(monkeypatch, AFTER_R)
        assert run("fetch", "--raw", str(raw), "--span", "tuning") == 0
        capsys.readouterr()
        _stub(monkeypatch, "clean_archive")
        _stub(monkeypatch, "reproduce_published_result")
        _at(monkeypatch, DRAFT)
        assert run("status", "--raw", str(raw), "--archive", str(tmp_path / "a")) == 0
        status = json.loads(capsys.readouterr().out)
        assert status["allowed"] == {"tuning": False, "main": False}
        assert status["fetch"]["counts"]["fetched"] == 2
        assert status["clean"] is None


# ------------------------------------------------------------------------------------ the job file


def _job_code() -> str:
    return "\n".join(
        line for line in _JOB.read_text(encoding="utf-8").splitlines() if not line.startswith("#")
    )


def _job_env(tmp: Path, **extra: str) -> dict[str, str]:
    return {
        "PATH": SYSTEM_PATH,
        "HOME": str(tmp),
        "REPO": str(tmp / "repo"),
        "OUTDIR": str(tmp / "out"),
        "RAW": str(tmp / "raw"),
        "ARCHIVE": str(tmp / "archive"),
        "CAL_VENV": str(tmp / "venv"),
        **extra,
    }


@dataclass
class PinnedJob:
    """The job at a stand-in R: a repository holding the driver's path, ``PRECOMMIT_SHA`` set to
    its commit, and an interpreter that records each script call."""

    job: Path
    calls: Path
    tmp: Path

    def run(self, **env: str) -> tuple[int, list[list[str]]]:
        done = subprocess.run(
            ["bash", str(self.job)],
            env=_job_env(self.tmp, **env),
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        text = self.calls.read_text() if self.calls.exists() else ""
        calls = [c.strip("\n").split("\n") for c in text.split("---\n") if c.strip()]
        return done.returncode, [c for c in calls if c[1] != "status"]


@pytest.fixture
def pinned(tmp_path: Path) -> Iterator[PinnedJob]:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_phase1_run.py").write_text("# stand-in\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    text = _JOB.read_text(encoding="utf-8")
    assert text.count('PRECOMMIT_SHA="set-at-R"') == 1
    job = tmp_path / "job.pbs"
    job.write_text(text.replace('PRECOMMIT_SHA="set-at-R"', f'PRECOMMIT_SHA="{sha}"'))
    calls = tmp_path / "calls"
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then echo stand-in; exit 0; fi\n'
        f"printf '%s\\n' \"$@\" >> {calls}\n"
        f"echo --- >> {calls}\n"
    )
    (venv / "python").chmod(0o755)
    yield PinnedJob(job=job, calls=calls, tmp=tmp_path)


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
            env=_job_env(tmp_path, STEP="clean", SPAN="tuning"),
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The post-lock jobs' pattern (``scripts/hpc/phase4/study1_phase4_run.pbs``)."""
        code = _job_code()
        assert "set -euo pipefail" in code
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
            assert f"export {var}=1" in code
        assert 'export PYTHONPATH="$REPO/src"' in code
        assert 'PRECOMMIT_SHA="set-at-R"' in code
        assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
        assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$SCRIPT"' in code
        assert 'git diff --quiet HEAD -- src "$SCRIPT"' in code
        assert 'git status --porcelain --untracked-files=all -- src "$SCRIPT"' in code
        assert "realpath('$REPO/src') + os.sep" in code
        assert "SCRIPT=scripts/study1_phase1_run.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    def test_the_job_does_not_fetch(self, pinned: PinnedJob) -> None:
        """A compute node has no internet: the fetch runs on a login node, and the job refuses it."""
        code, calls = pinned.run(STEP="fetch", SPAN="tuning")
        assert code != 0 and calls == []

    def test_the_tuning_cleaning(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="clean", SPAN="tuning")
        assert code == 0 and len(calls) == 1
        assert calls[0][1:] == [
            "clean",
            "--raw",
            str(pinned.tmp / "raw"),
            "--out",
            str(pinned.tmp / "archive"),
            "--span",
            "tuning",
            "--arm",
            "primary",
            "--workers",
            "1",
        ]

    def test_the_steps_use_the_cores_the_job_was_given(self, pinned: PinnedJob) -> None:
        clean = {"STEP": "clean", "SPAN": "archive", "CLONE_ARCHIVE": "/ca"}
        for env in (clean, {"STEP": "day_of_year", "PHASE1_VERDICT": "/p1"}):
            code, calls = pinned.run(**env, NCPUS="18")
            assert code == 0 and calls[-1][calls[-1].index("--workers") + 1] == "18"

    def test_the_error_list_arm_is_passed_through(self, pinned: PinnedJob) -> None:
        """``ARM`` reaches the driver, which refuses the arm on the tuning set."""
        code, calls = pinned.run(
            STEP="clean", SPAN="archive", CLONE_ARCHIVE="/ca", ARM="error_list"
        )
        assert code == 0 and calls[0][calls[0].index("--arm") + 1] == "error_list"
        code, calls = pinned.run(STEP="clean", SPAN="tuning", ARM="error_list")
        assert code == 0 and calls[0][calls[0].index("--arm") + 1] == "error_list"

    def test_the_whole_span_cleaning_names_the_clone(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="clean", SPAN="archive")
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP="clean", SPAN="archive", CLONE_ARCHIVE="")
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP="clean", SPAN="archive", CLONE_ARCHIVE="/ca")
        assert code == 0 and calls[0][calls[0].index("--clone-archive") + 1] == "/ca"

    def test_the_reproduction(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(
            STEP="reproduce", REGISTRY="/reg.html", PUBLISHED="/res.html", ERROR_LIST_ARCHIVE="/el"
        )
        assert code == 0 and calls[0][1] == "reproduce"
        args = calls[0]
        assert args[args.index("--archive") + 1] == str(pinned.tmp / "archive")
        assert args[args.index("--error-list") + 1] == "/el"
        assert args[args.index("--registry") + 1] == "/reg.html"
        assert args[args.index("--published") + 1] == "/res.html"
        assert args[args.index("--out") + 1] == str(pinned.tmp / "out")

    def test_the_day_of_year_diagnostic(self, pinned: PinnedJob) -> None:
        """§6.6's day-of-year step, on the archive and the reproduce step's verdict, its record
        under the job's output directory; K's file is the clone's own (the driver's default)."""
        code, calls = pinned.run(STEP="day_of_year", PHASE1_VERDICT="/out/phase1_reproduction.json")
        assert code == 0 and len(calls) == 1 and calls[0][1] == "day-of-year"
        args = calls[0]
        assert args[args.index("--archive") + 1] == str(pinned.tmp / "archive")
        assert args[args.index("--phase1-verdict") + 1] == "/out/phase1_reproduction.json"
        assert args[args.index("--out") + 1] == str(pinned.tmp / "out")
        assert "--registered" not in args

    @pytest.mark.parametrize(
        "env",
        [
            {"STEP": "reproduce", "PUBLISHED": "/p", "ERROR_LIST_ARCHIVE": "/el"},
            {"STEP": "reproduce", "REGISTRY": "/r", "ERROR_LIST_ARCHIVE": "/el"},
            {"STEP": "reproduce", "REGISTRY": "/r", "PUBLISHED": "/p"},
            # Set but empty: `set -u` passes them, and only the job's own checks refuse them.
            {"STEP": "reproduce", "REGISTRY": "", "PUBLISHED": "/p", "ERROR_LIST_ARCHIVE": "/el"},
            {"STEP": "reproduce", "REGISTRY": "/r", "PUBLISHED": "", "ERROR_LIST_ARCHIVE": "/el"},
            {"STEP": "reproduce", "REGISTRY": "/r", "PUBLISHED": "/p", "ERROR_LIST_ARCHIVE": ""},
            {"STEP": "day_of_year"},
            {"STEP": "day_of_year", "PHASE1_VERDICT": ""},
            {"STEP": "clean", "SPAN": ""},
            {"STEP": "clean"},
            {"STEP": "clean", "SPAN": "main"},
            {"STEP": "scan"},
        ],
        ids=[
            "no_registry",
            "no_published",
            "no_error_list",
            "empty_registry",
            "empty_published",
            "empty_error_list",
            "no_phase1_verdict",
            "empty_phase1_verdict",
            "empty_span",
            "no_span",
            "main_is_not_a_cleaning",
            "another_step",
        ],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []

    def test_the_mirror_of_each_missing_input_runs(self, pinned: PinnedJob) -> None:
        """Without the mirror, a job refusing every submission would pass the case above."""
        assert (
            pinned.run(STEP="reproduce", REGISTRY="/r", PUBLISHED="/p", ERROR_LIST_ARCHIVE="/el")[0]
            == 0
        )
        assert pinned.run(STEP="clean", SPAN="tuning")[0] == 0
        assert pinned.run(STEP="day_of_year", PHASE1_VERDICT="/v")[0] == 0
