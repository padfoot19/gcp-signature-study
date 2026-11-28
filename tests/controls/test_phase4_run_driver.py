"""The §6.6 run's steps, command line and job file, and the post-lock reading, on a substituted scan.

The scan is substituted at its two seams, the holdout fit (``gcpsig.anomaly.scan``'s, which the run
calls through the module) and the per-chunk scan (``phase4_scan_run._scan_one``), so these tests
reach every step's guards in seconds; ``tests/controls/test_phase4_run.py`` runs the real scan. A
guard is shown to fire by **where** the step stopped: the fit, or the chunks' scan, is replaced by a
stub that raises :class:`_ReachedError`, so a refusal is a ``SystemExit`` before it and a deleted guard
lets the stub raise (``docs/testing_instructions.md`` §2.5 and §2.6). Each refusal has a mirror that
reaches the stub.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

import gcpsig.anomaly.scan as scan_module
from gcpsig.anomaly.enrichment import EventWindow, build_aggregate_score_field
from gcpsig.anomaly.scan import STRIDE_SECONDS, HoldoutFit, ScanResult, build_window_starts
from gcpsig.controls import phase4_run as run
from gcpsig.controls import phase4_scan_run as scan_run
from gcpsig.controls.phase4_run import (
    FIT_PICKLE,
    RUN_REPLICATE,
    VERDICT_FILE,
    compose_run,
    phase4_verdict_failures,
    plan_from_record,
    read_phase4_verdict,
    run_dir,
)
from gcpsig.controls.phase4_scan_run import FIT_RECORD, ScanChunk, chunk_record_path
from gcpsig.controls.runners import phase4_anomaly_scan as runner
from gcpsig.controls.runners import phase4_enrichment_control as control
from gcpsig.controls.runners.aggregator import PHASE4_ANOMALY_SCAN_CONTROL_ID, aggregate_verdicts
from gcpsig.controls.runners.phase4_anomaly_scan import compose_phase4_anomaly_scan
from gcpsig.controls.runners.phase4_enrichment_control import events_digest

UTC = timezone.utc
FIRST = date(2000, 9, 15)
DAYS = 9
LAST = FIRST + timedelta(days=DAYS - 1)
HEAD = "c0ffee" * 6 + "abcd"
_ROOT = Path(__file__).parents[2]
_DRIVER = _ROOT / "scripts" / "study1_phase4_run.py"
_JOB = _ROOT / "scripts" / "hpc" / "phase4" / "study1_phase4_run.pbs"


def _ts(text: str) -> pd.Timestamp:
    return pd.Timestamp(text, tz="UTC")


def _ew(event_id: int, start: str, end: str) -> EventWindow:
    return EventWindow(event_id, _ts(start), _ts(end))


EVENTS: tuple[EventWindow, ...] = (
    _ew(1, "2000-09-16 03:00", "2000-09-16 03:30"),
    _ew(2, "2000-09-18 10:00", "2000-09-18 10:45"),
    _ew(3, "2000-09-20 08:00", "2000-09-20 09:00"),
    _ew(5, "2000-09-21 12:00", "2000-09-21 13:00"),
)
REJECTED: tuple[EventWindow, ...] = (_ew(6, "2000-09-17 20:00", "2000-09-17 20:30"),)


def _load_driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_run", _DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


drv = _load_driver()


def write_calendar(
    path: Path, events: tuple[EventWindow, ...], rejected: tuple[EventWindow, ...]
) -> Path:
    def rows(ws: tuple[EventWindow, ...]) -> list[list[Any]]:
        return [[w.event_id, w.start.isoformat(), w.end.isoformat()] for w in ws]

    doc = {"registry_html_sha256": "synthetic", "events": rows(events), "rejected": rows(rejected)}
    path.write_bytes(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())
    return path


class _ReachedError(Exception):
    """Raised by a stub: the step got past every check before it."""


@dataclass
class Setup:
    archive: Path
    calendar: Path
    out: Path
    fits: list[int]

    def fit_args(self, *extra: str, kind: str = "--real") -> list[str]:
        return [
            "fit",
            "--archive",
            str(self.archive),
            "--calendar",
            str(self.calendar),
            "--out",
            str(self.out),
            kind,
            "--first",
            FIRST.isoformat(),
            "--last",
            LAST.isoformat(),
            "--chunk-days",
            "2",
            "--per-block",
            "2",
            *extra,
        ]

    def scan_args(self, index: int, *, archive: Path | None = None) -> list[str]:
        where = self.archive if archive is None else archive
        return ["scan", "--index", str(index), "--archive", str(where), "--out", str(self.out)]

    def compose_args(self, calendar: Path | None = None) -> list[str]:
        cal = self.calendar if calendar is None else calendar
        return ["compose", "--calendar", str(cal), "--out", str(self.out)]


def _fake_fit(
    archive_dir: Path, start_date: datetime, end_date: datetime, **kwargs: Any
) -> HoldoutFit:
    """Every tenth window held out; a scorer that is only its ``k``."""
    starts = build_window_starts(start_date, end_date)
    holdout = tuple(starts[::10])
    return HoldoutFit(
        scorer=SimpleNamespace(k=kwargs["k_neighbors"]),  # type: ignore[arg-type]
        holdout_window_starts=holdout,
        cache_hit=False,
        cache_key="0" * 16,
        cache_file=Path(kwargs["holdout_cache_dir"]) / "holdout.json",
        n_holdout_signatures_fit=len(holdout),
    )


def _fake_scan(chunk: ScanChunk) -> ScanResult:
    """The chunk's windows not held out, iid normal; its first two count as unscored, one of each.

    The final chunk stops where the whole scan does: its last two positions overrun the span.
    """
    fit, grid = scan_run._CONTEXT["fit"], scan_run._CONTEXT["grid"]
    until = min(chunk.end, grid.end - timedelta(seconds=900 - STRIDE_SECONDS))
    held = set(fit.holdout_window_starts)
    starts = [
        t
        for t in pd.date_range(chunk.start, until, freq="300s", inclusive="left")
        if t.to_pydatetime() not in held
    ]
    rng = np.random.default_rng(chunk.index)
    frame = pd.DataFrame(
        {"window_start": starts[2:], "score": rng.standard_normal(len(starts) - 2)}
    )
    return ScanResult(scores=frame, n_skipped_windows=1, n_partial_windows=1)


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Setup]:
    """A real run's pins moved onto the fixture's span and calendar; the scan substituted."""
    archive = tmp_path / "archive"
    archive.mkdir()
    calendar = write_calendar(tmp_path / "calendar.json", EVENTS, REJECTED)
    accepted, refused = events_digest(EVENTS), events_digest(REJECTED)
    for module in (runner, run):
        monkeypatch.setattr(module, "MAIN_SET", (FIRST, LAST))
        monkeypatch.setattr(module, "PHASE4_CALENDAR_SHA256", accepted)
        monkeypatch.setattr(module, "PHASE4_REJECTED_SHA256", refused)
    import hashlib

    monkeypatch.setattr(
        control, "MAIN_SET_CALENDAR_SHA256", hashlib.sha256(calendar.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(control, "PHASE4_CALENDAR_SHA256", accepted)
    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
    fits: list[int] = []

    def fit(*args: Any, **kwargs: Any) -> HoldoutFit:
        fits.append(1)
        return _fake_fit(*args, **kwargs)

    monkeypatch.setattr(scan_module, "fit_holdout_scorer", fit)
    monkeypatch.setattr(scan_run, "_scan_one", _fake_scan)
    yield Setup(archive=archive, calendar=calendar, out=tmp_path / "out", fits=fits)


def _stop_at_the_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(scan_module, "fit_holdout_scorer", reached)


def _stop_at_the_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(run, "scan_and_save_chunks", reached)


def _run_all(s: Setup, *, kind: str = "--real") -> None:
    assert drv.main(s.fit_args(kind=kind)) == 0
    for index in range(3):
        assert drv.main(s.scan_args(index)) == 0
    assert drv.main(s.compose_args()) == 0


# ------------------------------------------------------------------------------------- fit


class TestTheFitStep:
    def test_a_real_run_on_the_main_set_and_the_calendar_reaches_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.fit_args())

    @pytest.mark.parametrize(
        ("first", "last"),
        [
            (FIRST + timedelta(days=1), LAST),
            (FIRST, LAST - timedelta(days=1)),
            (FIRST - timedelta(days=1), LAST),
        ],
        ids=["a_day_late", "a_day_short", "a_day_early"],
    )
    def test_a_real_run_off_the_main_set_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, first: date, last: date
    ) -> None:
        _stop_at_the_fit(monkeypatch)
        args = setup.fit_args()
        args[args.index("--first") + 1] = first.isoformat()
        args[args.index("--last") + 1] = last.isoformat()
        with pytest.raises(SystemExit):
            drv.main(args)

    def test_a_real_run_with_other_rejected_events_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The calendar file passes its loader (its bytes are pinned): only the runner's input
        check, called by the fit step, reads the rejected events against their registration."""
        _stop_at_the_fit(monkeypatch)
        monkeypatch.setattr(runner, "PHASE4_REJECTED_SHA256", events_digest(()))
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())

    def test_a_real_run_on_a_calendar_file_that_is_not_pinned_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _stop_at_the_fit(monkeypatch)
        other = write_calendar(tmp_path / "other.json", EVENTS, REJECTED[:0])
        args = setup.fit_args()
        args[args.index("--calendar") + 1] = str(other)
        with pytest.raises(SystemExit):
            drv.main(args)

    def test_a_dry_run_reads_any_span_and_calendar(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        _stop_at_the_fit(monkeypatch)
        other = write_calendar(tmp_path / "other.json", EVENTS[:2], ())
        args = setup.fit_args(kind="--synthetic-stand-in")
        args[args.index("--calendar") + 1] = str(other)
        args[args.index("--first") + 1] = (FIRST + timedelta(days=1)).isoformat()
        with pytest.raises(_ReachedError):
            drv.main(args)

    @pytest.mark.parametrize(
        "kinds", [(), ("--real", "--synthetic-stand-in")], ids=["neither", "both"]
    )
    def test_the_kind_of_run_is_stated_once(self, setup: Setup, kinds: tuple[str, ...]) -> None:
        args = [a for a in setup.fit_args() if a != "--real"] + list(kinds)
        with pytest.raises(SystemExit) as stop:
            drv.main(args)
        assert stop.value.code == 2  # argparse's usage error
        assert setup.fits == []

    def test_a_tree_that_cannot_vouch_for_a_run_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def dirty(_driver: Path) -> str:
            raise RuntimeError("dirty")

        _stop_at_the_fit(monkeypatch)
        monkeypatch.setattr(drv, "start_state", dirty)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())

    def test_a_fit_is_written_once(self, setup: Setup) -> None:
        assert drv.main(setup.fit_args()) == 0
        record = (run_dir(setup.out) / FIT_RECORD).read_bytes()
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())
        assert (run_dir(setup.out) / FIT_RECORD).read_bytes() == record
        assert setup.fits == [1]

    def test_the_record_names_the_start_commit_after_the_end_check(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Code that moved while the fit ran leaves no record, so the rerun fits again."""

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())
        assert not (run_dir(setup.out) / FIT_RECORD).exists()
        assert (run_dir(setup.out) / FIT_PICKLE).exists()
        monkeypatch.setattr(drv, "unmoved", lambda _commit, _driver: None)
        assert drv.main(setup.fit_args()) == 0
        doc = json.loads((run_dir(setup.out) / FIT_RECORD).read_text())
        assert doc["provenance"]["git_head"] == HEAD and setup.fits == [1, 1]


# ------------------------------------------------------------------------------------ scan


class TestTheScanStep:
    def test_the_fitted_archive_reaches_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.scan_args(0))

    def test_another_archive_is_refused_before_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        other = tmp_path / "other"
        other.mkdir()
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(0, archive=other))

    def test_another_commit_is_refused_before_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        monkeypatch.setattr(drv, "start_state", lambda _driver: "d" * 40)
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(0))

    @pytest.mark.parametrize("index", [-1, 3])
    def test_a_block_outside_the_plan_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, index: int
    ) -> None:
        """Nine days in two-day chunks are five chunks, three blocks of two."""
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(index))
        with pytest.raises(_ReachedError):
            drv.main(setup.scan_args(2))

    def test_an_unfitted_run_is_refused(self, setup: Setup) -> None:
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(0))

    def test_a_resubmitted_block_scans_only_what_is_missing(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert drv.main(setup.fit_args()) == 0
        assert drv.main(setup.scan_args(0)) == 0
        scanned: list[int] = []

        def counting(chunk: ScanChunk) -> ScanResult:
            scanned.append(chunk.index)
            return _fake_scan(chunk)

        monkeypatch.setattr(scan_run, "_scan_one", counting)
        assert drv.main(setup.scan_args(0)) == 0
        assert drv.main(setup.scan_args(1)) == 0
        assert scanned == [2, 3]


# --------------------------------------------------------------------------------- compose


class TestTheComposeStep:
    def test_a_real_run_composes_reads_and_writes_once(self, setup: Setup) -> None:
        _run_all(setup)
        verdict = json.loads((setup.out / VERDICT_FILE).read_text())
        echo = verdict["result"]["config_echo"]
        assert verdict["git_commit"] == HEAD and verdict["result"]["synthetic_stand_in"] is False
        assert (echo["n_skipped"], echo["n_partial"]) == (5, 5)  # one each in five chunks
        assert echo["calendar_sha256"] == events_digest(EVENTS)
        assert echo["archive_dir"] == str(setup.archive.resolve())
        written = (setup.out / VERDICT_FILE).read_bytes()
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args())
        assert (setup.out / VERDICT_FILE).read_bytes() == written

    def test_a_real_verdict_that_does_not_read_exits_after_writing(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The compose step reads a real verdict back as the post-lock assembly does. Here the
        reading's pins are left at the registered calendar while the run's are the fixture's, so the
        verdict is written and the reading refuses it."""
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        monkeypatch.setattr(run, "PHASE4_CALENDAR_SHA256", control.PHASE4_REJECTED_SHA256)
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args())
        assert (setup.out / VERDICT_FILE).exists()

    def test_a_dry_run_composed_on_another_calendar_is_refused(
        self, setup: Setup, tmp_path: Path
    ) -> None:
        """A dry run reads any calendar; the composition must read the one the fit read, which only
        the fit record's digests can say. Mirror: the fit's calendar composes."""
        assert drv.main(setup.fit_args(kind="--synthetic-stand-in")) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        other = write_calendar(tmp_path / "other.json", EVENTS[:2], REJECTED)
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args(other))
        assert not (setup.out / VERDICT_FILE).exists()
        assert drv.main(setup.compose_args()) == 0

    def test_code_that_moved_while_composing_writes_no_verdict(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args())
        assert not (setup.out / VERDICT_FILE).exists()

    def test_an_incomplete_scan_is_refused(self, setup: Setup) -> None:
        assert drv.main(setup.fit_args()) == 0
        assert drv.main(setup.scan_args(0)) == 0
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args())
        assert not (setup.out / VERDICT_FILE).exists()

    def test_a_dry_runs_verdict_passes_the_lock_in_gates_phase4_audits(
        self, setup: Setup, tmp_path: Path
    ) -> None:
        """The seam with the lock-in gate: a dry run of the driver is the Phase-4 verdict lock-in
        admits, and its echo passes the gate's registered-values audit key for key."""
        _run_all(setup, kind="--synthetic-stand-in")
        verdicts = tmp_path / "verdicts"
        verdicts.mkdir()
        shutil.copyfile(setup.out / VERDICT_FILE, verdicts / VERDICT_FILE)
        config = tmp_path / "registered.yaml"
        config.write_text("# locked configuration\n", encoding="utf-8")
        past = time.time() - 3600.0
        os.utime(config, (past, past))
        gate = aggregate_verdicts(verdicts, config)
        assert not any(PHASE4_ANOMALY_SCAN_CONTROL_ID in f for f in gate.config_audit_failures)
        assert not any(PHASE4_ANOMALY_SCAN_CONTROL_ID in r for r in gate.lock_in_failure_reasons)


# --------------------------------------------------------------------- the composition's guards


@pytest.fixture
def scanned(setup: Setup) -> Path:
    """A real run fitted and scanned in full, not yet composed."""
    assert drv.main(setup.fit_args()) == 0
    for index in range(3):
        assert drv.main(setup.scan_args(index)) == 0
    return setup.out


def _edit(path: Path, change: Any) -> None:
    doc = json.loads(path.read_text())
    change(doc)
    path.write_text(json.dumps(doc))


def _chunk_record(out: Path, index: int) -> Path:
    plan = plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text()))
    return chunk_record_path(out, RUN_REPLICATE, plan.chunks()[index])


class TestTheCompositionRefuses:
    """Each case changes one thing in a scanned run; ``test_the_run_composes`` is the mirror."""

    def test_the_run_composes(self, scanned: Path) -> None:
        result = compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)
        assert result.synthetic_stand_in is False
        assert (result.config_echo["n_skipped"], result.config_echo["n_partial"]) == (5, 5)

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d["provenance"].update(git_head="d" * 40),
            lambda d: d["provenance"].update(archive="/elsewhere/archive"),
            lambda d: d["provenance"].update(archive="relative/archive"),
            lambda d: d.update(chunk=3),
            lambda d: d.update(n_partial_windows=True),
            lambda d: d.update(n_skipped_windows=-1),
            lambda d: d.pop("n_partial_windows"),
        ],
        ids=[
            "another_commit",
            "another_archive",
            "a_relative_archive",
            "another_chunk",
            "a_bool_count",
            "a_negative_count",
            "no_partial_count",
        ],
    )
    def test_a_chunk_record_that_is_not_this_runs(self, scanned: Path, change: Any) -> None:
        _edit(_chunk_record(scanned, 2), change)
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)

    def test_a_chunk_with_scores_and_no_record(self, scanned: Path) -> None:
        """``ValueError``, not the ``FileNotFoundError`` reading the record would raise."""
        _chunk_record(scanned, 1).unlink()
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)

    def test_a_fit_made_at_another_commit(self, scanned: Path) -> None:
        """The fit's record alone names another commit: the chunks' records all name ``HEAD``."""
        _edit(run_dir(scanned) / FIT_RECORD, lambda d: d["provenance"].update(git_head="d" * 40))
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)

    def test_a_composition_at_another_commit(self, scanned: Path) -> None:
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head="d" * 40)

    def test_events_that_are_not_the_fits(self, scanned: Path) -> None:
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, (), git_head=HEAD)

    def test_a_calendar_registered_since_the_fit(
        self, scanned: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The fit read the calendar then registered; the pins have moved since. The fit's record
        and the chunks agree with the composition, so only the runner's composition, which checks
        its inputs again, can see it."""
        monkeypatch.setattr(runner, "PHASE4_CALENDAR_SHA256", events_digest(EVENTS[:-1]))
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)

    def test_a_span_moved_since_the_fit(
        self, scanned: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(runner, "MAIN_SET", (FIRST, LAST + timedelta(days=1)))
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)

    def test_an_unplanned_chunk_file(self, scanned: Path) -> None:
        (run_dir(scanned) / "chunk_009.parquet").write_bytes(
            (run_dir(scanned) / "chunk_000.parquet").read_bytes()
        )
        with pytest.raises(ValueError):
            compose_run(scanned, EVENTS, REJECTED, git_head=HEAD)

    def test_an_unfitted_run(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            compose_run(tmp_path, EVENTS, REJECTED, git_head=HEAD)


class TestTheRunnersCompositionRefusesAnotherSpansField:
    def test_a_field_of_another_span(self, scanned: Path) -> None:
        """The runner's composition checks the field against the span it echoes. Oracle: the same
        scores on a span one day longer compose there and are refused here."""
        frames = [pd.read_parquet(p) for p in sorted(run_dir(scanned).glob("chunk_*.parquet"))]
        scores = pd.concat(frames, ignore_index=True)
        start = datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=UTC)
        end = start + timedelta(days=DAYS)
        kwargs: dict[str, Any] = {
            "start_date": start,
            "end_date": end,
            "events": EVENTS,
            "rejected_events": REJECTED,
            "synthetic_stand_in": True,
            "archive_dir": "/a",
            "holdout_size": 0,
            "n_skipped": 0,
            "n_partial": 0,
        }
        same = build_aggregate_score_field(scores, start_date=start, end_date=end)
        longer = build_aggregate_score_field(
            scores, start_date=start, end_date=end + timedelta(days=1)
        )
        compose_phase4_anomaly_scan(same, **kwargs)
        with pytest.raises(ValueError):
            compose_phase4_anomaly_scan(longer, **kwargs)


# ----------------------------------------------------------------------------- the reading


@pytest.fixture
def verdict(setup: Setup) -> dict[str, Any]:
    """A real run's verdict, composed by the driver."""
    _run_all(setup)
    envelope: dict[str, Any] = json.loads((setup.out / VERDICT_FILE).read_text())
    return envelope


def _mutated(envelope: dict[str, Any], change: Any) -> dict[str, Any]:
    doc = copy.deepcopy(envelope)
    change(doc)
    return doc


def _echo(doc: dict[str, Any]) -> dict[str, Any]:
    echo: dict[str, Any] = doc["result"]["config_echo"]
    return echo


def _headline(doc: dict[str, Any]) -> dict[str, Any]:
    headline: dict[str, Any] = doc["result"]["aggregate"]["headline"]
    return headline


#: One change each, every one a single audit's: the reading refuses each, and reads the unchanged
#: verdict (``test_the_runs_verdict_reads``).
_ONE_CHANGE = {
    "another_control": lambda d: d.update(control_id="phase4_enrichment_control"),
    "no_commit": lambda d: d.update(git_commit="unknown"),
    "a_stand_in": lambda d: d["result"].update(synthetic_stand_in=True),
    "a_stand_in_echo": lambda d: _echo(d).update(synthetic_stand_in=True),
    "the_string_False": lambda d: d["result"].update(synthetic_stand_in="False"),
    "another_k": lambda d: _echo(d).update(k_neighbors=15),
    "a_float_k": lambda d: _echo(d).update(k_neighbors=50.0),
    "another_band": lambda d: _echo(d).update(structure_q_band=38.94),
    "no_lags": lambda d: _echo(d).pop("structure_max_lag_days"),
    "a_day_late": lambda d: _echo(d).update(start_date="2000-09-16T00:00:00+00:00"),
    "a_day_short": lambda d: _echo(d).update(end_date="2000-09-23T00:00:00+00:00"),
    "a_naive_span": lambda d: _echo(d).update(start_date="2000-09-15T00:00:00"),
    "another_calendar": lambda d: _echo(d).update(calendar_sha256="0" * 64),
    "other_rejected_events": lambda d: _echo(d).update(rejected_sha256="0" * 64),
    "no_partial_count": lambda d: _echo(d).pop("n_partial"),
    "a_partial_count_off_by_one": lambda d: _echo(d).update(n_partial=_echo(d)["n_partial"] + 1),
    "a_scored_count_off_by_one": lambda d: _headline(d).update(
        n_windows_scored=_headline(d)["n_windows_scored"] - 1
    ),
    "the_zone_flipped": lambda d: d["result"].update(verdict_zone="enriched"),
    "significant_flipped": lambda d: _headline(d).update(significant=True),
    "outcome_5_flipped": lambda d: d["result"].update(
        event_independent_anomalies=not d["result"]["event_independent_anomalies"]
    ),
    "q_unread": lambda d: d["result"].update(structure_q=None),
    "no_amplitude": lambda d: d["result"].update(seasonal_amplitude=None),
}


class TestTheReading:
    def test_the_runs_verdict_reads(self, verdict: dict[str, Any]) -> None:
        """Oracle for the two values: §6.6's p < 0.01 and §7.4's Q > 18.42 beside it."""
        assert phase4_verdict_failures(verdict) == []
        reading = read_phase4_verdict(verdict)
        p, q = _headline(verdict)["p_value"], verdict["result"]["structure_q"]
        assert reading.enrichment is (p < 0.01) is False
        assert reading.event_independent_anomalies is (q > 18.42)
        assert (reading.n_skipped, reading.n_partial) == (5, 5)

    @pytest.mark.parametrize("name", sorted(_ONE_CHANGE))
    def test_one_change_is_refused(self, verdict: dict[str, Any], name: str) -> None:
        envelope = _mutated(verdict, _ONE_CHANGE[name])
        failures = phase4_verdict_failures(envelope)
        assert len(failures) == 1, failures
        with pytest.raises(ValueError):
            read_phase4_verdict(envelope)

    def test_an_enriched_headline_reads_enriched_and_not_outcome_5(
        self, verdict: dict[str, Any]
    ) -> None:
        """The mirror of the flips: a p below 0.01 with the zone, the flag and Outcome 5 to match."""

        def enriched(d: dict[str, Any]) -> None:
            _headline(d).update(p_value=0.001, significant=True)
            d["result"].update(verdict_zone="enriched", event_independent_anomalies=False)

        reading = read_phase4_verdict(_mutated(verdict, enriched))
        assert reading.enrichment is True and reading.event_independent_anomalies is False

    def test_a_q_above_the_band_reads_outcome_5(self, verdict: dict[str, Any]) -> None:
        def structured(d: dict[str, Any]) -> None:
            d["result"].update(structure_q=40.0, event_independent_anomalies=True)

        assert read_phase4_verdict(_mutated(verdict, structured)).event_independent_anomalies


class TestTheOtherSteps:
    def test_blocks_and_status(self, setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
        assert drv.main(["status", "--out", str(setup.out)]) == 0
        assert json.loads(capsys.readouterr().out)["fitted"] is False
        assert drv.main(setup.fit_args()) == 0
        assert drv.main(setup.scan_args(1)) == 0
        capsys.readouterr()
        assert drv.main(["blocks", "--out", str(setup.out)]) == 0
        assert "3 blocks, array indices 0-2" in capsys.readouterr().out
        assert drv.main(["status", "--out", str(setup.out)]) == 0
        status = json.loads(capsys.readouterr().out)
        assert (status["chunks_done"], status["chunks"], status["verdict"]) == (2, 5, False)


# ------------------------------------------------------------------------------------- job


def _job_code() -> str:
    lines = [
        ln
        for ln in _JOB.read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("#")
    ]
    return "\n".join(lines)


class TestTheJob:
    def test_an_unpinned_job_runs_nothing(self, tmp_path: Path) -> None:
        """``PRECOMMIT_SHA`` is set by editing the file at R; until then the job exits 3 before it
        reads the clone or starts the interpreter. Oracle: a stand-in interpreter that records any
        call, which the job's first use of it, its log header, would make."""
        venv = tmp_path / "venv" / "bin"
        venv.mkdir(parents=True)
        marker = tmp_path / "python_ran"
        (venv / "python").write_text(f"#!/bin/sh\ntouch {marker}\n")
        (venv / "python").chmod(0o755)
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "REPO": str(tmp_path / "repo"),
            "OUTDIR": str(tmp_path / "out"),
            "ARCHIVE": str(tmp_path / "archive"),
            "CALENDAR": str(tmp_path / "calendar.json"),
            "STEP": "fit",
            "CAL_VENV": str(tmp_path / "venv"),
        }
        (tmp_path / "repo").mkdir()
        done = subprocess.run(
            ["bash", str(_JOB)], env=env, capture_output=True, text=True, check=False, timeout=60
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The post-lock jobs' pattern (``scripts/hpc/phase3/study1_phase3_run.pbs``, and the
        calibration jobs' gate, ``tests/audit/test_calibration_guards.py``)."""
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
        assert "SCRIPT=scripts/study1_phase4_run.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")
        assert "--real" in code and "--synthetic-stand-in" not in code
