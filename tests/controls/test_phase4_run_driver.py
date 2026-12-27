"""The §6.6 run's steps, command line and job file, the post-lock reading, and the main-set clone's
run that comes before it, on a substituted scan.

The scan is substituted at its two seams, the holdout fit (``gcpsig.anomaly.scan``'s, which the run
calls through the module) and the per-chunk scan (``phase4_scan_run._scan_one``), so these tests
reach every step's guards in seconds; ``tests/controls/test_phase4_run.py`` runs the real scan. A
guard is shown to fire by **where** the step stopped: the fit, the chunks' scan, or the composition's
first read of a score is replaced by a stub that raises :class:`_ReachedError`, so a refusal is a
``SystemExit`` before it and a deleted guard lets the stub raise (``docs/testing_instructions.md``
§2.5 and §2.6). Each refusal has a mirror that reaches the stub.

The main-set clone (§6.8 item 5 (a-iv), the Lock-in clause) is built for real through the driver's
``clone`` step, from raw days written in GCP's format (``tests/controls/gcp_days.py``): cloned by
``gcpsig.controls.pseudorandom_clone`` and cleaned by ``gcpsig.acquisition.clean_archive``. Its
substituted scan draws other scores than the real run's (seeded by whether the archive is labelled a
clone), so a test can tell which field a number was read on. The real run's archive is Phase 1's
primary cleaning of the same raw days, made by Phase 1's own fetch and cleaning after the clone
(``Setup.cleaned``), since a real fit reads its record.

Oracles: the pre-registration's text for the order ("The real scan's result is read after it", the
Lock-in clause) and for what the clone's verdict carries (§6.8 item 5 (a-iv): "Its single-replicate
statistic is read against the single-replicate band, 18.42"; (c): diurnality "measured on [...] the
main-set clone's scan"), quoted where a test turns on it; the files on disk, hashed here, for the
clone's label; and (a-iv)'s own functions (``cross_day_structure``, ``diurnality_from_field``) applied
here to the field formed from the clone run's chunks, for the numbers its verdict carries. That last
is self-consistency (§3): it shows the clone run measures (a-iv)'s statistics on its own field, and
leaves the statistics to their own tests.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

import gcpsig.anomaly.scan as scan_module
from gcpsig.acquisition import clean_archive, failure_disclosed, phase1_run
from gcpsig.acquisition.failure_disclosed import release_beside
from gcpsig.acquisition.phase1_run import CLEAN_RECORD, RELEASED_CLEANING_KEYS
from gcpsig.anomaly.enrichment import EventWindow, build_aggregate_score_field, cross_day_structure
from gcpsig.anomaly.scan import STRIDE_SECONDS, HoldoutFit, ScanResult, build_window_starts
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls import phase4_run as run
from gcpsig.controls import phase4_scan_run as scan_run
from gcpsig.controls.phase4_run import (
    CLONE_CONTROL_ID,
    CLONE_VERDICT_FILE,
    FIT_PICKLE,
    MAIN_SET_CLONE_REPLICATE,
    RUN_REPLICATE,
    SENSITIVITY_ARMS,
    VERDICT_FILE,
    clone_verdict_failures,
    compose_clone_run,
    compose_run,
    main_set_grid,
    phase4_verdict_failures,
    plan_from_record,
    read_clone_verdict,
    read_phase4_verdict,
    run_dir,
    whole_weeks,
)
from gcpsig.controls.phase4_scan_run import (
    FIT_RECORD,
    ScanChunk,
    chunk_record_path,
    load_replicate_field,
)
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME
from gcpsig.controls.runners import phase4_anomaly_scan as runner
from gcpsig.controls.runners import phase4_enrichment_control as control
from gcpsig.controls.runners._verdict import REQUIRED_VERDICT_FIELDS
from gcpsig.controls.runners.aggregator import PHASE4_ANOMALY_SCAN_CONTROL_ID, aggregate_verdicts
from gcpsig.controls.runners.phase4_anomaly_scan import CONTROL_ID, compose_phase4_anomaly_scan
from gcpsig.controls.runners.phase4_enrichment_control import diurnality_from_field, events_digest
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import (
    BROKEN_RELEASES,
    break_release,
    clean_whole_span,
    write_phase1_verdict,
    write_release,
)
from tests.controls.gcp_days import write_gcp_day

# The gate is read on the pre-registration with no R recorded, whatever its header says today
# (``tests/conftest.py``, ``gate_before_r``): the verdicts here are made up, and tied to no commit.
pytestmark = pytest.mark.usefixtures("gate_before_r")

UTC = timezone.utc
FIRST = date(2000, 9, 15)
DAYS = 9
LAST = FIRST + timedelta(days=DAYS - 1)
HEAD = "c0ffee" * 6 + "abcd"
_ROOT = Path(__file__).parents[2]
_DRIVER = _ROOT / "scripts" / "study1_phase4_run.py"
_JOB = _ROOT / "scripts" / "hpc" / "phase4" / "study1_phase4_run.pbs"
#: The clone step's variables: the build it makes, and the unfinished one it is compared with.
CLONE_STEP = {
    "STEP": "clone",
    "KIND": "clone",
    "RAW": "/r",
    "CLONE_RAW": "/cr",
    "EARLIER_RAW": "/er",
    "EARLIER_FILES": "7",
}
#: The raw days' eggs and seconds: under the substituted scan the clone's archive is read for its
#: label alone, so two minutes a day keep the clone and its cleaning fast.
EGGS = (1, 2, 3)
RAW_SECONDS = 120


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


def _write_raw(directory: Path) -> Path:
    """The fixture span's raw days: three eggs, two minutes each, Binomial(200, ½) values."""
    rng = np.random.default_rng(5)
    for k in range(DAYS):
        values = rng.binomial(200, 0.5, size=(RAW_SECONDS, len(EGGS))).astype(float)
        write_gcp_day(directory, FIRST + timedelta(days=k), range(RAW_SECONDS), values, EGGS)
    return directory


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _ReachedError(Exception):
    """Raised by a stub: the step got past every check before it."""


@dataclass
class Setup:
    archive: Path
    calendar: Path
    out: Path
    raw: Path
    clone_raw: Path
    clone_archive: Path
    clone_out: Path
    fits: list[int]
    #: A Phase-1 verdict that releases a real run at ``HEAD`` (the Phase-1 hold).
    phase1_verdict: Path

    def built(self) -> Setup:
        """Build the main-set clone's archive, which a real fit waits for (the Lock-in clause; the
        owner's decision, 2026-11-28), then Phase 1's primary cleaning of the span, which a real fit
        reads (:meth:`cleaned`). A real-fit test starts from it, so that only the guard it names can
        refuse its input (``docs/testing_instructions.md`` §2.6)."""
        assert drv.main(self.clone_args()) == 0
        return self.cleaned()

    def cleaned(self) -> Setup:
        """Clean the fixture's raw days into ``archive`` as Phase 1 cleans the whole span for the
        primary analysis, by Phase 1's own fetch and cleaning, after the main-set clone and at its
        commit (:func:`tests.acquisition.phase1_days.clean_whole_span`): the archive a real fit
        reads, its record Phase 1's. Once; the clone must be built. The Phase-1 verdict then names
        that cleaning (:meth:`name_the_cleaning`), as Phase 1's reproduction, which runs after the
        cleaning, names the cleaning it read."""
        if not (self.archive / CLEAN_RECORD).exists():
            label = json.loads((self.clone_archive / CLONE_MARKER_NAME).read_text())
            clean_whole_span(
                self.raw,
                self.archive,
                first=FIRST,
                last=LAST,
                clone_archive=self.clone_archive,
                git_head=label["git_head"],
            )
            self.name_the_cleaning(self.archive)
        return self

    def name_the_cleaning(self, archive: Path, *, arm: str = "primary") -> None:
        """Have the Phase-1 verdict name ``archive``'s clean record by sha256 for ``arm``
        (``clean_record_sha256``, or ``error_list_clean_record_sha256`` for §8's error-list arm:
        :data:`gcpsig.acquisition.phase1_run.RELEASED_CLEANING_KEYS`, the inputs
        :func:`gcpsig.acquisition.phase1_run.reproduce` writes), editing the verdict in place, so
        its commit and whatever else a test wrote there stay; the release beside it is written again
        on the verdict as it then stands."""
        sha = _sha256(archive / CLEAN_RECORD)
        key = RELEASED_CLEANING_KEYS[arm]
        _edit(self.phase1_verdict, lambda d: d["result"]["inputs"].update({key: sha}))
        write_release(self.phase1_verdict)

    def clone_args(self, *, archive: Path | None = None) -> list[str]:
        where = self.clone_archive if archive is None else archive
        return [
            "clone",
            "--raw",
            str(self.raw),
            "--clone",
            str(self.clone_raw),
            "--archive",
            str(where),
        ]

    def fit_args(
        self,
        *extra: str,
        kind: str = "--real",
        archive: Path | None = None,
        out: Path | None = None,
        clone_archive: Path | None = None,
        with_clone_archive: bool = True,
        with_phase1_verdict: bool = True,
    ) -> list[str]:
        waits = kind == "--real" and with_clone_archive
        held = kind == "--real" and with_phase1_verdict
        where = self.clone_archive if clone_archive is None else clone_archive
        return [
            "fit",
            "--archive",
            str(self.archive if archive is None else archive),
            "--calendar",
            str(self.calendar),
            "--out",
            str(self.out if out is None else out),
            kind,
            "--first",
            FIRST.isoformat(),
            "--last",
            LAST.isoformat(),
            "--chunk-days",
            "2",
            "--per-block",
            "2",
            *(["--clone-archive", str(where)] if waits else []),
            *(["--phase1-verdict", str(self.phase1_verdict)] if held else []),
            *extra,
        ]

    def clone_fit_args(self, *, archive: Path | None = None) -> list[str]:
        where = self.clone_archive if archive is None else archive
        return self.fit_args(kind="--pseudorandom-clone", archive=where, out=self.clone_out)

    def scan_args(
        self, index: int, *, archive: Path | None = None, out: Path | None = None
    ) -> list[str]:
        where = self.archive if archive is None else archive
        return [
            "scan",
            "--index",
            str(index),
            "--archive",
            str(where),
            "--out",
            str(self.out if out is None else out),
        ]

    def clone_scan_args(self, index: int) -> list[str]:
        return self.scan_args(index, archive=self.clone_archive, out=self.clone_out)

    def compose_args(
        self,
        calendar: Path | None = None,
        *,
        out: Path | None = None,
        clone_run: Path | None = None,
    ) -> list[str]:
        cal = self.calendar if calendar is None else calendar
        args = ["compose", "--calendar", str(cal), "--out", str(self.out if out is None else out)]
        return args if clone_run is None else [*args, "--clone-run", str(clone_run)]

    def real_compose_args(self) -> list[str]:
        return self.compose_args(clone_run=self.clone_out)


def _fake_fit(
    archive_dir: Path, start_date: datetime, end_date: datetime, **kwargs: Any
) -> HoldoutFit:
    """Every tenth window held out, of which :data:`HOLDOUT_UNSCORED` unscored; a scorer that is
    only its ``k``."""
    starts = build_window_starts(start_date, end_date)
    holdout = tuple(starts[::10])
    skipped, partial = HOLDOUT_UNSCORED
    return HoldoutFit(
        scorer=SimpleNamespace(k=kwargs["k_neighbors"]),  # type: ignore[arg-type]
        holdout_window_starts=holdout,
        cache_hit=False,
        cache_key="0" * 16,
        cache_file=Path(kwargs["holdout_cache_dir"]) / "holdout.json",
        n_holdout_signatures_fit=len(holdout) - skipped - partial,
        n_holdout_skipped_windows=skipped,
        n_holdout_partial_windows=partial,
    )


#: The substituted fit's holdout windows with no feature and partial: (2, 1), each kind its own, so
#: the run's two unscored counts over the whole grid are the five chunks' one each and these, (7, 6)
#: (review round 13, K2).
HOLDOUT_UNSCORED = (2, 1)
#: The run's two unscored counts over the whole grid (no feature, partial): one each in five chunks,
#: and the holdout's.
WHOLE_GRID_UNSCORED = (5 + HOLDOUT_UNSCORED[0], 5 + HOLDOUT_UNSCORED[1])


def _fake_scan(chunk: ScanChunk) -> ScanResult:
    """The chunk's windows not held out, iid normal, none over §4.2's bar; its first two count as
    unscored, one of each.

    The final chunk stops where the whole scan does: its last two positions overrun the span. The
    scores are seeded by the chunk and by whether the archive is labelled a clone, so the clone's
    run and the real run read different fields.
    """
    fit, grid = scan_run._CONTEXT["fit"], scan_run._CONTEXT["grid"]
    clone = (Path(scan_run._CONTEXT["archive"]) / CLONE_MARKER_NAME).exists()
    until = min(chunk.end, grid.end - timedelta(seconds=900 - STRIDE_SECONDS))
    held = set(fit.holdout_window_starts)
    starts = [
        t
        for t in pd.date_range(chunk.start, until, freq="300s", inclusive="left")
        if t.to_pydatetime() not in held
    ]
    rng = np.random.default_rng([chunk.index, int(clone)])
    frame = pd.DataFrame(
        {
            "window_start": starts[2:],
            "score": rng.standard_normal(len(starts) - 2),
            # §4.2's bar, as the scan carries it (amendment 2026-12-08, twenty-seventh entry); no
            # window over it here.
            "over_null_bar": np.zeros(len(starts) - 2, dtype=bool),
        }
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
    yield Setup(
        archive=archive,
        calendar=calendar,
        out=tmp_path / "out",
        raw=_write_raw(tmp_path / "raw"),
        clone_raw=tmp_path / "clone_raw",
        clone_archive=tmp_path / "clone_archive",
        clone_out=tmp_path / "clone_out",
        fits=fits,
        phase1_verdict=write_phase1_verdict(tmp_path / "phase1" / "phase1_reproduction.json", HEAD),
    )


def _stop_at_the_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(scan_module, "fit_holdout_scorer", reached)


def _stop_at_the_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(run, "scan_and_save_chunks", reached)


def _stop_at_the_first_score(monkeypatch: pytest.MonkeyPatch) -> None:
    """The composition's first read of a score: the field formed from the chunk files."""

    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(run, "load_replicate_field", reached)


def _run_clone(s: Setup) -> dict[str, Any]:
    """The main-set clone's run through the driver: clone, fit, scan, compose; its verdict. Phase
    1's primary cleaning of the span follows the clone's build, as the whole span's cleaning waits
    for it (:meth:`Setup.cleaned`)."""
    assert drv.main(s.clone_args()) == 0
    s.cleaned()
    assert drv.main(s.clone_fit_args()) == 0
    for index in range(3):
        assert drv.main(s.clone_scan_args(index)) == 0
    assert drv.main(s.compose_args(out=s.clone_out)) == 0
    envelope: dict[str, Any] = json.loads((s.clone_out / CLONE_VERDICT_FILE).read_text())
    return envelope


def _run_all(s: Setup, *, kind: str = "--real") -> None:
    """A run through the driver; a real one after the main-set clone's."""
    if kind == "--real":
        _run_clone(s)
    assert drv.main(s.fit_args(kind=kind)) == 0
    for index in range(3):
        assert drv.main(s.scan_args(index)) == 0
    assert drv.main(s.compose_args(clone_run=s.clone_out if kind == "--real" else None)) == 0


def _edit(path: Path, change: Callable[[dict[str, Any]], Any]) -> None:
    doc = json.loads(path.read_text())
    change(doc)
    path.write_text(json.dumps(doc))


# ------------------------------------------------------------------------------- the clone step


class TestTheCloneStep:
    """``clone``: §6.8 item 5 (a-iv)'s "one pseudorandom clone of the main set, built as §6.8.1's
    from the main set's files", cleaned as the archive is, and labelled."""

    def test_the_clone_is_built_cleaned_and_labelled(self, setup: Setup) -> None:
        """Oracle: the files on disk, hashed here. The raw clone carries the clone's own label; the
        cleaned clone carries one naming the one main-set clone, the commit, the raw label's sha256
        and every parquet file beside it."""
        assert drv.main(setup.clone_args()) == 0
        raw_label = json.loads((setup.clone_raw / CLONE_MARKER_NAME).read_text())
        assert (raw_label["replicate"], raw_label["seed"]) == (MAIN_SET_CLONE_REPLICATE, RNG_SEED)
        assert (raw_label["first_day"], raw_label["last_day"]) == (
            FIRST.isoformat(),
            LAST.isoformat(),
        )
        label = json.loads((setup.clone_archive / CLONE_MARKER_NAME).read_text())
        parquet = sorted(setup.clone_archive.glob("*.parquet"))
        assert [p.name for p in parquet] == ["2000.parquet"]
        assert label["parquet_sha256"] == {p.name: _sha256(p) for p in parquet}
        assert label["clone_label_sha256"] == _sha256(setup.clone_raw / CLONE_MARKER_NAME)
        assert label["complete"] is True and label["git_head"] == HEAD
        assert (label["seed"], label["stream"], label["replicate"]) == (
            RNG_SEED,
            "pseudorandom_clone",
            0,
        )
        assert (label["first_day"], label["last_day"]) == (FIRST.isoformat(), LAST.isoformat())
        assert (label["n_files"], label["n_values"]) == (DAYS, DAYS * RAW_SECONDS * len(EGGS))
        assert (label["mean"], label["chi2"]) == (raw_label["mean"], raw_label["chi2"])

    def test_the_archive_is_the_clones_cleaning_not_the_sources(
        self, setup: Setup, tmp_path: Path
    ) -> None:
        """§6.8.1's construction: "each egg, second and missing sample in place, and each trial
        value replaced". The source cleaned the same way has the clone's rows and other values."""
        assert drv.main(setup.clone_args()) == 0
        clean_archive(setup.raw, tmp_path / "source")
        source = pq.read_table(tmp_path / "source" / "2000.parquet").to_pandas()
        clone = pq.read_table(setup.clone_archive / "2000.parquet").to_pandas()
        assert clone["timestamp"].equals(source["timestamp"])
        assert clone["egg_id"].equals(source["egg_id"])
        assert clone["trial_sum"].isna().equals(source["trial_sum"].isna())
        assert (clone["trial_sum"] != source["trial_sum"]).mean() > 0.9

    def test_only_the_main_sets_days_are_cloned(self, setup: Setup) -> None:
        """A raw day outside the main set (the fixture's span) is not read into the clone."""
        write_gcp_day(setup.raw, LAST + timedelta(days=1), range(10), np.full((10, 3), 100.0), EGGS)
        write_gcp_day(setup.raw, FIRST - timedelta(days=1), range(10), np.full((10, 3), 99.0), EGGS)
        assert drv.main(setup.clone_args()) == 0
        names = sorted(p.name for p in setup.clone_raw.glob("basketdata-*"))
        assert names == [f"basketdata-{FIRST + timedelta(days=k)}.csv" for k in range(DAYS)]
        label = json.loads((setup.clone_archive / CLONE_MARKER_NAME).read_text())
        assert label["n_files"] == DAYS

    def test_an_archive_directory_holding_anything_is_refused(self, setup: Setup) -> None:
        """Nothing is cloned: the refusal comes before the main set's files are read. Mirror: an
        empty directory that exists is taken."""
        setup.clone_archive.mkdir()
        (setup.clone_archive / "2000.parquet").write_bytes(b"x")
        with pytest.raises(SystemExit):
            drv.main(setup.clone_args())
        assert not setup.clone_raw.exists()
        (setup.clone_archive / "2000.parquet").unlink()
        assert drv.main(setup.clone_args()) == 0

    def test_the_clone_and_its_cleaning_cannot_be_one_directory(self, setup: Setup) -> None:
        """The cleaned label would replace the clone's own. Nothing is written."""
        with pytest.raises(SystemExit):
            drv.main(setup.clone_args(archive=setup.clone_raw))
        assert not setup.clone_raw.exists()

    def test_an_interrupted_cleaning_leaves_a_label_saying_incomplete(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The label lands before the cleaning writes a file: a cleaning killed after its first
        file leaves parquet under a label that says ``"complete": false``, which the real run's fit
        refuses as a clone and the clone run's fit refuses as unbuilt."""

        def killed(raw: Path, out: Path, **kwargs: Any) -> None:
            (Path(out) / "2000.parquet").write_bytes(b"partial")
            raise RuntimeError("killed")

        monkeypatch.setattr(run, "clean_archive", killed)
        with pytest.raises(SystemExit):
            drv.main(setup.clone_args())
        label = json.loads((setup.clone_archive / CLONE_MARKER_NAME).read_text())
        assert label["complete"] is False and (setup.clone_archive / "2000.parquet").exists()
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args(archive=setup.clone_archive))
        with pytest.raises(SystemExit):
            drv.main(setup.clone_fit_args())

    def test_code_that_moved_during_the_clone_leaves_it_incomplete(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        with pytest.raises(SystemExit):
            drv.main(setup.clone_args())
        label = json.loads((setup.clone_archive / CLONE_MARKER_NAME).read_text())
        assert label["complete"] is False and label["parquet_sha256"] == {}


# ------------------------------------------------------------------------------------- fit


class TestTheFitStep:
    def test_a_real_run_on_the_main_set_and_the_calendar_reaches_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        setup.built()
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.fit_args())

    @pytest.mark.parametrize("kind", ["--real", "--pseudorandom-clone"])
    @pytest.mark.parametrize(
        ("first", "last"),
        [
            (FIRST + timedelta(days=1), LAST),
            (FIRST, LAST - timedelta(days=1)),
            (FIRST - timedelta(days=1), LAST),
        ],
        ids=["a_day_late", "a_day_short", "a_day_early"],
    )
    def test_a_run_off_the_main_set_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, first: date, last: date, kind: str
    ) -> None:
        """The clone's run reads the main set as a real run does (its mirror reaches the fit in
        ``TestTheFitReadsTheArchivesKind``)."""
        assert drv.main(setup.clone_args()) == 0
        _stop_at_the_fit(monkeypatch)
        args = setup.fit_args() if kind == "--real" else setup.clone_fit_args()
        args[args.index("--first") + 1] = first.isoformat()
        args[args.index("--last") + 1] = last.isoformat()
        with pytest.raises(SystemExit):
            drv.main(args)

    def test_a_real_run_with_other_rejected_events_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The calendar file passes its loader (its bytes are pinned): only the runner's input
        check, called by the fit step, reads the rejected events against their registration."""
        setup.built()
        _stop_at_the_fit(monkeypatch)
        monkeypatch.setattr(runner, "PHASE4_REJECTED_SHA256", events_digest(()))
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())

    @pytest.mark.parametrize("kind", ["--real", "--pseudorandom-clone"])
    def test_a_run_on_a_calendar_file_that_is_not_pinned_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, kind: str
    ) -> None:
        assert drv.main(setup.clone_args()) == 0
        _stop_at_the_fit(monkeypatch)
        other = write_calendar(tmp_path / "other.json", EVENTS, REJECTED[:0])
        args = setup.fit_args() if kind == "--real" else setup.clone_fit_args()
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
        "kinds",
        [
            (),
            ("--real", "--synthetic-stand-in"),
            ("--real", "--pseudorandom-clone"),
            ("--pseudorandom-clone", "--synthetic-stand-in"),
        ],
        ids=["neither", "real_and_dry", "real_and_clone", "clone_and_dry"],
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
        setup.built()

        def dirty(_driver: Path) -> str:
            raise RuntimeError("dirty")

        _stop_at_the_fit(monkeypatch)
        monkeypatch.setattr(drv, "start_state", dirty)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())

    def test_a_fit_is_written_once(self, setup: Setup) -> None:
        setup.built()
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
        setup.built()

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
        assert doc["clone_label"] is None and doc["plan"]["pseudorandom_clone"] is False


#: One change each to the cleaned clone's label, every one a single check of ``read_clone_label``.
_LABEL_CHANGES: dict[str, Callable[[dict[str, Any]], Any]] = {
    "incomplete": lambda d: d.update(complete=False),
    "another_commit": lambda d: d.update(git_head="d" * 40),
    "another_seed": lambda d: d.update(seed=d["seed"] + 1),
    "a_float_seed": lambda d: d.update(seed=float(d["seed"])),
    "another_replicate": lambda d: d.update(replicate=1),
    "another_stream": lambda d: d.update(stream="pseudorandom_clone_2"),
    "a_day_late": lambda d: d.update(first_day=(FIRST + timedelta(days=1)).isoformat()),
    "a_day_short": lambda d: d.update(last_day=(LAST - timedelta(days=1)).isoformat()),
    "a_digest_off": lambda d: d["parquet_sha256"].update({"2000.parquet": "0" * 64}),
    "no_parquet_listed": lambda d: d.update(parquet_sha256={}),
}


class TestTheRealFitWaitsForTheBuiltClone:
    """The Lock-in clause's first half, "The first read of the main set's files after K builds a
    pseudorandom clone", held at the real fit: it refuses before fitting unless the main-set clone's
    archive is built, at this commit (the owner's decision, 2026-11-28). Mirror: with the clone
    built, the real fit reaches the fit (``TestTheFitStep``)."""

    def test_no_clone_archive_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        setup.built()
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args(with_clone_archive=False))
        with pytest.raises(_ReachedError):
            drv.main(setup.fit_args())

    def test_a_clone_not_yet_built_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())
        assert setup.fits == []

    @pytest.mark.parametrize("name", ["incomplete", "another_commit", "a_digest_off"])
    def test_a_clone_archive_its_label_refuses_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        """The real fit reads the clone's archive as the clone run's fit does, at this commit."""
        setup.built()
        _edit(setup.clone_archive / CLONE_MARKER_NAME, _LABEL_CHANGES[name])
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args())

    @pytest.mark.parametrize("kind", ["--pseudorandom-clone", "--synthetic-stand-in"])
    def test_a_clone_or_dry_run_given_a_clone_archive_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, kind: str
    ) -> None:
        setup.built()
        _stop_at_the_fit(monkeypatch)
        archive = setup.clone_archive if kind == "--pseudorandom-clone" else setup.archive
        out = setup.clone_out if kind == "--pseudorandom-clone" else setup.out
        base = setup.fit_args(kind=kind, archive=archive, out=out)
        with pytest.raises(SystemExit):
            drv.main([*base, "--clone-archive", str(setup.clone_archive)])
        with pytest.raises(_ReachedError):
            drv.main(base)

    def test_the_record_names_the_clone_it_waited_for(self, setup: Setup) -> None:
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        doc = json.loads((run_dir(setup.out) / FIT_RECORD).read_text())
        assert doc["clone_archive_seen"] == {
            "archive": str(setup.clone_archive.resolve()),
            "label_sha256": _sha256(setup.clone_archive / CLONE_MARKER_NAME),
        }


#: The exit status the driver gives a step the Phase-1 hold refuses; every other refusal exits 1.
HOLD_REFUSED = 3


def _exit_code(args: list[str]) -> int:
    with pytest.raises(SystemExit) as stop:
        drv.main(args)
    return stop.value.code if isinstance(stop.value.code, int) else 1


class TestTheRealFitWaitsForPhase1:
    """``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold". The real fit, the real run's first
    read of the archive, refuses before it fits unless its Phase-1 verdict is at this commit, on an
    archive covering the main set, and the release beside it meets §11's three conditions (amendment
    2026-12-27, second entry). ``phase4_run`` calls the registered hold, and the driver stands the
    new one in for it, so these cases are also what shows that it does: under the registered hold a
    verdict whose check 2 passes would release without a release beside it, and one whose check 2
    fails would not release with one. Mirror: with the fixture's releasing verdict the
    real fit reaches the fit (``TestTheFitStep``). The hold's refusal exits 3 and the driver's other
    refusals 1, so a test reads which guard refused by type."""

    @pytest.mark.parametrize("reproduced", [True, False], ids=["check_2_passes", "check_2_fails"])
    def test_a_verdict_with_its_release_releases_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, reproduced: bool
    ) -> None:
        setup.built()
        write_phase1_verdict(setup.phase1_verdict, HEAD, reproduced=reproduced)
        setup.name_the_cleaning(setup.archive)
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.fit_args())

    @pytest.mark.parametrize(
        "verdict",
        ["none", "absent", "another_commit", "a_dry_runs_span", *BROKEN_RELEASES],
    )
    def test_a_verdict_that_does_not_release_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, verdict: str
    ) -> None:
        setup.built()
        _stop_at_the_fit(monkeypatch)
        where = tmp_path / "held" / "phase1_reproduction.json"
        if verdict == "none":
            args = setup.fit_args(with_phase1_verdict=False)
        else:
            if verdict in BROKEN_RELEASES:
                write_phase1_verdict(where, HEAD)
                break_release(where, verdict)
            elif verdict == "another_commit":
                write_phase1_verdict(where, "d" * 40)
            elif verdict == "a_dry_runs_span":
                write_phase1_verdict(where, HEAD, first_day=FIRST, last_day=LAST)
            args = [*setup.fit_args(with_phase1_verdict=False), "--phase1-verdict", str(where)]
        assert _exit_code(args) == HOLD_REFUSED
        assert setup.fits == []
        assert not (run_dir(setup.out) / FIT_RECORD).exists()

    def test_the_hold_comes_before_the_archive_is_touched(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Ordering as the discriminator (``docs/testing_instructions.md`` §2.6): on an archive
        that does not exist, the held run exits 3, before the archive is looked for; released, the
        same call reaches the archive and is refused there, exit 1."""
        setup.built()
        _stop_at_the_fit(monkeypatch)
        missing = tmp_path / "no_archive"
        assert _exit_code(setup.fit_args(archive=missing, with_phase1_verdict=False)) == 3
        assert _exit_code(setup.fit_args(archive=missing)) == 1

    @pytest.mark.parametrize("kind", ["--pseudorandom-clone", "--synthetic-stand-in"])
    def test_the_clone_and_a_dry_run_take_no_verdict(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, kind: str
    ) -> None:
        """The main-set clone's run does not wait: the protocol scans it before §11's check 2
        (amendment 2026-11-29, eighth entry); nor does a dry run. Given a verdict, either is refused
        as a misuse (exit 1, not the hold); without one, each reaches the fit."""
        setup.built()
        _stop_at_the_fit(monkeypatch)
        archive = setup.clone_archive if kind == "--pseudorandom-clone" else setup.archive
        out = setup.clone_out if kind == "--pseudorandom-clone" else setup.out
        base = setup.fit_args(kind=kind, archive=archive, out=out)
        assert "--phase1-verdict" not in base
        assert _exit_code([*base, "--phase1-verdict", str(setup.phase1_verdict)]) == 1
        with pytest.raises(_ReachedError):
            drv.main(base)

    def test_the_record_names_the_verdict_it_was_released_on(self, setup: Setup) -> None:
        """Oracle: the verdict file and its release, hashed here, and what the release says of check
        2's failure, which the run's record says too (§11)."""
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        doc = json.loads((run_dir(setup.out) / FIT_RECORD).read_text())
        beside = release_beside(setup.phase1_verdict)
        said = json.loads(beside.read_text())["result"]["failure_disclosed"]
        assert said["says"]
        assert doc["phase1_verdict_seen"] == {
            "verdict": str(setup.phase1_verdict.resolve()),
            "sha256": _sha256(setup.phase1_verdict),
            "git_commit": HEAD,
            "first_day": "1998-08-01",
            "last_day": "2015-12-31",
            "failure_disclosed": {"release_sha256": _sha256(beside), **said},
        }

    def test_the_clones_record_names_no_verdict(self, setup: Setup) -> None:
        assert drv.main(setup.clone_args()) == 0
        assert drv.main(setup.clone_fit_args()) == 0
        doc = json.loads((run_dir(setup.clone_out) / FIT_RECORD).read_text())
        assert doc["phase1_verdict_seen"] is None

    def test_the_library_holds_a_real_fit_given_no_verdict(self, setup: Setup) -> None:
        """``fit_run`` itself, not only the command line, holds the real fit."""
        setup.built()
        plan = run.Phase4RunPlan(grid=run.main_set_grid(), synthetic_stand_in=False)
        with pytest.raises(phase1_run.Phase1HoldError):
            run.fit_run(
                setup.archive,
                setup.out,
                plan,
                EVENTS,
                REJECTED,
                git_head=HEAD,
                clone_archive=setup.clone_archive,
            )
        assert setup.fits == []


def _tree(root: Path) -> list[str]:
    """Every file under ``root``, relative: what a step wrote there."""
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def _break_no_record(s: Setup, tmp: Path) -> Path:
    (s.archive / CLEAN_RECORD).unlink()
    return s.archive


def _break_the_error_list_arms_cleaning(s: Setup, tmp: Path) -> Path:
    """Phase 1's own cleaning of the span under §8's error-list arm's list: a genuine Phase-1
    cleaning, of the other arm."""
    return clean_whole_span(
        s.raw,
        tmp / "error_list_archive",
        first=FIRST,
        last=LAST,
        clone_archive=s.clone_archive,
        git_head=HEAD,
        arm="error_list",
    )


def _record_edit(change: Callable[[dict[str, Any]], Any]) -> Callable[[Setup, Path], Path]:
    def breaker(s: Setup, tmp: Path) -> Path:
        _edit(s.archive / CLEAN_RECORD, change)
        return s.archive

    return breaker


def _break_an_unlisted_parquet(s: Setup, tmp: Path) -> Path:
    shutil.copyfile(s.archive / "2000.parquet", s.archive / "2001.parquet")
    return s.archive


def _break_a_parquet_rewritten(s: Setup, tmp: Path) -> Path:
    listed = s.archive / "2000.parquet"
    listed.write_bytes(listed.read_bytes() + b"\0")
    return s.archive


#: One way each that the archive a real fit is given is not Phase 1's primary cleaning of the whole
#: span at this commit, by its record (``read_clean_record``).
_CLEANING_BREAKS: dict[str, Callable[[Setup, Path], Path]] = {
    "no_record": _break_no_record,
    "the_error_list_arms_cleaning": _break_the_error_list_arms_cleaning,
    "incomplete": _record_edit(lambda d: d.update(complete=False)),
    "the_tuning_sets": _record_edit(lambda d: d.update(span="tuning")),
    "another_arm_named": _record_edit(lambda d: d.update(arm="error_list")),
    "another_list": _record_edit(lambda d: d["rotten_egg_spec"].update(sha256="0" * 64)),
    "another_commit": _record_edit(lambda d: d.update(git_head="d" * 40)),
    "no_parquet_listed": _record_edit(lambda d: d.update(parquet_sha256={})),
    "an_unlisted_parquet": _break_an_unlisted_parquet,
    "a_parquet_rewritten": _break_a_parquet_rewritten,
}


class TestTheRealFitReadsPhase1sCleaning:
    """A real run reads the archive Phase 1 cleans for the primary analysis: the whole span under
    §4.2's list, at this commit, its parquet the parquet its record lists (the owner's decision of
    2026-12-06, ``docs/preregistration_design_notes.md``; read as Phase 1's reproduction reads its
    archive, ``read_clean_record``). §8's out-of-bound arm reads the primary's archive, so it reads a
    checked one.

    Oracle: Phase 1's own fetch and cleaning, run here on the fixture's raw days
    (:meth:`Setup.cleaned`), for the archive that passes; the record, hashed here, for what the fit
    records; and one change each to that archive for the refusals. A refusal is shown by where the
    fit stopped (before the substituted fit, exit 1, the hold's being 3) and by the run's directory,
    which holds nothing; its mirror, the archive Phase 1 wrote, reaches the fit."""

    def test_phase1s_primary_cleaning_reaches_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        setup.built()
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.fit_args())

    @pytest.mark.parametrize("name", sorted(_CLEANING_BREAKS))
    def test_an_archive_that_is_not_phase1s_primary_cleaning_is_refused_writing_nothing(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str
    ) -> None:
        """The verdict names each broken record (where there is one), so the record's reader is
        what refuses it, not the comparison with the verdict (``docs/testing_instructions.md``
        §2.6; that comparison has tests of its own, below)."""
        setup.built()
        archive = _CLEANING_BREAKS[name](setup, tmp_path)
        if (archive / CLEAN_RECORD).exists():
            setup.name_the_cleaning(archive)
        _stop_at_the_fit(monkeypatch)
        assert _exit_code(setup.fit_args(archive=archive)) == 1
        assert setup.fits == []
        assert _tree(setup.out) == []

    def test_the_library_refuses_it_too(self, setup: Setup) -> None:
        """``fit_run`` itself, not only the command line, reads the record."""
        setup.built()
        (setup.archive / CLEAN_RECORD).unlink()
        plan = run.Phase4RunPlan(grid=run.main_set_grid(), synthetic_stand_in=False)
        with pytest.raises(ValueError):
            run.fit_run(
                setup.archive,
                setup.out,
                plan,
                EVENTS,
                REJECTED,
                git_head=HEAD,
                clone_archive=setup.clone_archive,
                phase1_verdict=setup.phase1_verdict,
            )
        assert setup.fits == []

    @pytest.mark.parametrize("named", ["another_record", "no_record"])
    def test_a_verdict_that_names_another_cleaning_is_refused_writing_nothing(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, named: str
    ) -> None:
        """The archive is Phase 1's primary cleaning, valid by its record, and the verdict that
        releases the run names another cleaning's record: the fit would read a cleaning check 2 was
        not run on. Exit 1 (a refusal, not the hold's 3), nothing fitted, the run's directory empty.
        One that names none is held (3), since its release is on both cleanings. Mirror: ``test_phase1s_primary_cleaning_reaches_the_fit``, whose
        verdict names the archive's record. Oracle: the verdict's own ``clean_record_sha256``, the
        field Phase 1's ``reproduce`` writes."""
        setup.built()

        def rename(d: dict[str, Any]) -> None:
            inputs = d["result"]["inputs"]
            if named == "no_record":
                inputs.pop("clean_record_sha256")
            else:
                inputs["clean_record_sha256"] = hashlib.sha256(b"another cleaning").hexdigest()

        _edit(setup.phase1_verdict, rename)
        write_release(setup.phase1_verdict)
        _stop_at_the_fit(monkeypatch)
        assert _exit_code(setup.fit_args()) == (HOLD_REFUSED if named == "no_record" else 1)
        assert setup.fits == []
        assert _tree(setup.out) == []

    def test_a_verdict_replaced_after_the_hold_read_it_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The cleaning is read off the verdict the hold released the run on, by its bytes: a
        verdict replaced between the hold's read and the cleaning's, naming the same cleaning, is
        refused. The replacement is made by wrapping the hold the fit calls."""
        setup.built()
        real = failure_disclosed.require_disclosed_release

        def then_replaced(verdict: Path | None, *, git_head: str) -> dict[str, Any]:
            seen = real(verdict, git_head=git_head)
            assert verdict is not None
            _edit(Path(verdict), lambda d: d.update(notes="replaced after the hold read it"))
            return seen

        monkeypatch.setattr(failure_disclosed, "require_disclosed_release", then_replaced)
        _stop_at_the_fit(monkeypatch)
        assert _exit_code(setup.fit_args()) == 1
        assert setup.fits == []

    def test_the_library_refuses_a_verdict_naming_another_cleaning(self, setup: Setup) -> None:
        """``fit_run`` itself, not only the command line, compares the two."""
        setup.built()
        _edit(
            setup.phase1_verdict,
            lambda d: d["result"]["inputs"].update(clean_record_sha256="0" * 64),
        )
        plan = run.Phase4RunPlan(grid=run.main_set_grid(), synthetic_stand_in=False)
        with pytest.raises(ValueError):
            run.fit_run(
                setup.archive,
                setup.out,
                plan,
                EVENTS,
                REJECTED,
                git_head=HEAD,
                clone_archive=setup.clone_archive,
                phase1_verdict=setup.phase1_verdict,
            )
        assert setup.fits == []

    def test_the_record_names_the_cleaning_it_read(self, setup: Setup) -> None:
        """Oracle: the cleaning's record, hashed and read here."""
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        doc = json.loads((run_dir(setup.out) / FIT_RECORD).read_text())
        record = json.loads((setup.archive / CLEAN_RECORD).read_text())
        assert doc["phase1_cleaning_seen"] == {
            "record_sha256": _sha256(setup.archive / CLEAN_RECORD),
            "span": "archive",
            "arm": "primary",
            "git_head": HEAD,
            "first_day": FIRST.isoformat(),
            "last_day": LAST.isoformat(),
        }
        assert (record["span"], record["arm"], record["git_head"]) == ("archive", "primary", HEAD)

    @pytest.mark.parametrize("kind", ["--pseudorandom-clone", "--synthetic-stand-in"])
    def test_the_clone_and_a_dry_run_read_no_cleaning(self, setup: Setup, kind: str) -> None:
        """The clone's archive is the clone step's cleaning, labelled; a dry run's is synthetic.
        Neither carries Phase 1's record, and neither fit reads one."""
        assert drv.main(setup.clone_args()) == 0
        archive = setup.clone_archive if kind == "--pseudorandom-clone" else setup.archive
        out = setup.clone_out if kind == "--pseudorandom-clone" else setup.out
        assert not (archive / CLEAN_RECORD).exists()
        assert drv.main(setup.fit_args(kind=kind, archive=archive, out=out)) == 0
        doc = json.loads((run_dir(out) / FIT_RECORD).read_text())
        assert doc["phase1_cleaning_seen"] is None


class TestTheFitReadsTheArchivesKind:
    """A real run refuses the clone's archive; the clone's run refuses any other (the identity's
    first half: the clone directory's label, read at the fit)."""

    def test_the_clone_run_on_the_clones_archive_reaches_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert drv.main(setup.clone_args()) == 0
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.clone_fit_args())

    def test_the_clone_runs_record_carries_the_label_it_read(self, setup: Setup) -> None:
        assert drv.main(setup.clone_args()) == 0
        assert drv.main(setup.clone_fit_args()) == 0
        doc = json.loads((run_dir(setup.clone_out) / FIT_RECORD).read_text())
        label = doc["clone_label"]
        assert label["label_sha256"] == _sha256(setup.clone_archive / CLONE_MARKER_NAME)
        assert (label["seed"], label["replicate"], label["git_head"]) == (RNG_SEED, 0, HEAD)
        assert "parquet_sha256" not in label
        assert doc["plan"]["pseudorandom_clone"] is True
        assert doc["plan"]["synthetic_stand_in"] is False

    @pytest.mark.parametrize("where", ["cleaned", "raw"])
    def test_a_real_run_on_a_clone_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, where: str
    ) -> None:
        """The cleaned clone, or the raw clone's directory, which its own label marks."""
        assert drv.main(setup.clone_args()) == 0
        _stop_at_the_fit(monkeypatch)
        archive = setup.clone_archive if where == "cleaned" else setup.clone_raw
        with pytest.raises(SystemExit):
            drv.main(setup.fit_args(archive=archive))

    def test_a_dry_run_reads_a_labelled_archive(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert drv.main(setup.clone_args()) == 0
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.fit_args(kind="--synthetic-stand-in", archive=setup.clone_archive))

    def test_the_clone_run_on_an_unlabelled_archive_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The real archive (here the fixture's unlabelled directory) is not the clone's."""
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.clone_fit_args(archive=setup.archive))

    @pytest.mark.parametrize("name", sorted(_LABEL_CHANGES))
    def test_one_change_to_the_label_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        assert drv.main(setup.clone_args()) == 0
        _edit(setup.clone_archive / CLONE_MARKER_NAME, _LABEL_CHANGES[name])
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.clone_fit_args())

    @pytest.mark.parametrize(
        "change",
        ["an_unlisted_parquet", "a_listed_parquet_gone", "a_parquet_rewritten"],
    )
    def test_parquet_that_is_not_the_labels_is_refused_before_the_fit(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, change: str
    ) -> None:
        """A label beside other parquet than the cleaning wrote, the real archive's among them."""
        assert drv.main(setup.clone_args()) == 0
        listed = setup.clone_archive / "2000.parquet"
        if change == "an_unlisted_parquet":
            shutil.copyfile(listed, setup.clone_archive / "2001.parquet")
        elif change == "a_listed_parquet_gone":
            listed.unlink()
        else:
            listed.write_bytes(listed.read_bytes() + b"\0")
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.clone_fit_args())

    @pytest.mark.parametrize("content", [b"{not json", b"[]"], ids=["not_json", "a_list"])
    def test_a_label_that_is_not_an_object_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, content: bytes
    ) -> None:
        assert drv.main(setup.clone_args()) == 0
        (setup.clone_archive / CLONE_MARKER_NAME).write_bytes(content)
        _stop_at_the_fit(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(setup.clone_fit_args())

    def test_a_fit_record_naming_two_kinds_is_refused(self, setup: Setup) -> None:
        """The plan's own check, on the path the scan step takes (``plan_from_record``). Mirror:
        the record unedited scans (``TestTheScanStep``)."""
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        _edit(run_dir(setup.out) / FIT_RECORD, lambda d: d["plan"].update(pseudorandom_clone=True))
        _edit(run_dir(setup.out) / FIT_RECORD, lambda d: d["plan"].update(synthetic_stand_in=True))
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(0))


# ------------------------------------------------------------------------------------ scan


class TestTheScanStep:
    def test_the_fitted_archive_reaches_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(setup.scan_args(0))

    def test_another_archive_is_refused_before_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        other = tmp_path / "other"
        other.mkdir()
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(0, archive=other))

    def test_another_commit_is_refused_before_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        _stop_at_the_scan(monkeypatch)
        monkeypatch.setattr(drv, "start_state", lambda _driver: "d" * 40)
        with pytest.raises(SystemExit):
            drv.main(setup.scan_args(0))

    @pytest.mark.parametrize("change", ["rewritten", "gone_and_unnamed"])
    def test_an_archive_cleaned_again_since_the_fit_is_refused_before_the_scan(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, change: str
    ) -> None:
        """The scan holds the archive to the fit's by its clean record, not by its path alone.
        ``rewritten``: the record written again with the same fields in another layout, a record
        Phase 1's reader still passes, under the same path; ``gone_and_unnamed``: no record, and a
        fit record naming none. Exit 1, no chunk scanned. Mirror:
        ``test_the_fitted_archive_reaches_the_scan``. Oracle: the record's bytes, hashed."""
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        record = setup.archive / CLEAN_RECORD
        if change == "rewritten":
            _edit(record, lambda d: None)
            assert phase1_run.read_clean_record(setup.archive, span="archive", git_head=HEAD)
        else:
            record.unlink()
            _edit(run_dir(setup.out) / FIT_RECORD, lambda d: d.update(phase1_cleaning_seen=None))
        _stop_at_the_scan(monkeypatch)
        assert _exit_code(setup.scan_args(0)) == 1
        assert not list(run_dir(setup.out).glob("chunk_*"))

    @pytest.mark.parametrize("index", [-1, 3])
    def test_a_block_outside_the_plan_is_refused(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch, index: int
    ) -> None:
        """Nine days in two-day chunks are five chunks, three blocks of two."""
        setup.built()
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
        setup.built()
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
        assert echo["pseudorandom_clone"] is False
        # One each in five chunks and the holdout's, which the fit counted (review round 13, K2).
        assert (echo["n_skipped"], echo["n_partial"]) == WHOLE_GRID_UNSCORED == (7, 6)
        assert (echo["n_holdout_skipped"], echo["n_holdout_partial"]) == HOLDOUT_UNSCORED
        assert echo["calendar_sha256"] == events_digest(EVENTS)
        assert echo["archive_dir"] == str(setup.archive.resolve())
        written = (setup.out / VERDICT_FILE).read_bytes()
        with pytest.raises(SystemExit):
            drv.main(setup.real_compose_args())
        assert (setup.out / VERDICT_FILE).read_bytes() == written

    def test_a_real_verdict_names_the_phase1_verdict_it_was_released_on(self, setup: Setup) -> None:
        """2026-12-06 (agent 14's item 3, option a): the real run's verdict names the Phase-1
        verdict its fit was released on, beside the envelope's fields, in the form Phases 3 and 5
        record theirs (the hold's record: path, sha256, commit, span). Oracle: the Phase-1 verdict
        file the fit was given, hashed here, and the commit the run ran at. Mirror: the main-set
        clone's verdict, which the hold does not release, names none, and the result block is the
        runner's shape either way."""
        _run_all(setup)
        verdict = json.loads((setup.out / VERDICT_FILE).read_text())
        named = verdict["phase1_verdict"]
        assert named["sha256"] == _sha256(setup.phase1_verdict)
        assert named["git_commit"] == HEAD == verdict["git_commit"]
        assert Path(named["verdict"]).resolve() == setup.phase1_verdict.resolve()
        fit = json.loads((run_dir(setup.out) / FIT_RECORD).read_text())
        assert named == fit["phase1_verdict_seen"]
        assert "phase1_verdict" not in verdict["result"]
        clone = json.loads((setup.clone_out / CLONE_VERDICT_FILE).read_text())
        assert "phase1_verdict" not in clone

    def test_a_real_verdict_names_the_cleaning_its_fit_read(self, setup: Setup) -> None:
        """2026-12-06: beside the Phase-1 verdict, the real run's verdict names the cleaning its
        fit read, by arm, as Phases 3 and 5 record theirs: ``{"primary": ...}``, the fit record's
        reading. Oracle: the archive's clean record, hashed here, and the cleaning the Phase-1
        verdict names, read by hand. Mirror: the clone's verdict names none."""
        _run_all(setup)
        verdict = json.loads((setup.out / VERDICT_FILE).read_text())
        named = verdict["phase1_cleaning"]
        assert set(named) == {"primary"}
        assert named["primary"]["record_sha256"] == _sha256(setup.archive / CLEAN_RECORD)
        inputs = json.loads(setup.phase1_verdict.read_text())["result"]["inputs"]
        assert named["primary"]["record_sha256"] == inputs[RELEASED_CLEANING_KEYS["primary"]]
        assert named["primary"]["arm"] == "primary"
        fit = json.loads((run_dir(setup.out) / FIT_RECORD).read_text())
        assert named["primary"] == fit["phase1_cleaning_seen"]
        assert "phase1_cleaning" not in json.loads(
            (setup.clone_out / CLONE_VERDICT_FILE).read_text()
        )

    def test_a_dry_runs_verdict_is_the_envelope_alone(self, setup: Setup) -> None:
        """The hold releases only a real run, so a dry run's verdict names no Phase-1 verdict: its
        top level is the envelope's, as before 2026-12-06. Mirror: the test above."""
        assert drv.main(setup.fit_args(kind="--synthetic-stand-in")) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        assert drv.main(setup.compose_args()) == 0
        verdict = json.loads((setup.out / VERDICT_FILE).read_text())
        assert set(verdict) == REQUIRED_VERDICT_FIELDS | {"import_manifest"}

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda d: d.update(phase1_verdict_seen=None), id="none"),
            pytest.param(lambda d: d["phase1_verdict_seen"].update(sha256="0" * 63), id="no_sha"),
            pytest.param(
                lambda d: d["phase1_verdict_seen"].update(git_commit="d" * 40), id="another_commit"
            ),
            pytest.param(lambda d: d.update(phase1_cleaning_seen=None), id="no_cleaning"),
            pytest.param(
                lambda d: d["phase1_cleaning_seen"].update(record_sha256="0" * 63),
                id="cleaning_unhashed",
            ),
        ],
    )
    def test_a_fit_record_naming_no_release_writes_no_verdict(
        self, setup: Setup, change: Callable[[dict[str, Any]], Any]
    ) -> None:
        """The fit record's Phase-1 verdict is what the verdict names, so a record that names none,
        or one the reading would refuse, is refused before the one write the verdict gets: the
        read-back after writing would refuse it too, too late to compose again. Mirror: the
        unedited record composes (``test_a_real_run_composes_reads_and_writes_once``)."""
        _run_clone(setup)
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        _edit(run_dir(setup.out) / FIT_RECORD, change)
        with pytest.raises(SystemExit):
            drv.main(setup.real_compose_args())
        assert not (setup.out / VERDICT_FILE).exists()

    def test_a_fit_record_naming_no_phase1_verdict_is_a_value_error(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The refusal above, where it is the writer's: a fit record naming no Phase-1 verdict
        passes the composition (which reads the cleaning, not the verdict) and is refused by
        ``write_run_verdict`` with the ``ValueError`` its Raises section documents. The driver
        exits on any of its refusals alike, so the type is read where the driver calls the
        library, by a wrapper that records what the real function raised. Oracle:
        ``write_run_verdict``'s Raises section."""
        raised: list[type[BaseException]] = []
        write = drv.write_run_verdict

        def recorded(*args: Any, **kwargs: Any) -> Any:
            try:
                return write(*args, **kwargs)
            except BaseException as exc:
                raised.append(type(exc))
                raise

        monkeypatch.setattr(drv, "write_run_verdict", recorded)
        _run_clone(setup)
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        _edit(run_dir(setup.out) / FIT_RECORD, lambda d: d.update(phase1_verdict_seen=None))
        with pytest.raises(SystemExit):
            drv.main(setup.real_compose_args())
        assert raised == [ValueError]
        assert not (setup.out / VERDICT_FILE).exists()

    def test_a_real_verdict_that_does_not_read_exits_after_writing(
        self, setup: Setup, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The compose step reads a real verdict back as the post-lock assembly does. Here the
        reading's count of overrunning end positions is moved, which the composition and the clone's
        audit do not read, so the verdict is written and the reading refuses it."""
        _run_clone(setup)
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        monkeypatch.setattr(run, "END_POSITIONS", run.END_POSITIONS + 1)
        with pytest.raises(SystemExit):
            drv.main(setup.real_compose_args())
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
        _run_clone(setup)
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(drv, "unmoved", moved)
        with pytest.raises(SystemExit):
            drv.main(setup.real_compose_args())
        assert not (setup.out / VERDICT_FILE).exists()

    def test_an_incomplete_scan_is_refused(self, setup: Setup) -> None:
        _run_clone(setup)
        assert drv.main(setup.fit_args()) == 0
        assert drv.main(setup.scan_args(0)) == 0
        with pytest.raises(SystemExit):
            drv.main(setup.real_compose_args())
        assert not (setup.out / VERDICT_FILE).exists()

    def test_chunks_scanned_on_a_shorter_span_are_refused_before_the_field_is_formed(
        self, setup: Setup, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Review round 13, I1: the composition reads the span each chunk was scanned on from the
        chunk's own record, not from whether the span's first and last days hold a scored window,
        which the archive decides. Chunks truly scanned on a span a day shorter, by the scan step
        of a run fitted a day short, keep the plan's indices (ten days and nine in chunks of two
        are five chunks each), its commit and its archive, so only the span tells them apart; they
        are refused before the field is formed. Mirror: the plan's own scan reaches the field."""

        def reached(*args: Any, **kwargs: Any) -> Any:
            raise _ReachedError

        longer = ("--last", (LAST + timedelta(days=1)).isoformat())
        assert drv.main(setup.fit_args(*longer, kind="--synthetic-stand-in")) == 0
        short = tmp_path / "short"
        assert drv.main(setup.fit_args(kind="--synthetic-stand-in", out=short)) == 0
        for out in (setup.out, short):
            assert (
                len(plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text())).chunks())
                == 5
            )
        for index in range(3):
            assert drv.main(setup.scan_args(index, out=short)) == 0
        for path in run_dir(short).glob("chunk_*"):
            shutil.copyfile(path, run_dir(setup.out) / path.name)
        monkeypatch.setattr(scan_run, "replicate_field", reached)
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args())
        assert not (setup.out / VERDICT_FILE).exists()
        for path in run_dir(setup.out).glob("chunk_*"):
            path.unlink()
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        with pytest.raises(_ReachedError):
            drv.main(setup.compose_args())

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


# ------------------------------------------------------------------------- the clone's compose


@pytest.fixture
def clone_envelope(setup: Setup) -> dict[str, Any]:
    """The main-set clone's run through the driver; its verdict."""
    return _run_clone(setup)


def _clone_field(out: Path) -> Any:
    plan = plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text()))
    return load_replicate_field(out, RUN_REPLICATE, plan.grid, chunk_days=plan.chunk_days)


class TestTheClonesCompose:
    """The clone's verdict carries §6.8 item 5 (a-iv)'s "single-replicate statistic [...] read
    against the single-replicate band, 18.42" and (c)'s diurnality "measured on [...] the main-set
    clone's scan"."""

    def test_the_clone_run_writes_its_own_verdict(
        self, setup: Setup, clone_envelope: dict[str, Any]
    ) -> None:
        assert not (setup.clone_out / VERDICT_FILE).exists()
        assert clone_envelope["control_id"] == CLONE_CONTROL_ID
        assert clone_envelope["git_commit"] == HEAD
        result = clone_envelope["result"]
        scan, echo = result["scan"], result["scan"]["config_echo"]
        assert echo["pseudorandom_clone"] is True
        assert scan["synthetic_stand_in"] is False and echo["synthetic_stand_in"] is False
        assert echo["archive_dir"] == str(setup.clone_archive.resolve())
        record = json.loads((run_dir(setup.clone_out) / FIT_RECORD).read_text())
        assert result["clone_label"] == record["clone_label"]
        assert result["single_band"] == 18.42
        assert result["q_above_band"] is (scan["structure_q"] > 18.42)
        assert clone_verdict_failures(clone_envelope) == []

    def test_its_q_and_diurnality_are_its_own_fields(
        self, setup: Setup, clone_envelope: dict[str, Any]
    ) -> None:
        """(a-iv)'s statistics on the field formed here from the clone run's chunks; the real run's
        field, scored differently, gives other numbers, so the equality says which field was read."""
        _run_all_real_after(setup)
        clone_field, real_field = _clone_field(setup.clone_out), _clone_field(setup.out)
        result = clone_envelope["result"]
        assert result["scan"]["structure_q"] == cross_day_structure(clone_field)
        ours = diurnality_from_field(clone_field)
        assert result["diurnality"] == {
            "acf_at_period": ours.acf_at_period,
            "tod_amplitude": ours.tod_amplitude,
        }
        assert cross_day_structure(real_field) != cross_day_structure(clone_field)
        assert diurnality_from_field(real_field) != ours

    def test_q_is_read_against_the_single_band(
        self, setup: Setup, clone_envelope: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The band read is the single-replicate one, by name: moved just below and just above
        this run's Q, the reading follows it both ways."""
        q = clone_envelope["result"]["scan"]["structure_q"]
        for band, above in ((q - 2**-20, True), (q + 2**-20, False)):
            monkeypatch.setattr(run, "FIDELITY_SINGLE_BAND", band)
            result = compose_clone_run(setup.clone_out, EVENTS, REJECTED, git_head=HEAD)
            assert (result.single_band, result.q_above_band) == (band, above)

    def test_a_clone_run_is_composed_without_a_clone_run(self, setup: Setup) -> None:
        assert drv.main(setup.clone_args()) == 0
        assert drv.main(setup.clone_fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.clone_scan_args(index)) == 0
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args(out=setup.clone_out, clone_run=setup.clone_out))
        assert not (setup.clone_out / CLONE_VERDICT_FILE).exists()

    def test_a_clone_record_without_its_label_is_refused(self, setup: Setup) -> None:
        assert drv.main(setup.clone_args()) == 0
        assert drv.main(setup.clone_fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.clone_scan_args(index)) == 0
        _edit(run_dir(setup.clone_out) / FIT_RECORD, lambda d: d.update(clone_label=None))
        with pytest.raises(SystemExit):
            drv.main(setup.compose_args(out=setup.clone_out))
        assert not (setup.clone_out / CLONE_VERDICT_FILE).exists()
        # The guard's own type: without it the composition still fails, later, on ``dict(None)``,
        # a ``TypeError`` the driver also refuses (docs/testing_instructions.md §2.6).
        with pytest.raises(ValueError):
            compose_clone_run(setup.clone_out, EVENTS, REJECTED, git_head=HEAD)

    def test_compose_run_refuses_the_clones_run(
        self, setup: Setup, clone_envelope: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The library's entry: the clone's run is not composed as a real or dry one. Given a
        clone verdict the order check would admit (one of another archive), only this refusal
        stands before the first score (docs/testing_instructions.md §2.6)."""
        elsewhere = _mutated(clone_envelope, lambda d: _cecho(d).update(archive_dir="/elsewhere"))
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(ValueError):
            compose_run(setup.clone_out, EVENTS, REJECTED, git_head=HEAD, clone_verdict=elsewhere)

    def test_compose_clone_run_refuses_a_real_run(
        self, setup: Setup, clone_envelope: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A real run's record carries no clone label, which the label's own check refuses too; with
        the clone's label put in it, only the kind's refusal stands before the first score."""
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        label = clone_envelope["result"]["clone_label"]
        _edit(run_dir(setup.out) / FIT_RECORD, lambda d: d.update(clone_label=label))
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(ValueError):
            compose_clone_run(setup.out, EVENTS, REJECTED, git_head=HEAD)


def _run_all_real_after(s: Setup) -> None:
    """The real run, after the clone's run already made."""
    assert drv.main(s.fit_args()) == 0
    for index in range(3):
        assert drv.main(s.scan_args(index)) == 0
    assert drv.main(s.real_compose_args()) == 0


# ------------------------------------------------------------------------------- the order


@dataclass
class Scanned:
    """The clone's run complete, and the real run fitted and scanned in full, not composed."""

    setup: Setup
    clone: dict[str, Any]

    @property
    def out(self) -> Path:
        return self.setup.out

    def write_clone(self, envelope: dict[str, Any]) -> None:
        (self.setup.clone_out / CLONE_VERDICT_FILE).write_text(json.dumps(envelope))


@pytest.fixture
def scanned(setup: Setup) -> Scanned:
    clone = _run_clone(setup)
    assert drv.main(setup.fit_args()) == 0
    for index in range(3):
        assert drv.main(setup.scan_args(index)) == 0
    return Scanned(setup=setup, clone=clone)


def _mutated(envelope: dict[str, Any], change: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    doc = copy.deepcopy(envelope)
    change(doc)
    return doc


def _scan(d: dict[str, Any]) -> dict[str, Any]:
    scan: dict[str, Any] = d["result"]["scan"]
    return scan


def _cecho(d: dict[str, Any]) -> dict[str, Any]:
    echo: dict[str, Any] = d["result"]["scan"]["config_echo"]
    return echo


def _clabel(d: dict[str, Any]) -> dict[str, Any]:
    label: dict[str, Any] = d["result"]["clone_label"]
    return label


#: One change each to the clone's verdict, every one a single audit of ``clone_verdict_failures``:
#: the reading refuses each, and so does the real run's composition, before it reads a score.
_CLONE_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "the_real_runs_control": lambda d: d.update(control_id=CONTROL_ID),
    "no_commit": lambda d: d.update(git_commit="unknown"),
    "a_stand_in": lambda d: _scan(d).update(synthetic_stand_in=True),
    "a_stand_in_echo": lambda d: _cecho(d).update(synthetic_stand_in=True),
    "the_real_archives_echo": lambda d: _cecho(d).update(pseudorandom_clone=False),
    "no_clone_flag": lambda d: _cecho(d).pop("pseudorandom_clone"),
    "another_k": lambda d: _cecho(d).update(k_neighbors=15),
    "a_day_late": lambda d: _cecho(d).update(start_date="2000-09-16T00:00:00+00:00"),
    "another_calendar": lambda d: _cecho(d).update(calendar_sha256="0" * 64),
    "other_rejected_events": lambda d: _cecho(d).update(rejected_sha256="0" * 64),
    "no_label": lambda d: d["result"].update(clone_label=None),
    "another_seed": lambda d: _clabel(d).update(seed=_clabel(d)["seed"] + 1),
    "another_replicate": lambda d: _clabel(d).update(replicate=1),
    "another_stream": lambda d: _clabel(d).update(stream="pseudorandom_clone_2"),
    "a_tuning_span_clone": lambda d: _clabel(d).update(first_day="1998-08-01"),
    "a_label_a_day_short": lambda d: _clabel(d).update(
        last_day=(LAST - timedelta(days=1)).isoformat()
    ),
    "an_incomplete_label": lambda d: _clabel(d).update(complete=False),
    "no_label_sha256": lambda d: _clabel(d).pop("label_sha256"),
    "another_band": lambda d: d["result"].update(single_band=38.94),
    "an_int_band": lambda d: d["result"].update(single_band=18),
    "q_above_flipped": lambda d: d["result"].update(q_above_band=not d["result"]["q_above_band"]),
    "q_not_a_number": lambda d: _scan(d).update(structure_q="18.0"),
    "no_diurnality": lambda d: d["result"].update(diurnality=None),
    "acf_unread": lambda d: d["result"]["diurnality"].update(acf_at_period=None),
    "a_negative_count": lambda d: _cecho(d).update(n_partial=-1),
    "headline_p_unread": lambda d: _scan(d)["aggregate"]["headline"].update(p_value=None),
    "headline_p_above_one": lambda d: _scan(d)["aggregate"]["headline"].update(p_value=1.5),
}


def test_a_real_run_whose_scan_carried_no_null_bar_is_refused(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """§4.2's null-trial bar in Phase 4 (amendment 2026-12-08, twenty-seventh entry, the owner's
    decision of 2026-12-09, item 6 (a)): the real run's composition refuses chunks whose scores
    carry no ``over_null_bar`` column, and writes no verdict. Mirror: the same run with the
    substituted scan's column composes (``_run_all_real_after``, in
    ``TestTheRealRunIsComposedAfterTheClone`` and above)."""
    _run_clone(setup)

    def without_bar(chunk: ScanChunk) -> ScanResult:
        scan = _fake_scan(chunk)
        return ScanResult(
            scores=scan.scores.drop(columns="over_null_bar"),
            n_skipped_windows=scan.n_skipped_windows,
            n_partial_windows=scan.n_partial_windows,
        )

    monkeypatch.setattr(scan_run, "_scan_one", without_bar)
    assert drv.main(setup.fit_args()) == 0
    for index in range(3):
        assert drv.main(setup.scan_args(index)) == 0
    assert _exit_code(setup.real_compose_args()) == 1
    assert not (setup.out / VERDICT_FILE).exists()


class TestTheRealRunIsComposedAfterTheClone:
    """The Lock-in clause: "The first read of the main set's files after K builds a pseudorandom
    clone of the main set and pushes it through the Phase-4 scan (§6.8 item 5 (a-iv)). The real
    scan's result is read after it." The real run's composition is where its result is first read,
    so it refuses before it reads a score unless the clone's verdict is recorded, at the same commit,
    on the main set and the registered calendar, and is the clone's."""

    def test_the_clones_verdict_admits_the_real_composition(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(_ReachedError):
            drv.main(scanned.setup.real_compose_args())

    def test_without_the_clones_run_it_is_refused_before_a_score_is_read(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.compose_args())
        assert not (scanned.out / VERDICT_FILE).exists()

    def test_a_clone_run_with_no_verdict_is_refused(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (scanned.setup.clone_out / CLONE_VERDICT_FILE).unlink()
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.real_compose_args())

    def test_a_clone_verdict_other_than_the_one_the_fit_waited_for_is_refused(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The clone the real fit waited for is the clone whose verdict admits the composition: a
        fit record naming another clone label, or none, is refused before a score is read."""
        record = run_dir(scanned.out) / FIT_RECORD
        _edit(record, lambda d: d["clone_archive_seen"].update(label_sha256="e" * 64))
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.real_compose_args())
        _edit(record, lambda d: d.update(clone_archive_seen=None))
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.real_compose_args())

    def test_the_library_refuses_a_real_composition_with_no_clone_verdict(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The order is the library's, not only the command line's. Mirror: with it, a score."""
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(ValueError):
            compose_run(scanned.out, EVENTS, REJECTED, git_head=HEAD)
        with pytest.raises(_ReachedError):
            compose_run(scanned.out, EVENTS, REJECTED, git_head=HEAD, clone_verdict=scanned.clone)

    @pytest.mark.parametrize("name", sorted(_CLONE_ONE_CHANGE))
    def test_one_change_to_the_clones_verdict_is_refused_before_a_score_is_read(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        envelope = _mutated(scanned.clone, _CLONE_ONE_CHANGE[name])
        failures = clone_verdict_failures(
            envelope, git_head=HEAD, real_archive=scanned.setup.archive
        )
        assert len(failures) == 1, failures
        scanned.write_clone(envelope)
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.real_compose_args())

    def test_an_archive_cleaned_again_since_the_scan_is_refused_before_a_score_is_read(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The composition holds the archive to the fit's by its clean record: the record written
        again between the scan and the compose (the same fields, another layout) is refused before
        a score is read, and no verdict is written. Mirror:
        ``test_the_clones_verdict_admits_the_real_composition``."""
        _edit(scanned.setup.archive / CLEAN_RECORD, lambda d: None)
        _stop_at_the_first_score(monkeypatch)
        assert _exit_code(scanned.setup.real_compose_args()) == 1
        assert not (scanned.out / VERDICT_FILE).exists()

    def test_a_clone_composed_at_another_commit_is_refused(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """ "That verdict must come from the same code commit" (the owner, 2026-11-28)."""
        envelope = _mutated(scanned.clone, lambda d: d.update(git_commit="d" * 40))
        assert clone_verdict_failures(envelope) == []
        assert len(clone_verdict_failures(envelope, git_head=HEAD)) == 1
        scanned.write_clone(envelope)
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.real_compose_args())

    def test_a_clone_verdict_that_read_the_real_archive_is_refused(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        real = str(scanned.setup.archive.resolve())
        envelope = _mutated(scanned.clone, lambda d: _cecho(d).update(archive_dir=real))
        assert clone_verdict_failures(envelope) == []
        assert len(clone_verdict_failures(envelope, real_archive=scanned.setup.archive)) == 1
        scanned.write_clone(envelope)
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(scanned.setup.real_compose_args())

    def test_a_dry_runs_verdict_as_the_clones_is_refused(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """A stand-in's verdict, filed under the clone's name."""
        s = scanned.setup
        dry = tmp_path / "dry"
        assert drv.main(s.fit_args(kind="--synthetic-stand-in", out=dry)) == 0
        for index in range(3):
            assert drv.main(s.scan_args(index, out=dry)) == 0
        assert drv.main(s.compose_args(out=dry)) == 0
        shutil.copyfile(dry / VERDICT_FILE, s.clone_out / CLONE_VERDICT_FILE)
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(s.real_compose_args())

    def test_a_real_verdict_as_the_clones_is_refused(
        self, scanned: Scanned, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A real run's verdict, filed under the clone's name, does not admit a second real run."""
        s = scanned.setup
        assert drv.main(s.real_compose_args()) == 0
        second = tmp_path / "second"
        assert drv.main(s.fit_args(out=second)) == 0
        for index in range(3):
            assert drv.main(s.scan_args(index, out=second)) == 0
        shutil.copyfile(s.out / VERDICT_FILE, s.clone_out / CLONE_VERDICT_FILE)
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(SystemExit):
            drv.main(s.compose_args(out=second, clone_run=s.clone_out))

    def test_a_dry_run_takes_no_clone_verdict(self, scanned: Scanned, tmp_path: Path) -> None:
        """A dry run composes without one (``TestTheComposeStep``) and refuses one given."""
        s = scanned.setup
        dry = tmp_path / "dry"
        assert drv.main(s.fit_args(kind="--synthetic-stand-in", out=dry)) == 0
        for index in range(3):
            assert drv.main(s.scan_args(index, out=dry)) == 0
        with pytest.raises(SystemExit):
            drv.main(s.compose_args(out=dry, clone_run=s.clone_out))
        assert not (dry / VERDICT_FILE).exists()

    def test_the_clones_q_is_reported_beside_outcome_5s(
        self, scanned: Scanned, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """ "[...] reported beside Outcome 5's": the real compose's report gives both numbers."""
        capsys.readouterr()
        assert drv.main(scanned.setup.real_compose_args()) == 0
        lines = [ln for ln in capsys.readouterr().out.splitlines() if "Outcome 5's Q" in ln]
        real = json.loads((scanned.out / VERDICT_FILE).read_text())["result"]["structure_q"]
        assert len(lines) == 1
        assert f"{real:.6g}" in lines[0]
        assert str(scanned.clone["result"]["scan"]["structure_q"]) in lines[0]


# --------------------------------------------------------------------- the composition's guards


def _chunk_record(out: Path, index: int) -> Path:
    plan = plan_from_record(json.loads((run_dir(out) / FIT_RECORD).read_text()))
    return chunk_record_path(out, RUN_REPLICATE, plan.chunks()[index])


def _compose(s: Scanned, *, git_head: str = HEAD, clone: dict[str, Any] | None = None) -> Any:
    """The real run's composition, after the clone's verdict (``clone``, the run's by default)."""
    admitted = s.clone if clone is None else clone
    return compose_run(s.out, EVENTS, REJECTED, git_head=git_head, clone_verdict=admitted)


class TestTheCompositionRefuses:
    """Each case changes one thing in a scanned run; ``test_the_run_composes`` is the mirror."""

    def test_the_run_composes(self, scanned: Scanned) -> None:
        result = _compose(scanned)
        assert result.synthetic_stand_in is False
        assert (
            result.config_echo["n_skipped"],
            result.config_echo["n_partial"],
        ) == WHOLE_GRID_UNSCORED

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
    def test_a_chunk_record_that_is_not_this_runs(self, scanned: Scanned, change: Any) -> None:
        _edit(_chunk_record(scanned.out, 2), change)
        with pytest.raises(ValueError):
            _compose(scanned)

    def test_a_chunk_with_scores_and_no_record(self, scanned: Scanned) -> None:
        """``ValueError``, not the ``FileNotFoundError`` reading the record would raise."""
        _chunk_record(scanned.out, 1).unlink()
        with pytest.raises(ValueError):
            _compose(scanned)

    def test_a_fit_made_at_another_commit(self, scanned: Scanned) -> None:
        """The fit's record alone names another commit: the chunks' records all name ``HEAD``."""
        _edit(
            run_dir(scanned.out) / FIT_RECORD, lambda d: d["provenance"].update(git_head="d" * 40)
        )
        with pytest.raises(ValueError):
            _compose(scanned)

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d.pop("n_holdout_skipped"),
            lambda d: d.update(n_holdout_partial=-1),
            lambda d: d.update(n_holdout_partial=True),
        ],
        ids=["no_skipped_count", "a_negative_partial_count", "a_bool_partial_count"],
    )
    def test_a_fit_record_without_the_holdouts_counts(self, scanned: Scanned, change: Any) -> None:
        """The holdout's unscored windows are counted where the fit reads them and nowhere else,
        so a record without them cannot give §6.6's counts over the whole grid (review round 13,
        K2). A record written before that fix names neither. Mirror: ``test_the_run_composes``."""
        _edit(run_dir(scanned.out) / FIT_RECORD, change)
        with pytest.raises(ValueError):
            _compose(scanned)

    def test_a_composition_at_another_commit(self, scanned: Scanned) -> None:
        """The clone's verdict is moved to that commit too, so only the fit's record disagrees."""
        clone = _mutated(scanned.clone, lambda d: d.update(git_commit="d" * 40))
        with pytest.raises(ValueError):
            _compose(scanned, git_head="d" * 40, clone=clone)

    def test_events_that_are_not_the_fits(self, scanned: Scanned) -> None:
        with pytest.raises(ValueError):
            compose_run(scanned.out, EVENTS, (), git_head=HEAD, clone_verdict=scanned.clone)

    def test_a_calendar_registered_since_the_fit(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The fit read the calendar then registered; the pins have moved since. The fit's record
        and the chunks agree with the composition, so only the runner's composition, which checks
        its inputs again, can see it."""
        monkeypatch.setattr(runner, "PHASE4_CALENDAR_SHA256", events_digest(EVENTS[:-1]))
        with pytest.raises(ValueError):
            _compose(scanned)

    def test_a_span_moved_since_the_fit(
        self, scanned: Scanned, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(runner, "MAIN_SET", (FIRST, LAST + timedelta(days=1)))
        with pytest.raises(ValueError):
            _compose(scanned)

    def test_an_unplanned_chunk_file(self, scanned: Scanned) -> None:
        (run_dir(scanned.out) / "chunk_009.parquet").write_bytes(
            (run_dir(scanned.out) / "chunk_000.parquet").read_bytes()
        )
        with pytest.raises(ValueError):
            _compose(scanned)

    def test_an_unfitted_run(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            compose_run(tmp_path, EVENTS, REJECTED, git_head=HEAD)


class TestTheRunnersComposition:
    def test_a_field_of_another_span(self, setup: Setup) -> None:
        """The runner's composition checks the field against the span it echoes. Oracle: the same
        scores on a span one day longer compose there and are refused here."""
        setup.built()
        assert drv.main(setup.fit_args()) == 0
        for index in range(3):
            assert drv.main(setup.scan_args(index)) == 0
        frames = [pd.read_parquet(p) for p in sorted(run_dir(setup.out).glob("chunk_*.parquet"))]
        scores = pd.concat(frames, ignore_index=True)
        start = datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=UTC)
        end = start + timedelta(days=DAYS)
        same = build_aggregate_score_field(scores, start_date=start, end_date=end)
        longer = build_aggregate_score_field(
            scores, start_date=start, end_date=end + timedelta(days=1)
        )
        compose_phase4_anomaly_scan(same, **_runner_kwargs(synthetic_stand_in=True))
        with pytest.raises(ValueError):
            compose_phase4_anomaly_scan(longer, **_runner_kwargs(synthetic_stand_in=True))

    def test_it_echoes_whether_the_scan_read_the_clone(self, setup: Setup) -> None:
        """``False`` by default, the one-process runner's; ``True`` for the clone's run, which is
        checked as a real run (here on the fixture's pins)."""
        field = _a_field(setup)
        plain = compose_phase4_anomaly_scan(field, **_runner_kwargs(synthetic_stand_in=False))
        clone = compose_phase4_anomaly_scan(
            field, **_runner_kwargs(synthetic_stand_in=False), pseudorandom_clone=True
        )
        assert plain.config_echo["pseudorandom_clone"] is False
        assert clone.config_echo["pseudorandom_clone"] is True

    def test_a_clone_flag_that_is_not_a_bool_is_refused(self, setup: Setup) -> None:
        with pytest.raises(TypeError):
            compose_phase4_anomaly_scan(
                _a_field(setup),
                **_runner_kwargs(synthetic_stand_in=False),
                pseudorandom_clone=1,  # type: ignore[arg-type]
            )

    def test_a_clone_that_is_a_dry_run_is_refused(self, setup: Setup) -> None:
        """Mirror: the same clone flag on a real run's inputs composes (above)."""
        with pytest.raises(ValueError):
            compose_phase4_anomaly_scan(
                _a_field(setup), **_runner_kwargs(synthetic_stand_in=True), pseudorandom_clone=True
            )


def _runner_kwargs(*, synthetic_stand_in: bool) -> dict[str, Any]:
    start = datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=UTC)
    return {
        "start_date": start,
        "end_date": start + timedelta(days=DAYS),
        "events": EVENTS,
        "rejected_events": REJECTED,
        "synthetic_stand_in": synthetic_stand_in,
        "archive_dir": "/a",
        "holdout_size": 0,
        "n_skipped": 0,
        "n_partial": 0,
        "n_holdout_skipped": 0,
        "n_holdout_partial": 0,
    }


def _a_field(setup: Setup) -> Any:
    """A dry run's field over the fixture's span, from the substituted scan."""
    assert drv.main(setup.fit_args(kind="--synthetic-stand-in")) == 0
    for index in range(3):
        assert drv.main(setup.scan_args(index)) == 0
    return _clone_field(setup.out)


# ----------------------------------------------------------------------------- the reading


@pytest.fixture
def verdict(setup: Setup) -> dict[str, Any]:
    """A real run's verdict, composed by the driver after the clone's run."""
    _run_all(setup)
    envelope: dict[str, Any] = json.loads((setup.out / VERDICT_FILE).read_text())
    return envelope


def _echo(doc: dict[str, Any]) -> dict[str, Any]:
    echo: dict[str, Any] = doc["result"]["config_echo"]
    return echo


def _headline(doc: dict[str, Any]) -> dict[str, Any]:
    headline: dict[str, Any] = doc["result"]["aggregate"]["headline"]
    return headline


def _arm(doc: dict[str, Any], arm: str) -> dict[str, Any]:
    entry: dict[str, Any] = doc["result"]["aggregate"][arm]
    return entry


def _rules_p(entry: dict[str, Any], p: float) -> None:
    entry["full"]["p_value"] = entry["central"]["p_value"] = p


def _a_holdout_share_above_its_count(doc: dict[str, Any]) -> None:
    """The holdout holds one more window with no feature than the grid, and the holdout as many
    more windows, so the grid's positions are still accounted for and only the share is wrong."""
    echo = _echo(doc)
    more = echo["n_skipped"] + 1 - echo["n_holdout_skipped"]
    echo.update(n_holdout_skipped=echo["n_skipped"] + 1, holdout_size=echo["holdout_size"] + more)


#: One change each, every one a single audit's: the reading refuses each, and reads the unchanged
#: verdict (``test_the_runs_verdict_reads``).
_ONE_CHANGE = {
    "another_control": lambda d: d.update(control_id="phase4_enrichment_control"),
    "no_commit": lambda d: d.update(git_commit="unknown"),
    "a_stand_in": lambda d: d["result"].update(synthetic_stand_in=True),
    "a_stand_in_echo": lambda d: _echo(d).update(synthetic_stand_in=True),
    "the_string_False": lambda d: d["result"].update(synthetic_stand_in="False"),
    "a_clone_echo": lambda d: _echo(d).update(pseudorandom_clone=True),
    "no_clone_flag": lambda d: _echo(d).pop("pseudorandom_clone"),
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
    # Review round 13, K2: the holdout's share of each unscored count, the counts the whole grid's.
    "no_holdout_partial_count": lambda d: _echo(d).pop("n_holdout_partial"),
    "a_holdout_count_off_by_one": lambda d: _echo(d).update(
        n_holdout_skipped=_echo(d)["n_holdout_skipped"] + 1
    ),
    "a_holdout_share_above_its_count": _a_holdout_share_above_its_count,
    # Review round 13, K3 and the protocol lens's items 2-4: the min-p's bounds and the null's group,
    # on the headline and on §6.6's sensitivity arms, which the reading audits as it does the
    # headline. The fixture's span is nine days: two weeks, one shift.
    "min_p_below_the_smaller_rule": lambda d: _headline(d).update(
        p_value=min(_headline(d)[r]["p_value"] for r in ("full", "central")) / 2
    ),
    "min_p_above_twice_the_smaller_rule": lambda d: _rules_p(
        _headline(d), _headline(d)["p_value"] / 4
    ),
    "headline_a_shift_short": lambda d: _headline(d).update(n_shifts=0),
    "headline_weeks_a_float": lambda d: _headline(d).update(n_weeks=2.0),
    "no_all_events_arm": lambda d: d["result"]["aggregate"].pop("all_events"),
    "include_ignored_absent": lambda d: d["result"]["aggregate"].update(include_ignored=None),
    "no_peace_day_arm_key": lambda d: d["result"]["aggregate"].pop("headline_minus_peace_day"),
    "an_arms_p_unread": lambda d: _arm(d, "include_ignored").update(p_value=None),
    "an_arms_rule_p_unread": lambda d: _arm(d, "all_events")["central"].update(p_value=None),
    "an_arms_significant_flipped": lambda d: _arm(d, "include_ignored").update(
        significant=not _arm(d, "include_ignored")["significant"]
    ),
    "an_arms_min_p_above_twice_the_smaller_rule": lambda d: _rules_p(
        _arm(d, "all_events"), _arm(d, "all_events")["p_value"] / 4
    ),
    "an_arms_weeks_off": lambda d: _arm(d, "include_ignored").update(n_weeks=3),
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
    # 2026-12-06: the Phase-1 verdict the run was released on (write_run_verdict).
    "no_phase1_verdict": lambda d: d.pop("phase1_verdict"),
    "phase1_verdict_unhashed": lambda d: d["phase1_verdict"].update(sha256="0" * 63),
    "phase1_verdict_at_another_commit": lambda d: d["phase1_verdict"].update(git_commit="d" * 40),
    # 2026-12-06: the cleaning its fit read, by its clean record's sha256 (write_run_verdict).
    "no_phase1_cleaning": lambda d: d.pop("phase1_cleaning"),
    "phase1_cleaning_unhashed": lambda d: d["phase1_cleaning"]["primary"].update(
        record_sha256="0" * 63
    ),
    "phase1_cleaning_of_another_arm": lambda d: d["phase1_cleaning"]["primary"].update(
        arm="error_list"
    ),
    "phase1_cleaning_of_two_arms": lambda d: d["phase1_cleaning"].update(error_list=None),
}


class TestTheReading:
    def test_the_runs_verdict_reads(self, verdict: dict[str, Any]) -> None:
        """Oracle for the two values: §6.6's p < 0.01 and §7.4's Q > 18.42 beside it. §6.6's three
        sensitivity arms are carried, each its own p as the verdict reports it (review round 13,
        K3). The Peace-Day arm drops #3 and #5, which touch 20-22 September, and keeps #1 and
        #2, so all three are present."""
        assert phase4_verdict_failures(verdict) == []
        reading = read_phase4_verdict(verdict)
        p, q = _headline(verdict)["p_value"], verdict["result"]["structure_q"]
        assert reading.enrichment is (p < 0.01) is False
        assert reading.event_independent_anomalies is (q > 18.42)
        assert (reading.n_skipped, reading.n_partial) == WHOLE_GRID_UNSCORED
        assert SENSITIVITY_ARMS == ("all_events", "headline_minus_peace_day", "include_ignored")
        assert reading.sensitivity_arm_p_values == {
            arm: _arm(verdict, arm)["p_value"] for arm in SENSITIVITY_ARMS
        }
        assert all(type(v) is float for v in reading.sensitivity_arm_p_values.values())

    def test_a_peace_day_arm_with_no_scored_event_reads_absent(
        self, verdict: dict[str, Any]
    ) -> None:
        """The composer reports the headline less Peace Day absent where it has no scored event, and
        the reading carries it as ``None``; no other arm may be absent (``include_ignored_absent``
        in the one-change cases)."""
        doc = _mutated(
            verdict, lambda d: d["result"]["aggregate"].update(headline_minus_peace_day=None)
        )
        assert phase4_verdict_failures(doc) == []
        assert read_phase4_verdict(doc).sensitivity_arm_p_values["headline_minus_peace_day"] is None

    def test_the_main_sets_null_is_835_weeks_and_834_shifts(self) -> None:
        """Oracle: §6.6, "834 for 2000-01-01 → 2015-12-31, whose 5,844 days and one padding day
        make 835 weeks". The registered main set, unpatched: the weeks the reading holds a real
        verdict's null to."""
        grid = main_set_grid()
        assert (grid.start, grid.n_days) == (datetime(2000, 1, 1, tzinfo=UTC), 5844)
        assert whole_weeks(grid) == 835
        # The fixture's: nine days, two weeks.
        assert -(-DAYS // 7) == 2

    @pytest.mark.parametrize("name", sorted(_ONE_CHANGE))
    def test_one_change_is_refused(self, verdict: dict[str, Any], name: str) -> None:
        envelope = _mutated(verdict, _ONE_CHANGE[name])
        failures = phase4_verdict_failures(envelope)
        assert len(failures) == 1, failures
        with pytest.raises(ValueError):
            read_phase4_verdict(envelope)

    def test_a_verdict_at_no_commit_naming_no_release_lists_both(
        self, verdict: dict[str, Any]
    ) -> None:
        """Where the verdict names no commit, the Phase-1 verdict's commit cannot be compared with
        it, and its absence is still listed: two failures for two changes. Mirror: ``no_commit``
        alone, one failure (``test_one_change_is_refused``)."""

        def both(d: dict[str, Any]) -> None:
            d.update(git_commit="unknown")
            d.pop("phase1_verdict")

        assert len(phase4_verdict_failures(_mutated(verdict, both))) == 2

    def test_an_enriched_headline_reads_enriched_and_not_outcome_5(
        self, verdict: dict[str, Any]
    ) -> None:
        """The mirror of the flips: a p below 0.01 with the zone, the flag and Outcome 5 to match."""

        def enriched(d: dict[str, Any]) -> None:
            # The two rules' p to match: the min-p lies between the smaller and twice it.
            _headline(d).update(p_value=0.001, significant=True)
            _headline(d)["full"]["p_value"] = 0.0006
            _headline(d)["central"]["p_value"] = 0.02
            d["result"].update(verdict_zone="enriched", event_independent_anomalies=False)

        reading = read_phase4_verdict(_mutated(verdict, enriched))
        assert reading.enrichment is True and reading.event_independent_anomalies is False

    def test_a_q_above_the_band_reads_outcome_5(self, verdict: dict[str, Any]) -> None:
        def structured(d: dict[str, Any]) -> None:
            d["result"].update(structure_q=40.0, event_independent_anomalies=True)

        assert read_phase4_verdict(_mutated(verdict, structured)).event_independent_anomalies


class TestNeitherVerdictReadsAsTheOther:
    """The identity's second half: the field and the control id in the verdict."""

    def test_the_clones_verdict_is_not_read_as_the_real_one(
        self, clone_envelope: dict[str, Any]
    ) -> None:
        """Under its own control id, or relabelled the real run's."""
        for envelope in (
            clone_envelope,
            _mutated(clone_envelope, lambda d: d.update(control_id=CONTROL_ID)),
        ):
            assert phase4_verdict_failures(envelope)
            with pytest.raises(ValueError):
                read_phase4_verdict(envelope)

    def test_the_real_verdict_is_not_read_as_the_clones(self, verdict: dict[str, Any]) -> None:
        for envelope in (
            verdict,
            _mutated(verdict, lambda d: d.update(control_id=CLONE_CONTROL_ID)),
        ):
            assert clone_verdict_failures(envelope)
            with pytest.raises(ValueError):
                read_clone_verdict(envelope)


class TestTheClonesReading:
    def test_the_clones_verdict_reads(self, clone_envelope: dict[str, Any]) -> None:
        """Q against §6.8 item 5 (a-iv)'s 18.42, re-derived; the rest as recorded."""
        reading = read_clone_verdict(clone_envelope)
        result = clone_envelope["result"]
        scan, label = result["scan"], result["clone_label"]
        assert reading.structure_q == scan["structure_q"]
        assert reading.q_above_band is (scan["structure_q"] > 18.42)
        assert reading.single_band == 18.42
        assert reading.structure_empty_days == scan["structure_empty_days"]
        assert (reading.acf_at_period, reading.tod_amplitude) == (
            result["diurnality"]["acf_at_period"],
            result["diurnality"]["tod_amplitude"],
        )
        assert (reading.n_skipped, reading.n_partial) == WHOLE_GRID_UNSCORED
        assert (reading.clone_mean, reading.clone_chi2) == (label["mean"], label["chi2"])
        assert reading.git_commit == HEAD
        # The §6.6 p of the headline and each arm, as (a-iv) reports each replicate's (the owner's
        # decision, 2026-11-28): read from the verdict's own aggregate, arm by arm.
        aggregate = scan["aggregate"]
        assert reading.p_values == {
            arm: (None if aggregate[arm] is None else aggregate[arm]["p_value"])
            for arm in ("headline", "all_events", "headline_minus_peace_day", "include_ignored")
        }
        assert reading.p_values["headline"] is not None

    def test_an_absent_arm_reads_none_and_the_verdict_still_reads(
        self, clone_envelope: dict[str, Any]
    ) -> None:
        """The Peace-Day arm is ``None`` when none of its events is scored (the runner's rule): its
        p reads ``None`` and nothing is refused."""
        envelope = _mutated(
            clone_envelope, lambda d: _scan(d)["aggregate"].update(headline_minus_peace_day=None)
        )
        assert clone_verdict_failures(envelope) == []
        assert read_clone_verdict(envelope).p_values["headline_minus_peace_day"] is None

    @pytest.mark.parametrize("name", sorted(_CLONE_ONE_CHANGE))
    def test_one_change_is_refused(self, clone_envelope: dict[str, Any], name: str) -> None:
        envelope = _mutated(clone_envelope, _CLONE_ONE_CHANGE[name])
        assert len(clone_verdict_failures(envelope)) == 1, clone_verdict_failures(envelope)
        with pytest.raises(ValueError):
            read_clone_verdict(envelope)

    def test_a_q_above_the_band_reads_above(self, clone_envelope: dict[str, Any]) -> None:
        """The mirror of the flip: Q = 40 with the reading to match."""

        def structured(d: dict[str, Any]) -> None:
            _scan(d).update(structure_q=40.0)
            d["result"].update(q_above_band=True)

        assert read_clone_verdict(_mutated(clone_envelope, structured)).q_above_band is True


class TestTheOtherSteps:
    def test_blocks_and_status(self, setup: Setup, capsys: pytest.CaptureFixture[str]) -> None:
        setup.built()
        capsys.readouterr()  # the clone step's own report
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
        assert status["kind"] == "real"

    def test_a_clone_runs_status_reads_its_own_verdict(
        self, setup: Setup, clone_envelope: dict[str, Any], capsys: pytest.CaptureFixture[str]
    ) -> None:
        capsys.readouterr()
        assert drv.main(["status", "--out", str(setup.clone_out)]) == 0
        status = json.loads(capsys.readouterr().out)
        assert (status["kind"], status["verdict"], status["chunks_done"]) == (
            "pseudorandom_clone",
            True,
            5,
        )


# ------------------------------------------------------------------------------------- job


def _job_code() -> str:
    lines = [
        ln
        for ln in _JOB.read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("#")
    ]
    return "\n".join(lines)


def _job_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    return {
        "PATH": SYSTEM_PATH,
        "HOME": str(tmp_path),
        "REPO": str(tmp_path / "repo"),
        "OUTDIR": str(tmp_path / "out"),
        "ARCHIVE": str(tmp_path / "archive"),
        "CALENDAR": str(tmp_path / "calendar.json"),
        "CAL_VENV": str(tmp_path / "venv"),
        **extra,
    }


@dataclass
class PinnedJob:
    """The job file at a stand-in R: a git repository holding the driver's path, the job's
    ``PRECOMMIT_SHA`` set to its commit, and an interpreter that records each script call."""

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
def pinned(tmp_path: Path) -> PinnedJob:
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_phase4_run.py").write_text("# stand-in\n")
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
    return PinnedJob(job=job, calls=calls, tmp=tmp_path)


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
        (tmp_path / "repo").mkdir()
        done = subprocess.run(
            ["bash", str(_JOB)],
            env=_job_env(tmp_path, STEP="fit", KIND="real"),
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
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

    @pytest.mark.parametrize(
        ("kind", "flag"), [("real", "--real"), ("clone", "--pseudorandom-clone")]
    )
    def test_the_fit_states_the_kind(self, pinned: PinnedJob, kind: str, flag: str) -> None:
        code, calls = pinned.run(STEP="fit", KIND=kind, CLONE_ARCHIVE="/ca", PHASE1_VERDICT="/p1")
        assert code == 0 and len(calls) == 1
        assert calls[0][1] == "fit" and flag in calls[0]
        assert {"--real", "--pseudorandom-clone"} & set(calls[0]) == {flag}

    def test_the_real_fit_waits_for_the_clones_archive(self, pinned: PinnedJob) -> None:
        """The real fit waits for the built clone (the owner's decision, 2026-11-28): the job passes
        the clone's archive, and refuses the step without one before the driver runs."""
        code, calls = pinned.run(STEP="fit", KIND="real", PHASE1_VERDICT="/p1")
        assert code != 0 and calls == []
        # Set but empty: `set -u` passes it, and the job's own check refuses it.
        code, calls = pinned.run(STEP="fit", KIND="real", CLONE_ARCHIVE="", PHASE1_VERDICT="/p1")
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP="fit", KIND="real", CLONE_ARCHIVE="/ca", PHASE1_VERDICT="/p1")
        assert code == 0 and calls[0][1] == "fit"
        assert calls[0][calls[0].index("--clone-archive") + 1] == "/ca"

    def test_the_real_fit_waits_for_the_phase1_verdict(self, pinned: PinnedJob) -> None:
        """The Phase-1 hold (``proposal_v2.tex``, Phase 1): the job passes the verdict, and refuses
        the step without one, unset or set but empty, before the driver runs."""
        code, calls = pinned.run(STEP="fit", KIND="real", CLONE_ARCHIVE="/ca")
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP="fit", KIND="real", CLONE_ARCHIVE="/ca", PHASE1_VERDICT="")
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP="fit", KIND="real", CLONE_ARCHIVE="/ca", PHASE1_VERDICT="/p1")
        assert code == 0 and calls[0][1] == "fit"
        assert calls[0][calls[0].index("--phase1-verdict") + 1] == "/p1"

    def test_the_clones_fit_passes_no_clone_archive(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(
            STEP="fit", KIND="clone", CLONE_ARCHIVE="/ca", PHASE1_VERDICT="/p1"
        )
        assert code == 0 and calls[0][1] == "fit" and "--clone-archive" not in calls[0]
        assert "--phase1-verdict" not in calls[0]

    def test_the_clones_fit_waits_for_no_phase1_verdict(self, pinned: PinnedJob) -> None:
        """The main-set clone's run comes before §11's check 2 (the owner's decision,
        2026-11-29), so its fit runs with no verdict set."""
        code, calls = pinned.run(STEP="fit", KIND="clone")
        assert code == 0 and calls[0][1] == "fit" and "--phase1-verdict" not in calls[0]

    def test_the_real_compose_reads_the_clones_run(self, pinned: PinnedJob) -> None:
        """The real result is read after the clone's: the job passes the clone's run directory,
        and refuses the step without one before the interpreter runs the driver."""
        code, calls = pinned.run(STEP="compose", KIND="real")
        assert code != 0 and calls == []
        code, calls = pinned.run(STEP="compose", KIND="real", CLONE_OUTDIR="/c")
        assert code == 0 and calls[0][1] == "compose"
        assert calls[0][calls[0].index("--clone-run") + 1] == "/c"

    def test_the_clones_compose_reads_no_clone_run(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(STEP="compose", KIND="clone", CLONE_OUTDIR="/c")
        assert code == 0 and calls[0][1] == "compose" and "--clone-run" not in calls[0]

    def test_the_clone_step_builds_the_clones_archive(self, pinned: PinnedJob) -> None:
        code, calls = pinned.run(NCPUS="72", **CLONE_STEP)
        assert code == 0 and calls[0][1:] == [
            "clone",
            "--raw",
            "/r",
            "--clone",
            "/cr",
            "--archive",
            str(pinned.tmp / "archive"),
            "--workers",
            "72",
        ]

    @pytest.mark.parametrize("differs", [0, 4])
    def test_the_clone_step_compares_an_earlier_build(
        self, pinned: PinnedJob, differs: int
    ) -> None:
        """The comparison's exit is the job's, so a scan that waits on the job does not start."""
        python = pinned.tmp / "venv/bin/python"
        said = f'case "$1" in *compare.py) exit {differs};; esac\n'
        python.write_text(python.read_text() + said)
        code, calls = pinned.run(**CLONE_STEP)
        assert code == differs and [c[0] for c in calls][1:] == ["scripts/study1_clone_compare.py"]
        out = pinned.tmp / "out"
        want = ["--earlier", "/er", "--earlier-files", "7", "--later", "/cr"]
        assert calls[1][1:] == [*want, "--out", str(out / "clone_compared.json")]

    @pytest.mark.parametrize("kind", ["clone", "real"])
    def test_the_fit_and_the_scan_use_the_cores_the_job_was_given(
        self, pinned: PinnedJob, kind: str
    ) -> None:
        """The main set's 209 chunks of 28 days are one block, for one node's processes."""
        waits = {"CLONE_ARCHIVE": "/ca", "PHASE1_VERDICT": "/p1"} if kind == "real" else {}
        code, calls = pinned.run(STEP="fit", KIND=kind, NCPUS="72", **waits)
        assert code == 0
        for flag, value in (("--workers", "72"), ("--chunk-days", "28"), ("--per-block", "209")):
            assert calls[0][calls[0].index(flag) + 1] == value
        assert -(-((MAIN_SET[1] - MAIN_SET[0]).days + 1) // 28) == 209
        code, calls = pinned.run(STEP="scan", KIND=kind, NCPUS="72", BLOCK="0")
        assert code == 0 and calls[-1][1:4] == ["scan", "--index", "0"]
        assert calls[-1][calls[-1].index("--workers") + 1] == "72" and "--read-by-day" in calls[-1]
        assert pinned.run(STEP="scan", KIND=kind, NCPUS="72")[0] != 0

    @pytest.mark.parametrize(
        "env",
        [
            CLONE_STEP | {"KIND": "real"},
            *[
                {name: value for name, value in CLONE_STEP.items() if name != left_out}
                for left_out in ("RAW", "CLONE_RAW", "EARLIER_RAW", "EARLIER_FILES")
            ],
            {"STEP": "fit", "KIND": "dry"},
            {"STEP": "fit"},
        ],
        ids=[
            "a_real_kind",
            "no_raw",
            "no_clone_raw",
            "no_earlier_build",
            "no_earlier_count",
            "another_kind",
            "no_kind",
        ],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned.run(**env)
        assert code != 0 and calls == []
