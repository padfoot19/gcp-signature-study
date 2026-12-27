"""§8's out-of-bound and error-list arms of Phase 4: their steps, command line and job file.

The primary run is run first, through its own driver on its substituted scan
(``tests/controls/test_phase4_run_driver.py``: the main-set clone built for real, the holdout fit and
the per-chunk scan substituted). Its fit here keeps its draw in the real content-addressed cache
(:func:`caching_fake_fit`), as the production fit does, because an arm reads the primary's draw from
there. Each arm then runs through ``scripts/study1_phase4_arms.py`` on the same substitutes: its scan
draws other scores than the primary's (seeded by the arm), so a number can be traced to the field it
was read on.

A guard is shown to fire by **where** the step stopped, as the primary driver's tests show theirs:
the fit, the chunks' scan or the composition's first read of a score is replaced by a stub raising
:class:`_ReachedError`, so a refusal is a ``SystemExit`` before it, and each refusal's unbroken
mirror reaches the stub (``docs/testing_instructions.md`` §2.5, §2.6).

Oracles, named where each test turns on one: the primary run's own files on disk, hashed here (the
arm's draw is the primary's, its record names the primary's fit and verdict); the
pre-registration's text for what an arm shares and recomputes (§8: "§4.2's bar, §4.5's matches and
§5.1's complete sub-path are read on the primary analysis's cells; the arm then removes trials or
eggs", and "a window the removal leaves with no complete sub-path refuses the arm's run"); and, for
the window features, the primary path's own feature (:func:`gcpsig.anomaly.scan._signature_for_window`)
on a hand-edited archive. The composition is held to the primary's
(:func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan`) on the same field.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import pickle
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import gcpsig.anomaly.scan as scan_module
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.phase1_run import CLEAN_ARMS, CLEAN_RECORD, read_clean_record
from gcpsig.anomaly._holdout_cache import cache_key, cache_path, read_cache, write_cache
from gcpsig.anomaly.enrichment import STRUCTURE_Q_BAND, AggregateEnrichment, AggregateRule
from gcpsig.anomaly.scan import (
    STRIDE_SECONDS,
    HoldoutFit,
    ScanResult,
    ScoredWindow,
    Unscored,
    build_window_starts,
)
from gcpsig.controls import phase4_arms as arms
from gcpsig.controls import phase4_run as run
from gcpsig.controls import phase4_scan_run as scan_run
from gcpsig.controls.phase4_arms import (
    ARM_FIT_PICKLE,
    ARM_FIT_RECORD,
    ARM_REFUSAL_CONTROL_ID,
    ARM_REFUSAL_FILE,
    ARM_REFUSAL_RULE,
    ARM_VERDICT_FILE,
    HOLDOUT_FIT_OPTIONS,
    N_SUBPATHS,
    SECTION_8_ARMS,
    ArmWindowFeatures,
    ArmWindowLeftShortError,
    arm_refusal_failures,
    arm_verdict_failures,
    compose_arm_field,
    read_arm_refusal,
    read_arm_verdict,
)
from gcpsig.controls.phase4_run import CACHE_DIR, FIT_PICKLE, VERDICT_FILE, run_dir
from gcpsig.controls.phase4_scan_run import FIT_RECORD, ScanChunk, load_fit, load_replicate_field
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME
from gcpsig.controls.runners.phase4_anomaly_scan import compose_phase4_anomaly_scan
from gcpsig.controls.synthetic import BinomialNullGenerator, PseudoArchiveEmitter
from gcpsig.paths.features import window_feature
from gcpsig.paths.window import build_window, exceeds_null_bar
from gcpsig.supervised.phase3.features import ArmRunRefusedError
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import break_release, write_phase1_verdict, write_release
from tests.controls.test_phase4_run_driver import (
    EVENTS,
    HEAD,
    HOLDOUT_UNSCORED,
    REJECTED,
    PinnedJob,
    Setup,
    _fake_scan,
    _job_env,
    _ReachedError,
    _run_all,
    drv,
    setup,  # noqa: F401 -- the primary run's fixture, its pins on its own span
    write_calendar,
)

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

_ROOT = Path(__file__).parents[2]
_ARMS_DRIVER = _ROOT / "scripts" / "study1_phase4_arms.py"
_ARMS_JOB = _ROOT / "scripts" / "hpc" / "phase4" / "study1_phase4_arms.pbs"
OOB, EL = SECTION_8_ARMS


def _load_arms_driver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_phase4_arms", _ARMS_DRIVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


adrv = _load_arms_driver()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _edit(path: Path, change: Callable[[dict[str, Any]], Any]) -> Path:
    """Change a record on disk; return its path (so a breaker can edit and then give its argv)."""
    doc = json.loads(path.read_text())
    change(doc)
    path.write_text(json.dumps(doc))
    return path


def _gone(path: Path) -> Path:
    path.unlink()
    return path


# ------------------------------------------------------------------------------ the substitutes

#: Every call the substituted fit received: its archive and keywords.
FIT_CALLS: list[tuple[Path, dict[str, Any]]] = []


def caching_fake_fit(
    archive_dir: Path, start_date: datetime, end_date: datetime, **kwargs: Any
) -> HoldoutFit:
    """The primary driver tests' substituted fit (every tenth window, :data:`HOLDOUT_UNSCORED` of
    them unscored, a scorer that is only its ``k``), its draw kept in the real content-addressed
    cache as the production fit keeps it: a miss draws and writes it, a hit reads it. A scan reads
    only the holdout windows from the fit."""
    FIT_CALLS.append((Path(archive_dir), dict(kwargs)))
    cache_dir = Path(kwargs["holdout_cache_dir"])
    key = cache_key(
        start_date=start_date,
        end_date=end_date,
        seed=kwargs["seed"],
        window_seconds=kwargs["window_seconds"],
        stride_seconds=kwargs["stride_seconds"],
        holdout_fraction=kwargs["holdout_fraction"],
    )
    entry = read_cache(cache_dir, key)
    if entry is None:
        holdout = tuple(build_window_starts(start_date, end_date)[::10])
        write_cache(cache_dir, key, holdout_window_starts=holdout, parameters={"fake": True})
        hit = False
    else:
        holdout, hit = entry.holdout_window_starts, True
    skipped, partial = HOLDOUT_UNSCORED
    return HoldoutFit(
        scorer=SimpleNamespace(k=kwargs["k_neighbors"]),  # type: ignore[arg-type]
        holdout_window_starts=holdout,
        cache_hit=hit,
        cache_key=key,
        cache_file=cache_path(cache_dir, key),
        n_holdout_signatures_fit=len(holdout) - skipped - partial,
        n_holdout_skipped_windows=skipped,
        n_holdout_partial_windows=partial,
    )


#: Every chunk the substituted scan scored with an arm's features: the features and the chunk.
SCAN_CALLS: list[tuple[ArmWindowFeatures, int]] = []


def arm_fake_scan(chunk: ScanChunk) -> ScanResult:
    """The primary driver tests' substituted scan; with an arm's features, its own scores.

    The arm's chunk has the primary's windows and unscored counts (§6.6's scored window is read on
    the primary's cells) and scores seeded by the arm, so the arm's field is not the primary's.
    """
    features = scan_run._CONTEXT.get("features")
    primary = _fake_scan(chunk)
    if features is None:
        return primary
    assert isinstance(features, ArmWindowFeatures)
    SCAN_CALLS.append((features, chunk.index))
    rng = np.random.default_rng([chunk.index, 7, 1 + SECTION_8_ARMS.index(features.arm)])
    frame = primary.scores.assign(score=rng.standard_normal(len(primary.scores)))
    return ScanResult(
        scores=frame,
        n_skipped_windows=primary.n_skipped_windows,
        n_partial_windows=primary.n_partial_windows,
    )


def install_arm_substitutes(monkeypatch: pytest.MonkeyPatch, git_head: str) -> None:
    """The caching fit and the arm-aware scan, and the arms driver's commit, for a test's run."""
    FIT_CALLS.clear()
    SCAN_CALLS.clear()
    monkeypatch.setattr(scan_module, "fit_holdout_scorer", caching_fake_fit)
    monkeypatch.setattr(scan_run, "_scan_one", arm_fake_scan)
    monkeypatch.setattr(adrv, "start_state", lambda _driver: git_head)
    monkeypatch.setattr(adrv, "unmoved", lambda _commit, _driver: None)


def write_error_list_archive(
    directory: Path,
    *,
    git_head: str = HEAD,
    arm: str = EL,
    span: str = "archive",
) -> Path:
    """An error-list cleaning's directory as Phase 1's ``clean_span`` leaves it: a parquet file and
    the record naming it by sha256, the arm, its list's sha256, the span and the commit. Under the
    substituted scan the parquet is read for its digest alone."""
    directory.mkdir(parents=True)
    (directory / "2000.parquet").write_bytes(b"the error-list arm's cleaned year")
    return write_clean_record(directory, git_head=git_head, arm=arm, span=span)


def write_clean_record(
    directory: Path, *, git_head: str = HEAD, arm: str = EL, span: str = "archive"
) -> Path:
    """Phase 1's record of a cleaning in ``directory``, naming every parquet file there."""
    record = {
        "complete": True,
        "span": span,
        "arm": arm,
        "rotten_egg_spec": {
            "path": str(CLEAN_ARMS[arm]),
            "sha256": _sha256(CLEAN_ARMS[arm]),
        },
        "git_head": git_head,
        "parquet_sha256": {f.name: _sha256(f) for f in sorted(directory.glob("*.parquet"))},
    }
    (directory / CLEAN_RECORD).write_text(json.dumps(record, indent=1))
    return directory


def run_arm(
    s: Setup, arm: str, out: Path, archive: Path, *, clone_run: Path | None = None
) -> dict[str, Any]:
    """One arm's fit, scan and compose through its driver; its verdict envelope."""
    assert adrv.main(arm_fit_args(s, arm, out, archive)) == 0
    for index in range(3):
        assert adrv.main(arm_scan_args(index, out, archive)) == 0
    assert adrv.main(arm_compose_args(s, out, clone_run=clone_run or s.clone_out)) == 0
    envelope: dict[str, Any] = json.loads((out / ARM_VERDICT_FILE).read_text())
    return envelope


def arm_fit_args(
    s: Setup,
    arm: str,
    out: Path,
    archive: Path,
    *,
    primary: Path | None = None,
    clone_archive: Path | None = None,
    phase1_verdict: Path | None = None,
    with_clone_archive: bool = True,
    with_phase1_verdict: bool = True,
) -> list[str]:
    return [
        "fit",
        "--arm",
        arm,
        "--archive",
        str(archive),
        "--calendar",
        str(s.calendar),
        "--out",
        str(out),
        "--primary-run",
        str(s.out if primary is None else primary),
        *(
            ["--clone-archive", str(s.clone_archive if clone_archive is None else clone_archive)]
            if with_clone_archive
            else []
        ),
        *(
            [
                "--phase1-verdict",
                str(s.phase1_verdict if phase1_verdict is None else phase1_verdict),
            ]
            if with_phase1_verdict
            else []
        ),
    ]


def arm_scan_args(index: int, out: Path, archive: Path) -> list[str]:
    return ["scan", "--index", str(index), "--archive", str(archive), "--out", str(out)]


def arm_compose_args(s: Setup, out: Path, *, clone_run: Path | None = None) -> list[str]:
    args = ["compose", "--calendar", str(s.calendar), "--out", str(out)]
    return args if clone_run is None else [*args, "--clone-run", str(clone_run)]


@dataclass
class Arms:
    """The primary run, done, and where each arm runs."""

    s: Setup
    el_archive: Path
    root: Path
    outs: dict[str, Path] = field(default_factory=dict)

    def archive(self, arm: str) -> Path:
        return self.s.archive if arm == OOB else self.el_archive

    def out(self, arm: str) -> Path:
        return self.outs.setdefault(arm, self.root / f"arm_{arm}")

    def fit_args(self, arm: str, **kwargs: Any) -> list[str]:
        archive = kwargs.pop("archive", self.archive(arm))
        out = kwargs.pop("out", self.out(arm))
        return arm_fit_args(self.s, arm, out, archive, **kwargs)

    def scan_args(self, arm: str, index: int, **kwargs: Any) -> list[str]:
        return arm_scan_args(
            index, kwargs.get("out", self.out(arm)), kwargs.get("archive", self.archive(arm))
        )

    def compose_args(self, arm: str, *, clone_run: bool = True) -> list[str]:
        return arm_compose_args(
            self.s, self.out(arm), clone_run=self.s.clone_out if clone_run else None
        )

    def run(self, arm: str) -> dict[str, Any]:
        return run_arm(self.s, arm, self.out(arm), self.archive(arm))

    def fitted(self, arm: str) -> Arms:
        assert adrv.main(self.fit_args(arm)) == 0
        return self

    def scanned(self, arm: str) -> Arms:
        self.fitted(arm)
        for index in range(3):
            assert adrv.main(self.scan_args(arm, index)) == 0
        return self

    @property
    def primary_fit(self) -> Path:
        return run_dir(self.s.out) / FIT_RECORD

    @property
    def primary_verdict(self) -> Path:
        return self.s.out / VERDICT_FILE

    def arm_fit(self, arm: str) -> Path:
        return run_dir(self.out(arm)) / ARM_FIT_RECORD


@pytest.fixture
def arms_setup(
    setup: Setup,  # noqa: F811 -- the primary run's fixture
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Arms]:
    """The primary run through its driver (the main-set clone's first), then each arm's places.

    The error-list arm's cleaning is made first and the Phase-1 verdict names it, as Phase 1's
    driver cleans both arms before its reproduction names them (2026-12-06), so the verdict that
    releases the primary names the cleaning the arm is held to."""
    install_arm_substitutes(monkeypatch, HEAD)
    el_archive = write_error_list_archive(tmp_path / "el")
    setup.name_the_cleaning(el_archive, arm=EL)
    _run_all(setup)
    assert setup.out.joinpath(VERDICT_FILE).exists()
    yield Arms(s=setup, el_archive=el_archive, root=tmp_path)


def _refused(argv: list[str]) -> object:
    """The step's exit: a refusal's message (status 1), or the hold's or §8's status."""
    with pytest.raises(SystemExit) as stopped:
        adrv.main(argv)
    assert stopped.value.code not in (0, None)
    return stopped.value.code


def _stop_at_the_arm_fit(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(scan_module, "fit_holdout_scorer", reached)


def _stop_at_the_arm_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(arms, "scan_and_save_chunks", reached)


def _stop_at_the_first_score(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(run, "load_replicate_field", reached)


def _stop_at_the_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    def reached(*args: Any, **kwargs: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(arms, "compose_arm_field", reached)


# ----------------------------------------------------------------------------- §8's refusal


def grid_window(k: int = 7) -> str:
    """The ``k``-th position of the main set's grid (the fixture's span, read when called), ISO
    8601: a window a refusal can name."""
    return (run.main_set_grid().start + timedelta(seconds=k * STRIDE_SECONDS)).isoformat()


def refusing(arm: str, *, k: int = 7, n_complete: int = 299) -> Callable[..., Any]:
    """A substituted fit or scan that meets a window §8 refuses, raised as
    :class:`ArmWindowFeatures` raises it (that it does is :class:`TestTheArmsWindowFeatures`')."""

    def refuses(*args: Any, **kwargs: Any) -> Any:
        raise ArmWindowLeftShortError(arm, grid_window(k), n_complete, N_SUBPATHS)

    return refuses


def refuse_arm_at_fit(s: Setup, arm: str, out: Path, archive: Path) -> dict[str, Any]:
    """One arm's fit through its driver, refused by §8 at a holdout window; its refusal record."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(scan_module, "fit_holdout_scorer", refusing(arm))
        with pytest.raises(SystemExit) as stopped:
            adrv.main(arm_fit_args(s, arm, out, archive))
    assert stopped.value.code == adrv.ARM_REFUSED
    envelope: dict[str, Any] = json.loads((out / ARM_REFUSAL_FILE).read_text())
    return envelope


# ------------------------------------------------------------------------------- the constants


class TestTheConstants:
    def test_the_three_copies_of_section_8s_arm_names_agree(self) -> None:
        """§8's two arms are named in Phase 3's driver, Phase 5's run and here; the composer reads
        Phase 3's for its rows and this module's for Phase 4's, so they must be one list."""
        from gcpsig.network.phase5_run import ARMS as PHASE5_ARMS
        from gcpsig.supervised.phase3.driver import ARMS as PHASE3_ARMS

        assert (
            SECTION_8_ARMS == PHASE3_ARMS == PHASE5_ARMS == ("out_of_bound_excluded", "error_list")
        )

    def test_the_fork_is_built_at_its_recommended_value(self) -> None:
        """The task's fork (2026-12-05): the arm refits on the primary's draw; the alternative is
        named and refused."""
        assert arms.ARM_HOLDOUT_FIT == "refit"
        assert HOLDOUT_FIT_OPTIONS == ("refit", "reuse_primary")
        arms.require_built_holdout_fit()
        arms.require_built_holdout_fit("refit")
        with pytest.raises(ValueError):
            arms.require_built_holdout_fit("reuse_primary")

    def test_the_fit_files_are_named_apart_from_the_primarys(self) -> None:
        """Neither run's driver reads the other's directory as its own."""
        assert {ARM_FIT_RECORD, ARM_FIT_PICKLE}.isdisjoint({FIT_RECORD, FIT_PICKLE})
        assert ARM_VERDICT_FILE != VERDICT_FILE


# --------------------------------------------------------------------------------- the fit


class TestTheFit:
    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_an_arm_is_refitted_on_the_primarys_draw(self, arms_setup: Arms, arm: str) -> None:
        """Oracle: the primary run's own files, hashed here. The arm's cache file is the primary's
        byte for byte, its fit held out the primary's windows, the substituted fit read that cache
        (a hit) from the arm's own directory with the arm's features, and the record names the
        primary's fit, archive, Phase-1 verdict and clone."""
        a = arms_setup
        FIT_CALLS.clear()
        assert adrv.main(a.fit_args(arm)) == 0
        primary = json.loads(a.primary_fit.read_text())
        record = json.loads(a.arm_fit(arm).read_text())
        key = primary["cache_key"]
        assert key != "0" * 16
        assert (
            cache_path(a.out(arm) / CACHE_DIR, key).read_bytes()
            == cache_path(a.s.out / CACHE_DIR, key).read_bytes()
        )
        held = load_fit(run_dir(a.s.out) / FIT_PICKLE).holdout_window_starts
        assert load_fit(run_dir(a.out(arm)) / ARM_FIT_PICKLE).holdout_window_starts == held
        [(archive, kwargs)] = FIT_CALLS
        assert archive == a.archive(arm)
        assert Path(kwargs["holdout_cache_dir"]) == a.out(arm) / CACHE_DIR
        features = kwargs["features"]
        assert isinstance(features, ArmWindowFeatures)
        assert (features.arm, features.primary_archive, features.arm_archive) == (
            arm,
            Path(primary["archive"]),
            a.archive(arm),
        )
        assert record["arm"] == arm and record["holdout_fit"] == "refit"
        assert record["primary_run"] == str(a.s.out.resolve())
        assert record["primary_archive"] == primary["archive"]
        assert record["archive"] == str(a.archive(arm).resolve())
        assert record["primary_fit_record_sha256"] == _sha256(a.primary_fit)
        for same in (
            "cache_key",
            "n_holdout",
            "n_holdout_signatures_fit",
            "n_holdout_skipped",
            "n_holdout_partial",
            "plan",
            "calendar_sha256",
            "rejected_sha256",
            "clone_archive_seen",
            "phase1_verdict_seen",
            "seed",
            "holdout_fraction",
        ):
            assert record[same] == primary[same], same
        assert record["provenance"]["git_head"] == HEAD
        if arm == EL:
            assert record["error_list_cleaning"]["record_sha256"] == _sha256(
                a.el_archive / CLEAN_RECORD
            )
        else:
            assert record["error_list_cleaning"] is None
        # The clean record the arm's scan and compose hold its archive to: the archive's own, which
        # for the out-of-bound arm is the one the primary's fit read.
        assert record["archive_clean_record_sha256"] == _sha256(a.archive(arm) / CLEAN_RECORD)
        if arm == OOB:
            assert (
                record["archive_clean_record_sha256"]
                == primary["phase1_cleaning_seen"]["record_sha256"]
            )

    def test_a_second_fit_is_refused(self, arms_setup: Arms) -> None:
        arms_setup.fitted(OOB)
        _refused(arms_setup.fit_args(OOB))

    @pytest.mark.parametrize("mark", ["a_miss", "another_key", "other_windows"])
    def test_a_fit_that_did_not_read_the_primarys_draw_writes_nothing(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch, mark: str
    ) -> None:
        """The fit must have read the copied draw: a fit that missed the cache, read another
        address, or held out other windows is refused, each alone and with the primary's count of
        fitted windows, and no record is written, so the arm reads as not fitted."""
        a = arms_setup

        def drew_its_own(archive: Path, start: datetime, end: datetime, **kw: Any) -> HoldoutFit:
            fit = caching_fake_fit(archive, start, end, **kw)
            held = fit.holdout_window_starts
            return HoldoutFit(
                scorer=fit.scorer,
                holdout_window_starts=(
                    tuple(t + timedelta(seconds=STRIDE_SECONDS) for t in held)
                    if mark == "other_windows"
                    else held
                ),
                cache_hit=mark != "a_miss",
                cache_key="0" * 64 if mark == "another_key" else fit.cache_key,
                cache_file=fit.cache_file,
                n_holdout_signatures_fit=fit.n_holdout_signatures_fit,
                n_holdout_skipped_windows=fit.n_holdout_skipped_windows,
                n_holdout_partial_windows=fit.n_holdout_partial_windows,
            )

        monkeypatch.setattr(scan_module, "fit_holdout_scorer", drew_its_own)
        _refused(a.fit_args(OOB))
        assert not a.arm_fit(OOB).exists()

    @pytest.mark.parametrize("count", ["fitted", "split"])
    def test_a_fit_on_another_count_of_holdout_windows_is_refused(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch, count: str
    ) -> None:
        """Which holdout windows are fitted is read on the primary's cells, so the arm's count is
        the primary's; another count means the archive read is not the primary's. So is how the
        holdout's unscored windows split between no feature and partial (review round 13, K2): one
        window moved between the kinds leaves the fitted count alone."""
        a = arms_setup

        def fewer(archive: Path, start: datetime, end: datetime, **kw: Any) -> HoldoutFit:
            fit = caching_fake_fit(archive, start, end, **kw)
            return HoldoutFit(
                scorer=fit.scorer,
                holdout_window_starts=fit.holdout_window_starts,
                cache_hit=fit.cache_hit,
                cache_key=fit.cache_key,
                cache_file=fit.cache_file,
                n_holdout_signatures_fit=fit.n_holdout_signatures_fit - (count == "fitted"),
                n_holdout_skipped_windows=fit.n_holdout_skipped_windows + (count == "split"),
                n_holdout_partial_windows=fit.n_holdout_partial_windows - (count == "split"),
            )

        monkeypatch.setattr(scan_module, "fit_holdout_scorer", fewer)
        _refused(a.fit_args(EL))
        assert not a.arm_fit(EL).exists()

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_a_window_the_arm_leaves_short_refuses_the_arms_fit_and_is_recorded(
        self, arms_setup: Arms, arm: str
    ) -> None:
        """§8: the removal refuses the arm's run. The step exits with §8's own status, writes no
        fit, and records the refusal beside the primary's verdict, as an arm's verdict is tied.

        Oracles: the window and counts the refusal raised; the primary run's verdict and fit
        record, hashed here; the arm's archive and the primary's, resolved here."""
        a = arms_setup
        envelope = refuse_arm_at_fit(a.s, arm, a.out(arm), a.archive(arm))
        assert not a.arm_fit(arm).exists()
        reading = read_arm_refusal(envelope)
        assert (
            reading.arm,
            reading.step,
            reading.block,
            reading.window_start,
            reading.n_complete,
            reading.n_subpaths,
        ) == (arm, "fit", None, grid_window(), 299, 300)
        assert reading.primary_verdict_sha256 == _sha256(a.primary_verdict)
        assert reading.git_commit == reading.primary_git_commit == HEAD
        assert reading.rule == ARM_REFUSAL_RULE
        assert envelope["control_id"] == ARM_REFUSAL_CONTROL_ID
        result = envelope["result"]
        assert result["primary"]["run"] == str(a.s.out.resolve())
        assert result["primary_fit_record_sha256"] == _sha256(a.primary_fit)
        assert result["archive"] == str(a.archive(arm).resolve())
        assert result["primary_archive"] == str(a.s.archive.resolve())
        assert arms.arm_status(a.out(arm))["refused"] is True
        assert not (a.out(arm) / ARM_VERDICT_FILE).exists()


#: Each refusal of the fit before it runs: a name, how the inputs are broken, the exit expected
#: (``None``: a refusal's message, status 1).
_FIT_BREAKS: list[tuple[str, Callable[[Arms, pytest.MonkeyPatch], list[str]], int | None]] = []


_Breaker = Callable[[Arms, pytest.MonkeyPatch], list[str]]


def _fit_break(code: int | None = None) -> Callable[[_Breaker], _Breaker]:
    """Register a breaker under its own name, less the ``_break_`` prefix."""

    def register(fn: _Breaker) -> _Breaker:
        _FIT_BREAKS.append((fn.__name__.removeprefix("_break_"), fn, code))
        return fn

    return register


@_fit_break()
def _break_the_alternative_holdout_fit(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    mp.setattr(arms, "ARM_HOLDOUT_FIT", "reuse_primary")
    return a.fit_args(OOB)


@_fit_break(code=2)
def _break_an_arm_that_is_not_section_8s(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args("strata")


@_fit_break()
def _break_no_primary_run(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    (a.root / "nowhere").mkdir()
    return a.fit_args(OOB, primary=a.root / "nowhere")


@_fit_break()
def _break_the_primary_is_the_clones_run(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(OOB, primary=a.s.clone_out)


@_fit_break()
def _break_the_primary_is_a_dry_run(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d["plan"].update(synthetic_stand_in=True))
    return a.fit_args(OOB)


@_fit_break()
def _break_the_primary_at_another_commit(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d["provenance"].update(git_head="f" * 40))
    return a.fit_args(OOB)


@_fit_break()
def _break_the_primary_on_another_calendar(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d.update(calendar_sha256="0" * 64))
    return a.fit_args(OOB)


@_fit_break()
def _break_the_primary_off_the_main_set(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d["plan"].update(n_days=d["plan"]["n_days"] - 1))
    return a.fit_args(OOB)


@_fit_break()
def _break_a_calendar_that_is_not_the_pinned_one(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    write_calendar(a.s.calendar, EVENTS[:-1], REJECTED)
    return a.fit_args(OOB)


@_fit_break(code=adrv.ORDER_REFUSED)
def _break_no_phase1_verdict(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(OOB, with_phase1_verdict=False)


@_fit_break(code=adrv.ORDER_REFUSED)
def _break_a_phase1_verdict_that_does_not_release(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    path = write_phase1_verdict(a.root / "p1_other" / "v.json", HEAD)
    break_release(path, "a_moved_z")
    return a.fit_args(OOB, phase1_verdict=path)


@_fit_break(code=adrv.ORDER_REFUSED)
def _break_a_phase1_verdict_with_no_release(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    """Check 2 passes there: the registered hold would let it through."""
    path = write_phase1_verdict(a.root / "p1_other" / "v.json", HEAD)
    break_release(path, "no_release")
    return a.fit_args(OOB, phase1_verdict=path)


@_fit_break()
def _break_a_phase1_verdict_that_did_not_release_the_primary(
    a: Arms, mp: pytest.MonkeyPatch
) -> list[str]:
    path = a.root / "p1_other" / "v.json"
    path.parent.mkdir()
    shutil.copy(a.s.phase1_verdict, path)
    _edit(path, lambda d: d.update(notes="another run's verdict"))
    write_release(path)
    return a.fit_args(OOB, phase1_verdict=path)


@_fit_break()
def _break_a_draw_that_is_not_the_main_sets(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d.update(cache_key="0" * 16))
    return a.fit_args(OOB)


@_fit_break()
def _break_the_primarys_draw_gone(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    for p in (a.s.out / CACHE_DIR).glob("*.json"):
        p.unlink()
    return a.fit_args(OOB)


@_fit_break()
def _break_a_cached_draw_that_is_not_the_fits(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    [p] = (a.s.out / CACHE_DIR).glob("*.json")
    _edit(p, lambda d: d.update(holdout_window_starts=d["holdout_window_starts"][1:]))
    return a.fit_args(OOB)


@_fit_break()
def _break_a_draw_count_that_is_not_the_records(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d.update(n_holdout=d["n_holdout"] + 1))
    return a.fit_args(OOB)


@_fit_break()
def _break_the_primarys_directory(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(OOB, out=a.s.out)


@_fit_break()
def _break_no_archive(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(EL, archive=a.root / "no_archive")


@_fit_break()
def _break_the_out_of_bound_arm_on_another_archive(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(OOB, archive=a.el_archive)


@_fit_break()
def _break_the_error_list_arm_on_the_primarys_archive(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(EL, archive=a.s.archive)


@_fit_break()
def _break_the_error_list_arm_on_the_primarys_archive_carrying_a_cleaning_record(
    a: Arms, mp: pytest.MonkeyPatch
) -> list[str]:
    """The primary's archive is the primary's, whatever record it carries: read as the error-list
    arm's, the arm would remove nothing the primary read. (Phase 1's own reader would pass it.)"""
    (a.s.archive / "2000.parquet").write_bytes(b"a year of the primary's archive")
    write_clean_record(a.s.archive)
    assert read_clean_record(a.s.archive, span="archive", git_head=HEAD, arm=EL)
    return a.fit_args(EL, archive=a.s.archive)


@_fit_break()
def _break_an_archive_phase1_did_not_clean(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    (a.el_archive / CLEAN_RECORD).unlink()
    return a.fit_args(EL)


@_fit_break()
def _break_the_primary_cleaning_given_as_the_error_lists(
    a: Arms, mp: pytest.MonkeyPatch
) -> list[str]:
    return a.fit_args(EL, archive=write_error_list_archive(a.root / "primary_clean", arm="primary"))


@_fit_break()
def _break_the_error_list_cleaning_of_the_tuning_set(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(EL, archive=write_error_list_archive(a.root / "tuning", span="tuning"))


@_fit_break()
def _break_the_error_list_cleaning_at_another_commit(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(EL, archive=write_error_list_archive(a.root / "other", git_head="f" * 40))


@_fit_break()
def _break_another_error_list_cleaning(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    """A valid error-list cleaning of the whole span at this commit, as Phase 1's reader passes
    it, but not the one the Phase-1 verdict names for the arm (2026-12-06): its year was cleaned
    to other bytes, so its record is another record."""
    other = a.root / "another_error_list"
    other.mkdir()
    (other / "2000.parquet").write_bytes(b"the error-list arm's year, cleaned otherwise")
    write_clean_record(other)
    assert read_clean_record(other, span="archive", git_head=HEAD, arm=EL)
    return a.fit_args(EL, archive=other)


@_fit_break()
def _break_the_error_list_record_rewritten(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    """The verdict names the record by the sha256 of its bytes: the same record rewritten, its
    fields unchanged and Phase 1's reader passing it, is another record."""
    _edit(a.el_archive / CLEAN_RECORD, lambda d: None)
    assert read_clean_record(a.el_archive, span="archive", git_head=HEAD, arm=EL)
    return a.fit_args(EL)


@_fit_break()
def _break_the_error_list_cleaning_changed_since(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    (a.el_archive / "2000.parquet").write_bytes(b"another year")
    return a.fit_args(EL)


@_fit_break()
def _break_an_error_list_archive_labelled_a_clone(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    (a.el_archive / CLONE_MARKER_NAME).write_text("{}")
    return a.fit_args(EL)


@_fit_break()
def _break_the_primarys_archive_cleaned_again(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    """The out-of-bound arm reads the primary's archive on the primary fit's check of its cleaning:
    the record written again since (the same fields, another layout, a record Phase 1's reader
    still passes) is not the one that fit read."""
    _edit(a.s.archive / CLEAN_RECORD, lambda d: None)
    assert read_clean_record(a.s.archive, span="archive", git_head=HEAD, arm="primary")
    return a.fit_args(OOB)


@_fit_break()
def _break_a_primary_archive_labelled_a_clone(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    (a.s.archive / CLONE_MARKER_NAME).write_text("{}")
    return a.fit_args(OOB)


@_fit_break()
def _break_no_main_set_clone(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    return a.fit_args(OOB, with_clone_archive=False)


@_fit_break()
def _break_a_clone_the_primary_did_not_wait_for(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_fit, lambda d: d["clone_archive_seen"].update(label_sha256="0" * 64))
    return a.fit_args(OOB)


@_fit_break()
def _break_the_primary_not_composed(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    """A refusal under §8 is tied to the primary's verdict, so the arm's fit waits for it."""
    a.primary_verdict.unlink()
    return a.fit_args(OOB)


@_fit_break()
def _break_a_primary_verdict_its_reader_refuses(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_verdict, lambda d: d["result"].update(synthetic_stand_in=True))
    return a.fit_args(OOB)


@_fit_break()
def _break_a_primary_verdict_at_another_commit(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    _edit(a.primary_verdict, lambda d: d.update(git_commit="f" * 40))
    return a.fit_args(EL)


@_fit_break()
def _break_an_arm_refused_already(a: Arms, mp: pytest.MonkeyPatch) -> list[str]:
    """The arm's directory holds §8's refusal, a real one: the arm is not fitted again."""
    mp.setattr(scan_module, "fit_holdout_scorer", refusing(OOB))
    assert _refused(a.fit_args(OOB)) == adrv.ARM_REFUSED
    return a.fit_args(OOB)


def _tree(root: Path) -> dict[str, tuple[int, int]]:
    """Every file under ``root``: its size and its modification time, to the nanosecond."""
    return {
        str(f.relative_to(root)): (f.stat().st_size, f.stat().st_mtime_ns)
        for f in root.rglob("*")
        if f.is_file()
    }


class TestTheFitRefuses:
    """Every refusal before the fit runs, through the driver: the step exits before the fit, and
    the unbroken run reaches it."""

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_the_unbroken_fit_reaches_the_fit(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch, arm: str
    ) -> None:
        _stop_at_the_arm_fit(monkeypatch)
        with pytest.raises(_ReachedError):
            adrv.main(arms_setup.fit_args(arm))

    @pytest.mark.parametrize(
        ("name", "breaker", "code"), _FIT_BREAKS, ids=[name for name, _, _ in _FIT_BREAKS]
    )
    def test_a_broken_input_stops_before_the_fit(
        self,
        arms_setup: Arms,
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        breaker: Callable[[Arms, pytest.MonkeyPatch], list[str]],
        code: int | None,
    ) -> None:
        argv = breaker(arms_setup, monkeypatch)
        _stop_at_the_arm_fit(monkeypatch)
        before = _tree(arms_setup.root)
        got = _refused(argv)
        if code is None:
            assert isinstance(got, str), got
        else:
            assert got == code
        # Refused before anything is written: no record, and not the draw's copy either.
        assert _tree(arms_setup.root) == before

    def test_a_verdict_naming_no_error_list_cleaning_holds_both_arms(
        self,
        setup: Setup,  # noqa: F811 -- the primary run's fixture
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A Phase-1 verdict naming no error-list cleaning, as one written before 2026-12-06 does.
        §11's first condition is on both cleanings (amendment 2026-12-27, second entry), so the hold
        refuses either arm on it, writing nothing; until then the out-of-bound arm, which reads the
        primary's archive, ran. Oracle: the verdict's inputs, read here, name none."""
        install_arm_substitutes(monkeypatch, HEAD)
        _run_all(setup)
        _edit(
            setup.phase1_verdict,
            lambda d: d["result"]["inputs"].pop("error_list_clean_record_sha256"),
        )
        write_release(setup.phase1_verdict)
        inputs = json.loads(setup.phase1_verdict.read_text())["result"]["inputs"]
        assert "error_list_clean_record_sha256" not in inputs and "clean_record_sha256" in inputs
        a = Arms(s=setup, el_archive=write_error_list_archive(tmp_path / "el"), root=tmp_path)
        _stop_at_the_arm_fit(monkeypatch)
        before = _tree(tmp_path)
        for arm in (EL, OOB):
            assert _refused(a.fit_args(arm)) == adrv.ORDER_REFUSED
        assert _tree(tmp_path) == before


# -------------------------------------------------------------------------------- the scan


class TestTheScan:
    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_every_block_is_scanned_with_the_arms_features(
        self, arms_setup: Arms, arm: str
    ) -> None:
        """Oracle: the plan's five chunks (nine days at two a chunk), each scanned once with the
        arm's features, and each block's record naming the arm."""
        a = arms_setup.scanned(arm)
        assert sorted(i for _, i in SCAN_CALLS) == [0, 1, 2, 3, 4]
        assert {(f.arm, f.arm_archive) for f, _ in SCAN_CALLS} == {(arm, a.archive(arm))}
        blocks = sorted(run_dir(a.out(arm)).glob("block_*.json"))
        assert len(blocks) == 3
        assert {json.loads(b.read_text())["arm"] for b in blocks} == {arm}
        assert adrv.main(["status", "--out", str(a.out(arm))]) == 0
        assert arms.arm_status(a.out(arm)) == {
            "arm": arm,
            "fitted": True,
            "chunks_done": 5,
            "chunks": 5,
            "blocks": 3,
            "verdict": False,
            "refused": False,
        }

    def test_the_unbroken_scan_reaches_the_scan(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        a = arms_setup.fitted(EL)
        _stop_at_the_arm_scan(monkeypatch)
        with pytest.raises(_ReachedError):
            adrv.main(a.scan_args(EL, 0))

    @pytest.mark.parametrize(
        "breaker",
        [
            pytest.param(lambda a: a.scan_args(EL, 3), id="a_block_outside_the_plan"),
            pytest.param(lambda a: a.scan_args(EL, 0, archive=a.s.archive), id="another_archive"),
            pytest.param(
                lambda a: (
                    _edit(a.arm_fit(EL), lambda d: d["provenance"].update(git_head="f" * 40)),
                    a.scan_args(EL, 0),
                )[1],
                id="a_fit_at_another_commit",
            ),
            pytest.param(
                lambda a: (
                    _edit(a.arm_fit(EL), lambda d: d.update(holdout_fit="reuse_primary")),
                    a.scan_args(EL, 0),
                )[1],
                id="a_fit_by_the_alternative",
            ),
            pytest.param(lambda a: a.scan_args(OOB, 0), id="an_arm_not_fitted"),
            pytest.param(
                lambda a: a.scan_args(EL, 0, out=a.s.out, archive=a.s.archive),
                id="the_primarys_directory",
            ),
        ],
    )
    def test_a_broken_scan_stops_before_the_scan(
        self,
        arms_setup: Arms,
        monkeypatch: pytest.MonkeyPatch,
        breaker: Callable[[Arms], list[str]],
    ) -> None:
        a = arms_setup.fitted(EL)
        argv = breaker(a)
        _stop_at_the_arm_scan(monkeypatch)
        assert isinstance(_refused(argv), str)

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_an_archive_cleaned_again_since_the_fit_stops_before_the_scan(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch, arm: str
    ) -> None:
        """The scan holds the arm's archive to its fit's by the Phase-1 clean record the fit read,
        not by its path alone: the record written again since (the same fields, another layout)
        is refused, and no chunk is scanned. Mirrors: ``test_the_unbroken_scan_reaches_the_scan``
        and ``test_every_block_is_scanned_with_the_arms_features``."""
        a = arms_setup.fitted(arm)
        _edit(a.archive(arm) / CLEAN_RECORD, lambda d: None)
        _stop_at_the_arm_scan(monkeypatch)
        assert isinstance(_refused(a.scan_args(arm, 0)), str)
        assert not list(run_dir(a.out(arm)).glob("chunk_*"))

    def test_the_primary_driver_finds_no_fit_in_an_arms_directory(self, arms_setup: Arms) -> None:
        a = arms_setup.fitted(OOB)
        with pytest.raises(SystemExit) as stopped:
            drv.main(a.s.scan_args(0, out=a.out(OOB)))
        assert stopped.value.code not in (0, None)

    @pytest.mark.parametrize("workers", [1, 2])
    def test_a_window_the_arm_leaves_short_refuses_the_arms_scan_and_is_recorded(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch, workers: int
    ) -> None:
        """§8: "a window the removal leaves with no complete sub-path refuses the arm's run". The
        block's step exits with §8's status and records the refusal, naming the scan and its block;
        with two workers the refusal crosses the scan's process pool as itself. Oracles: the window
        raised, and the primary verdict's file, hashed here."""
        a = arms_setup.fitted(EL)
        monkeypatch.setattr(scan_run, "_scan_one", refusing(EL, k=11, n_complete=0))
        argv = [*a.scan_args(EL, 1), "--workers", str(workers)]
        assert _refused(argv) == adrv.ARM_REFUSED
        assert not list(run_dir(a.out(EL)).glob("chunk_*"))
        reading = read_arm_refusal(json.loads((a.out(EL) / ARM_REFUSAL_FILE).read_text()))
        assert (reading.arm, reading.step, reading.block) == (EL, "scan", 1)
        assert (reading.window_start, reading.n_complete) == (grid_window(11), 0)
        assert reading.primary_verdict_sha256 == _sha256(a.primary_verdict)


# ------------------------------------------------------------------------------ the compose


class TestTheCompose:
    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_the_arms_verdict_is_its_own_field_beside_the_primarys(
        self, arms_setup: Arms, arm: str
    ) -> None:
        """Oracles: the primary verdict's file, hashed here, for the tie; and the primary's own
        composition (``compose_phase4_anomaly_scan``) of the field formed from the arm's chunks, for
        the §6.6 test and Q the arm's verdict carries. The arm's numbers are not the primary's: its
        scan drew its own scores."""
        a = arms_setup
        envelope = a.run(arm)
        reading = read_arm_verdict(envelope)
        assert reading.arm == arm and reading.git_commit == HEAD
        assert reading.primary_verdict_sha256 == _sha256(a.primary_verdict)
        assert envelope["result"]["primary"]["run"] == str(a.s.out.resolve())
        assert envelope["result"]["sensitivity_arms"] == arms.SENSITIVITY_ARMS_NOT_RERUN
        primary = json.loads(a.primary_verdict.read_text())["result"]
        record = json.loads(a.arm_fit(arm).read_text())
        plan = run.plan_from_record(record)
        field_ = load_replicate_field(
            a.out(arm), run.RUN_REPLICATE, plan.grid, chunk_days=plan.chunk_days
        )
        echo = primary["config_echo"]
        whole = compose_phase4_anomaly_scan(
            field_,
            start_date=plan.grid.start,
            end_date=plan.grid.end,
            events=EVENTS,
            rejected_events=REJECTED,
            synthetic_stand_in=False,
            archive_dir=str(a.archive(arm).resolve()),
            holdout_size=echo["holdout_size"],
            # The echo's counts are the whole grid's; the composer takes the scan's and the
            # holdout's apart (review round 13, K2).
            n_skipped=echo["n_skipped"] - echo["n_holdout_skipped"],
            n_partial=echo["n_partial"] - echo["n_holdout_partial"],
            n_holdout_skipped=echo["n_holdout_skipped"],
            n_holdout_partial=echo["n_holdout_partial"],
        )
        headline = whole.aggregate["headline"]
        assert headline is not None
        assert reading.p_value == headline.p_value
        assert (reading.full_p_value, reading.central_p_value) == (
            headline.full.p_value,
            headline.central.p_value,
        )
        assert (reading.full_statistic, reading.central_statistic) == (
            headline.full.statistic,
            headline.central.statistic,
        )
        assert reading.structure_q == whole.structure_q
        assert reading.structure_q_band == STRUCTURE_Q_BAND == 18.42
        assert envelope["result"]["config_echo"] == json.loads(
            json.dumps(whole.config_echo, default=str)
        )
        # The arm's field is not the primary's: its statistic and Q differ (its p, on nine days'
        # one whole-week shift, can coincide).
        assert reading.full_statistic != primary["aggregate"]["headline"]["full"]["statistic"]
        assert reading.structure_q != primary["structure_q"]
        assert (reading.n_skipped, reading.n_partial) == (echo["n_skipped"], echo["n_partial"])

    def test_compose_arm_field_is_the_primarys_composition_of_the_headline(
        self, arms_setup: Arms
    ) -> None:
        """Oracle: the primary's composer on the same field, its headline, Q, empty days and echo;
        the arm composes the headline alone (§6.6's sensitivity arms are not re-run)."""
        a = arms_setup
        fit_doc = json.loads(run_dir(a.s.out).joinpath(FIT_RECORD).read_text())
        plan = run.plan_from_record(fit_doc)
        field_ = load_replicate_field(
            a.s.out, run.RUN_REPLICATE, plan.grid, chunk_days=plan.chunk_days
        )
        kwargs: dict[str, Any] = {
            "start_date": plan.grid.start,
            "end_date": plan.grid.end,
            "events": EVENTS,
            "rejected_events": REJECTED,
            "archive_dir": "/the/archive",
            "holdout_size": 10,
            "n_skipped": 5,
            "n_partial": 5,
            "n_holdout_skipped": 2,
            "n_holdout_partial": 1,
            "holdout_fraction": 0.1,
            "k_neighbors": 50,
            "seed": 20260504,
        }
        headline, q, empty, echo = compose_arm_field(field_, **kwargs)
        whole = compose_phase4_anomaly_scan(field_, synthetic_stand_in=False, **kwargs)
        assert whole.aggregate["headline"] is not None
        assert _enrichment_values(headline) == _enrichment_values(whole.aggregate["headline"])
        assert (q, empty, echo) == (
            whole.structure_q,
            whole.structure_empty_days,
            whole.config_echo,
        )

    def test_an_arm_field_without_the_null_bars_reading_is_refused(self, arms_setup: Arms) -> None:
        """§8's arms read §4.2's bar as the headline does (amendment 2026-12-08, twenty-seventh
        entry): an arm's composition refuses a field that carries no reading of it. Mirror: the same
        field with its reading composes (above)."""
        fit_doc = json.loads(run_dir(arms_setup.s.out).joinpath(FIT_RECORD).read_text())
        plan = run.plan_from_record(fit_doc)
        field_ = load_replicate_field(
            arms_setup.s.out, run.RUN_REPLICATE, plan.grid, chunk_days=plan.chunk_days
        )
        assert field_.over_null_bar is not None
        kwargs: dict[str, Any] = {
            "start_date": plan.grid.start,
            "end_date": plan.grid.end,
            "events": EVENTS,
            "rejected_events": REJECTED,
            "archive_dir": "/the/archive",
            "holdout_size": 10,
            "n_skipped": 5,
            "n_partial": 5,
            "n_holdout_skipped": 2,
            "n_holdout_partial": 1,
            "holdout_fraction": 0.1,
            "k_neighbors": 50,
            "seed": 20260504,
        }
        compose_arm_field(field_, **kwargs)
        with pytest.raises(ValueError):
            compose_arm_field(dataclasses.replace(field_, over_null_bar=None), **kwargs)

    def test_the_unbroken_compose_reaches_the_first_score(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        a = arms_setup.scanned(OOB)
        _stop_at_the_first_score(monkeypatch)
        with pytest.raises(_ReachedError):
            adrv.main(a.compose_args(OOB))

    @pytest.mark.parametrize(
        "breaker",
        [
            pytest.param(lambda a: a.compose_args(OOB, clone_run=False), id="no_clone_verdict"),
            pytest.param(
                lambda a: (
                    _edit(
                        a.arm_fit(OOB),
                        lambda d: d["clone_archive_seen"].update(label_sha256="0" * 64),
                    ),
                    a.compose_args(OOB),
                )[1],
                id="a_clone_the_arm_did_not_wait_for",
            ),
            pytest.param(
                lambda a: (_gone(a.primary_verdict), a.compose_args(OOB))[1],
                id="no_primary_verdict",
            ),
            pytest.param(
                lambda a: (
                    _edit(a.primary_verdict, lambda d: d["result"].update(synthetic_stand_in=True)),
                    a.compose_args(OOB),
                )[1],
                id="a_primary_verdict_its_reader_refuses",
            ),
            pytest.param(
                lambda a: (
                    _edit(a.primary_verdict, lambda d: d.update(git_commit="f" * 40)),
                    a.compose_args(OOB),
                )[1],
                id="a_primary_verdict_at_another_commit",
            ),
            pytest.param(
                lambda a: (
                    _edit(
                        a.primary_verdict,
                        lambda d: d["result"]["config_echo"].update(archive_dir="/elsewhere"),
                    ),
                    a.compose_args(OOB),
                )[1],
                id="a_primary_verdict_on_another_archive",
            ),
            pytest.param(
                lambda a: (
                    _edit(a.arm_fit(OOB), lambda d: d.update(holdout_fit="reuse_primary")),
                    a.compose_args(OOB),
                )[1],
                id="a_fit_by_the_alternative",
            ),
            pytest.param(
                lambda a: (
                    _edit(a.arm_fit(OOB), lambda d: d.update(arm="strata")),
                    a.compose_args(OOB),
                )[1],
                id="an_arm_that_is_not_section_8s",
            ),
            pytest.param(
                lambda a: (
                    _edit(a.s.archive / CLEAN_RECORD, lambda d: None),
                    a.compose_args(OOB),
                )[1],
                id="the_archive_cleaned_again_since_the_scan",
            ),
        ],
    )
    def test_a_broken_compose_stops_before_the_first_score(
        self,
        arms_setup: Arms,
        monkeypatch: pytest.MonkeyPatch,
        breaker: Callable[[Arms], list[str]],
    ) -> None:
        a = arms_setup.scanned(OOB)
        argv = breaker(a)
        _stop_at_the_first_score(monkeypatch)
        assert isinstance(_refused(argv), str)
        assert not (a.out(OOB) / ARM_VERDICT_FILE).exists()

    def test_counts_that_are_not_the_primarys_stop_before_the_composition(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.6's scored window is read on the primary's cells, so the arm's unscored counts are the
        primary verdict's. A chunk that counts one more is refused; its mirror composes."""
        a = arms_setup.scanned(OOB)
        _stop_at_the_composition(monkeypatch)
        with pytest.raises(_ReachedError):
            adrv.main(a.compose_args(OOB))
        [record] = run_dir(a.out(OOB)).glob("chunk_000.json")
        _edit(record, lambda d: d.update(n_skipped_windows=d["n_skipped_windows"] + 1))
        assert isinstance(_refused(a.compose_args(OOB)), str)

    def test_the_verdict_is_written_once(self, arms_setup: Arms) -> None:
        a = arms_setup
        a.run(OOB)
        assert isinstance(_refused(a.compose_args(OOB)), str)


def _enrichment_values(e: AggregateEnrichment) -> list[object]:
    """Every field of §6.6's result, arrays by their bytes (the dataclass compares by identity)."""
    out: list[object] = []
    for value in (getattr(e, f.name) for f in fields(e)):
        if isinstance(value, AggregateRule):
            out.append(
                [
                    v.tobytes() if isinstance(v, np.ndarray) else v
                    for v in (getattr(value, f.name) for f in fields(value))
                ]
            )
        else:
            out.append(value)
    return out


# -------------------------------------------------------------------------- the verdict's audit


def _arm_envelope(arms_setup: Arms, arm: str = OOB) -> dict[str, Any]:
    return arms_setup.run(arm)


def _min_p_at(d: dict[str, Any], times: float) -> None:
    """Set the arm's min-p to ``times`` the smaller rule's p, every other number consistent.

    Both rules' p are set to 0.2 first, so each multiple is itself a probability and
    ``significant`` is right for it: only §6.6's bound, the smaller rule's p to twice it, is broken.
    """
    enrichment = d["result"]["enrichment"]
    for rule in ("full", "central"):
        enrichment[rule]["p_value"] = 0.2
    enrichment.update(p_value=times * 0.2, significant=False)


#: Every audit of an arm's verdict, as an edit that breaks it (:func:`arm_verdict_failures`).
#: The composer's tests run them through :func:`compose_outcome_report`.
AUDIT_EDITS: list[Any] = [
    pytest.param(lambda d: d.update(control_id="phase4_anomaly_scan"), id="control_id"),
    pytest.param(lambda d: d.update(git_commit="not-a-commit"), id="commit"),
    pytest.param(lambda d: d["result"].update(arm="strata"), id="arm"),
    pytest.param(lambda d: d["result"].update(holdout_fit="reuse_primary"), id="fork"),
    pytest.param(lambda d: d["result"].update(synthetic_stand_in=True), id="synthetic"),
    pytest.param(lambda d: d["result"]["config_echo"].update(pseudorandom_clone=True), id="clone"),
    pytest.param(lambda d: d["result"]["config_echo"].update(k_neighbors=20), id="k"),
    pytest.param(
        lambda d: d["result"]["config_echo"].update(start_date="2000-09-16T00:00:00+00:00"),
        id="span",
    ),
    pytest.param(
        lambda d: d["result"]["config_echo"].update(calendar_sha256="0" * 64),
        id="calendar",
    ),
    pytest.param(
        lambda d: d["result"]["config_echo"].update(
            n_skipped=d["result"]["config_echo"]["n_skipped"] + 1
        ),
        id="counts_off_the_grid",
    ),
    pytest.param(
        lambda d: d["result"]["config_echo"].update(
            n_holdout_partial=d["result"]["config_echo"]["n_holdout_partial"] + 1
        ),
        id="holdout_counts_off_the_grid",
    ),
    pytest.param(lambda d: d["result"]["enrichment"].update(p_value=0.0), id="min_p"),
    pytest.param(
        lambda d: d["result"]["enrichment"].update(
            significant=not d["result"]["enrichment"]["significant"]
        ),
        id="significant",
    ),
    pytest.param(lambda d: d["result"]["enrichment"]["full"].update(p_value=None), id="full_p"),
    pytest.param(
        lambda d: d["result"]["enrichment"]["central"].update(n_events=-1),
        id="central_m",
    ),
    pytest.param(lambda d: _min_p_at(d, 0.5), id="min_p_under_the_smaller_rule"),
    pytest.param(lambda d: _min_p_at(d, 2.5), id="min_p_over_twice_the_smaller_rule"),
    pytest.param(lambda d: d["result"]["enrichment"].update(n_weeks=834), id="weeks"),
    pytest.param(lambda d: d["result"]["enrichment"].update(n_shifts=835), id="shifts"),
    pytest.param(lambda d: d["result"]["enrichment"].pop("n_shifts"), id="no_shifts"),
    pytest.param(lambda d: d["result"].update(structure_q=None), id="q"),
    pytest.param(lambda d: d["result"].update(structure_q_band=18.0), id="band"),
    pytest.param(lambda d: d["result"].update(structure_empty_days=-1), id="empty_days"),
    pytest.param(lambda d: d["result"]["primary"].update(verdict_sha256="xyz"), id="primary_sha"),
    pytest.param(lambda d: d["result"]["primary"].update(git_commit="f" * 40), id="primary_commit"),
    pytest.param(lambda d: d["result"].update(sensitivity_arms=""), id="not_rerun"),
    pytest.param(lambda d: d["result"].pop("enrichment"), id="no_enrichment"),
]


class TestTheVerdictAudit:
    """:func:`arm_verdict_failures`, which the composer and the driver's read-back both call
    (:func:`read_arm_verdict`); its cases through the composer are in
    ``tests/supervised/test_main_set_outcome.py``."""

    def test_the_arms_own_verdict_passes(self, arms_setup: Arms) -> None:
        assert arm_verdict_failures(_arm_envelope(arms_setup)) == []

    @pytest.mark.parametrize("times", [1.0, 1.5, 2.0])
    def test_a_min_p_within_the_rules_bound_passes(self, arms_setup: Arms, times: float) -> None:
        """The mirror of the two ``min_p_…_the_smaller_rule`` edits: from the smaller rule's p to
        twice it, both ends included, the arm reads (§6.6)."""
        envelope = _arm_envelope(arms_setup)
        _min_p_at(envelope, times)
        assert arm_verdict_failures(envelope) == []

    @pytest.mark.parametrize("change", AUDIT_EDITS)
    def test_each_audit_refuses(
        self, arms_setup: Arms, change: Callable[[dict[str, Any]], Any]
    ) -> None:
        envelope = _arm_envelope(arms_setup)
        change(envelope)
        assert arm_verdict_failures(envelope)
        with pytest.raises(ValueError):
            read_arm_verdict(envelope)


# ----------------------------------------------------------------------------- a refused arm


class TestARefusedArm:
    """§8's refusal is the one refusal of an arm that leaves a record; every other writes nothing.

    The substantive refusal is :class:`ArmWindowLeftShortError` (§8: "a window the removal leaves
    with no complete sub-path refuses the arm's run"), the protocol's outcome on these inputs. A
    refusal of an input, commit, directory or order is operational: a correct re-run does not meet
    it, so it writes nothing, including when it is met at the moment a refusal would be recorded."""

    def test_every_later_step_of_a_refused_arm_is_refused_writing_nothing(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """After a scan block's refusal, another block stops before its scan, by the record, and the
        composition before its first score (by the record, and by the refused block's chunks, which
        are missing); their mirrors reach it (:class:`TestTheScan`, :class:`TestTheCompose`). The
        fit's case is :class:`TestTheFitRefuses`' ``an_arm_refused_already``; the composition's by
        the record alone is :meth:`test_a_scanned_arm_holding_a_refusal_is_not_composed`."""
        a = arms_setup.fitted(OOB)
        monkeypatch.setattr(scan_run, "_scan_one", refusing(OOB))
        assert _refused(a.scan_args(OOB, 0)) == adrv.ARM_REFUSED
        before = _tree(a.root)
        _stop_at_the_arm_scan(monkeypatch)
        assert isinstance(_refused(a.scan_args(OOB, 2)), str)
        _stop_at_the_first_score(monkeypatch)
        assert isinstance(_refused(a.compose_args(OOB)), str)
        assert _tree(a.root) == before
        assert not (a.out(OOB) / ARM_VERDICT_FILE).exists()

    def test_a_scanned_arm_holding_a_refusal_is_not_composed(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A refused arm has no result, whatever else holds. A refusal is met before the refusing
        chunk is saved, so a refused arm's composition also lacks a chunk; the record is the guard
        that does not depend on that. A real record of this arm (its fit refused in another
        directory), placed in a fully scanned arm's: the composition stops before its first score.
        Its mirror, the same arm without the record, reaches it
        (:meth:`TestTheCompose.test_the_unbroken_compose_reaches_the_first_score`)."""
        a = arms_setup.scanned(OOB)
        elsewhere = a.root / "refused_elsewhere"
        refuse_arm_at_fit(a.s, OOB, elsewhere, a.archive(OOB))
        shutil.copy(elsewhere / ARM_REFUSAL_FILE, a.out(OOB) / ARM_REFUSAL_FILE)
        _stop_at_the_first_score(monkeypatch)
        assert isinstance(_refused(a.compose_args(OOB)), str)
        assert not (a.out(OOB) / ARM_VERDICT_FILE).exists()

    @pytest.mark.parametrize(
        "kind", ["the_primary_verdict_changed", "the_code_moved", "another_kind_of_refusal"]
    )
    def test_an_operational_refusal_met_at_the_recording_writes_nothing(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch, kind: str
    ) -> None:
        """A refusal under §8 is recorded only beside the primary's verdict as it reads now, by code
        that did not move, and only for §8's rule: a primary verdict changed under the fit, a commit
        moved, or another refusal of the base class (which nothing in Phase 4 raises) exits 1 and
        records nothing. The mirror is the fit's recorded refusal (:class:`TestTheFit`)."""
        a = arms_setup
        if kind == "the_primary_verdict_changed":

            def refuses(*args: Any, **kwargs: Any) -> Any:
                _edit(a.primary_verdict, lambda d: d["result"].update(synthetic_stand_in=True))
                raise ArmWindowLeftShortError(OOB, grid_window(), 299, N_SUBPATHS)

            monkeypatch.setattr(scan_module, "fit_holdout_scorer", refuses)
        elif kind == "the_code_moved":

            def moved(_commit: str, _driver: Path) -> None:
                raise RuntimeError("the code moved")

            monkeypatch.setattr(scan_module, "fit_holdout_scorer", refusing(OOB))
            monkeypatch.setattr(adrv, "unmoved", moved)
        else:

            def another(*args: Any, **kwargs: Any) -> Any:
                raise ArmRunRefusedError("a refusal of another kind")

            monkeypatch.setattr(scan_module, "fit_holdout_scorer", another)
        assert isinstance(_refused(a.fit_args(OOB)), str)
        assert not (a.out(OOB) / ARM_REFUSAL_FILE).exists()
        assert not a.arm_fit(OOB).exists()

    def test_a_record_another_block_landed_first_is_kept(
        self, arms_setup: Arms, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Two blocks of one arm refusing at once: the record that lands first is the arm's, and the
        second block still exits with §8's status. Oracle: the first record's bytes."""
        a = arms_setup.fitted(OOB)
        monkeypatch.setattr(scan_run, "_scan_one", refusing(OOB, k=3))
        assert _refused(a.scan_args(OOB, 0)) == adrv.ARM_REFUSED
        record = a.out(OOB) / ARM_REFUSAL_FILE
        first = record.read_bytes()
        record.unlink()

        def lands_first_then_refuses(chunk: ScanChunk) -> ScanResult:
            record.write_bytes(first)
            raise ArmWindowLeftShortError(OOB, grid_window(5), 1, N_SUBPATHS)

        monkeypatch.setattr(scan_run, "_scan_one", lands_first_then_refuses)
        assert _refused(a.scan_args(OOB, 1)) == adrv.ARM_REFUSED
        assert record.read_bytes() == first
        assert read_arm_refusal(json.loads(first))

    def test_the_refusal_crosses_a_process_boundary_as_itself(self) -> None:
        """The scan's workers send an exception back pickled: §8's refusal must arrive as itself,
        with its fields, or the step cannot record it."""
        refused = ArmWindowLeftShortError(EL, "2000-09-15T00:35:00+00:00", 7, N_SUBPATHS)
        back = pickle.loads(pickle.dumps(refused))
        assert type(back) is ArmWindowLeftShortError
        assert (back.arm, back.window_start, back.n_complete, back.n_subpaths) == (
            EL,
            "2000-09-15T00:35:00+00:00",
            7,
            300,
        )
        assert str(back) == str(refused)


def _refusal_envelope(a: Arms, arm: str = OOB) -> dict[str, Any]:
    return refuse_arm_at_fit(a.s, arm, a.out(arm), a.archive(arm))


#: Every audit of an arm's refusal record, as an edit that breaks it (:func:`arm_refusal_failures`),
#: on the out-of-bound arm's record of a refusal at its fit. The composer's tests run them through
#: :func:`compose_outcome_report`.
REFUSAL_AUDIT_EDITS: list[Any] = [
    pytest.param(lambda d: d.update(control_id=arms.ARM_CONTROL_ID), id="control_id"),
    pytest.param(lambda d: d.update(git_commit="not-a-commit"), id="commit"),
    pytest.param(lambda d: d["result"].update(arm="strata"), id="arm"),
    pytest.param(lambda d: d["result"].update(holdout_fit="reuse_primary"), id="fork"),
    pytest.param(lambda d: d["result"].update(synthetic_stand_in=True), id="synthetic"),
    pytest.param(lambda d: d["result"].update(step="compose"), id="step"),
    pytest.param(lambda d: d["result"].update(block=0), id="a_fit_with_a_block"),
    pytest.param(lambda d: d["result"].update(step="scan"), id="a_scan_with_no_block"),
    pytest.param(lambda d: d["result"].update(window_start="not a time"), id="window"),
    pytest.param(
        lambda d: d["result"].update(window_start=d["result"]["window_start"][:19]),
        id="window_naive",
    ),
    pytest.param(
        lambda d: d["result"].update(
            window_start=(
                datetime.fromisoformat(d["result"]["window_start"]) + timedelta(seconds=1)
            ).isoformat()
        ),
        id="window_off_the_grid",
    ),
    pytest.param(
        lambda d: d["result"].update(window_start="1999-01-01T00:00:00+00:00"),
        id="window_off_the_span",
    ),
    pytest.param(lambda d: d["result"].update(n_complete=N_SUBPATHS), id="nothing_refused"),
    pytest.param(lambda d: d["result"].update(n_complete=-1), id="n_complete"),
    pytest.param(lambda d: d["result"].update(n_subpaths=299), id="n_subpaths"),
    pytest.param(lambda d: d["result"].update(rule=""), id="rule"),
    pytest.param(lambda d: d["result"].update(reason=" "), id="reason"),
    pytest.param(lambda d: d["result"].update(archive="/elsewhere"), id="archive"),
    pytest.param(
        lambda d: d["result"].update(primary_fit_record_sha256="xyz"), id="primary_fit_sha"
    ),
    pytest.param(lambda d: d["result"]["primary"].update(verdict_sha256="xyz"), id="primary_sha"),
    pytest.param(lambda d: d["result"]["primary"].update(git_commit="f" * 40), id="primary_commit"),
]


class TestTheRefusalAudit:
    """:func:`arm_refusal_failures`, which the composer and the step's read-back both call
    (:func:`read_arm_refusal`); its cases through the composer are in
    ``tests/supervised/test_main_set_outcome.py``."""

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_the_arms_own_record_passes(self, arms_setup: Arms, arm: str) -> None:
        assert arm_refusal_failures(_refusal_envelope(arms_setup, arm)) == []

    def test_the_error_list_arm_on_the_primarys_archive_is_refused(self, arms_setup: Arms) -> None:
        envelope = _refusal_envelope(arms_setup, EL)
        envelope["result"]["archive"] = envelope["result"]["primary_archive"]
        assert arm_refusal_failures(envelope)

    @pytest.mark.parametrize("change", REFUSAL_AUDIT_EDITS)
    def test_each_audit_refuses(
        self, arms_setup: Arms, change: Callable[[dict[str, Any]], Any]
    ) -> None:
        envelope = _refusal_envelope(arms_setup)
        change(envelope)
        assert arm_refusal_failures(envelope)
        with pytest.raises(ValueError):
            read_arm_refusal(envelope)

    def test_an_arms_verdict_is_not_a_refusal_nor_a_refusal_a_verdict(
        self, arms_setup: Arms
    ) -> None:
        """Each reader refuses the other's document by its control id."""
        verdict = arms_setup.run(EL)
        refusal = _refusal_envelope(arms_setup, OOB)
        assert arm_refusal_failures(verdict) and arm_verdict_failures(refusal)


# ------------------------------------------------------------------------- the window features


DAY = datetime(2000, 1, 1, tzinfo=timezone.utc)
W = 900


def _feature_archive(
    root: Path,
    *,
    gone: Callable[[pd.Series, pd.Series], pd.Series] | None = None,
    oob: Callable[[pd.Series, pd.Series], pd.Series] | None = None,
) -> Path:
    """One null day, three eggs; rows ``gone`` deleted and rows ``oob`` flagged out of bound, each
    a predicate of (second of the day, egg)."""
    PseudoArchiveEmitter(out_dir=root, egg_ids=(1, 2, 3)).emit(
        DAY.date(), DAY.date(), BinomialNullGenerator(), seed=3
    )
    path = root / "2000.parquet"
    df = pq.read_table(path).to_pandas()
    second = (df["timestamp"] - pd.Timestamp(DAY)).dt.total_seconds().astype(int)
    assert not df["out_of_bound"].any()
    if oob is not None:
        df.loc[oob(second, df["egg_id"]), "out_of_bound"] = True
    if gone is not None:
        df = df.loc[~gone(second, df["egg_id"])]
    pq.write_table(pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False), path)
    return root


def _same(a: object, b: object) -> bool:
    """Whether two window readings agree on the feature: an arm's :class:`ScoredWindow` is read
    for its feature, as the primary path's feature alone is."""
    a = a.feature if isinstance(a, ScoredWindow) else a
    b = b.feature if isinstance(b, ScoredWindow) else b
    if isinstance(a, Unscored) or isinstance(b, Unscored):
        return a is b
    assert isinstance(a, np.ndarray) and isinstance(b, np.ndarray)
    return a.tobytes() == b.tobytes()


class TestTheArmsWindowFeatures:
    """:class:`ArmWindowFeatures` on real windows. Oracle: the primary scan's own feature
    (``_signature_for_window``) on archives edited by hand."""

    def test_an_archive_with_no_out_of_bound_trial_gives_the_primarys_features(
        self, tmp_path: Path
    ) -> None:
        """Window 0 scored, window 1 with no egg (no feature), window 2 short one second
        (partial): the out-of-bound arm with nothing to remove is the primary scan, branch by
        branch."""
        archive = _feature_archive(
            tmp_path / "a",
            gone=lambda s, e: (s // W == 1) | (s == 2 * W + 10),
        )
        features = ArmWindowFeatures(OOB, archive, archive)
        kinds = []
        for k in range(3):
            t = DAY + timedelta(seconds=k * W)
            got = features(t, W)
            assert _same(got, scan_module._signature_for_window(archive, t, W))
            kinds.append(got if isinstance(got, Unscored) else "scored")
        assert kinds == ["scored", Unscored.NO_FEATURE, Unscored.PARTIAL]

    def test_an_identical_error_list_archive_gives_the_primarys_features(
        self, tmp_path: Path
    ) -> None:
        primary = _feature_archive(tmp_path / "p")
        copy = tmp_path / "el"
        shutil.copytree(primary, copy)
        features = ArmWindowFeatures(EL, primary, copy)
        for k in range(2):
            t = DAY + timedelta(seconds=k * W)
            assert _same(features(t, W), scan_module._signature_for_window(primary, t, W))

    def test_the_out_of_bound_arm_removes_the_flagged_trials(self, tmp_path: Path) -> None:
        """Egg 1's trials flagged out of bound in ten seconds of window 0: the arm's feature is the
        primary scan's on an archive with those rows deleted, and not the primary's."""
        flagged = lambda s, e: (s >= 100) & (s < 110) & (e == 1)  # noqa: E731
        primary = _feature_archive(tmp_path / "p", oob=flagged)
        removed = _feature_archive(tmp_path / "r", gone=flagged)
        got = ArmWindowFeatures(OOB, primary, primary)(DAY, W)
        assert _same(got, scan_module._signature_for_window(removed, DAY, W))
        assert not _same(got, scan_module._signature_for_window(primary, DAY, W))
        assert _same(
            got,
            window_feature(build_window(primary, DAY, W).without_out_of_bound(), tau=3, depth=5),
        )

    def test_the_error_list_arm_reads_its_own_trials(self, tmp_path: Path) -> None:
        primary = _feature_archive(tmp_path / "p")
        masked = _feature_archive(tmp_path / "el", gone=lambda s, e: (s < W) & (e == 2))
        got = ArmWindowFeatures(EL, primary, masked)(DAY, W)
        assert _same(got, scan_module._signature_for_window(masked, DAY, W))
        assert not _same(got, scan_module._signature_for_window(primary, DAY, W))

    def test_the_scored_window_is_read_on_the_primarys_cells(self, tmp_path: Path) -> None:
        """§8: the complete sub-path is read on the primary analysis's cells. A window the primary
        leaves partial is partial in the arm even where the arm's archive has every second."""
        primary = _feature_archive(tmp_path / "p", gone=lambda s, e: s == 450)
        whole = _feature_archive(tmp_path / "el")
        assert ArmWindowFeatures(EL, primary, whole)(DAY, W) is Unscored.PARTIAL

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_a_window_the_arm_leaves_short_refuses_the_run(self, tmp_path: Path, arm: str) -> None:
        """§8: a scored window the removal leaves without a complete sub-path refuses the run.
        Every egg's trial in one second is removed: out of bound, or masked by the error list."""
        second = lambda s, e: s == 300  # noqa: E731
        if arm == OOB:
            primary = _feature_archive(tmp_path / "p", oob=second)
            arm_archive = primary
        else:
            primary = _feature_archive(tmp_path / "p")
            arm_archive = _feature_archive(tmp_path / "el", gone=second)
        assert not isinstance(scan_module._signature_for_window(primary, DAY, W), Unscored)
        with pytest.raises(ArmWindowLeftShortError) as refused:
            ArmWindowFeatures(arm, primary, arm_archive)(DAY, W)
        # §5.1's 3-second sub-paths: the one second removed leaves one of the 300 not complete.
        assert isinstance(refused.value, ArmRunRefusedError)
        assert (
            refused.value.arm,
            refused.value.window_start,
            refused.value.n_complete,
            refused.value.n_subpaths,
        ) == (arm, DAY.isoformat(), 299, 300)

    def test_one_egg_removed_in_a_second_leaves_the_window_scored(self, tmp_path: Path) -> None:
        """The mirror: another egg reports in that second, so every sub-path stays complete."""
        primary = _feature_archive(tmp_path / "p", oob=lambda s, e: (s == 300) & (e == 1))
        assert not isinstance(ArmWindowFeatures(OOB, primary, primary)(DAY, W), Unscored)

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_the_null_bar_is_read_on_the_primarys_cells(self, tmp_path: Path, arm: str) -> None:
        """§8: "§4.2's bar [...] read on the primary analysis's cells"; in Phase 4 on each scored
        window (amendment 2026-12-08, twenty-seventh entry). Oracle: the cells counted by hand.
        Three eggs; two of them lose seconds 1 to 600 of window 0, in the arm's trials (out of
        bound, or masked by the error list) or in the primary's.

        - Removed in the arm: the arm's own window is 1,200 of 2,700 cells null, 0.44, over the
          bar; the primary's has none null. The arm reads the primary's: not over.
        - Removed in the primary (both archives, so the arm removes nothing more): the primary's
          window is 0.44 null, and the arm reads it over.
        """
        silent = lambda s, e: (s >= 1) & (s <= 600) & (e != 1)  # noqa: E731
        if arm == OOB:
            primary = _feature_archive(tmp_path / "p", oob=silent)
            arm_archive = primary
        else:
            primary = _feature_archive(tmp_path / "p")
            arm_archive = _feature_archive(tmp_path / "el", gone=silent)
        own = (
            build_window(primary, DAY, W).without_out_of_bound()
            if arm == OOB
            else build_window(arm_archive, DAY, W)
        )
        assert 1 - float(own.coverage) == pytest.approx(1200 / 2700)
        assert exceeds_null_bar(own) and not exceeds_null_bar(build_window(primary, DAY, W))
        got = ArmWindowFeatures(arm, primary, arm_archive)(DAY, W)
        assert isinstance(got, ScoredWindow) and got.over_null_bar is False

        damaged = _feature_archive(tmp_path / "d", gone=silent)
        other = damaged if arm == OOB else _feature_archive(tmp_path / "d_el", gone=silent)
        got = ArmWindowFeatures(arm, damaged, other)(DAY, W)
        assert isinstance(got, ScoredWindow) and got.over_null_bar is True

    @pytest.mark.parametrize(
        ("arm", "same"),
        [(OOB, False), (EL, True), ("strata", True), ("strata", False)],
        ids=["oob_on_another", "el_on_the_primarys", "unknown_same", "unknown_other"],
    )
    def test_an_arm_on_the_wrong_archive_is_refused(
        self, tmp_path: Path, arm: str, same: bool
    ) -> None:
        primary, other = tmp_path / "p", tmp_path / "o"
        with pytest.raises(ValueError):
            ArmWindowFeatures(arm, primary, primary if same else other)


# ---------------------------------------------------------------------------------- the job


def _arms_job_code() -> str:
    return "\n".join(
        ln
        for ln in _ARMS_JOB.read_text(encoding="utf-8").splitlines()
        if not ln.lstrip().startswith("#")
    )


@pytest.fixture
def pinned_arms(tmp_path: Path) -> PinnedJob:
    """The arms job at a stand-in R, as the primary job's tests pin theirs."""
    repo = tmp_path / "repo"
    (repo / "src" / "gcpsig").mkdir(parents=True)
    (repo / "src" / "gcpsig" / "__init__.py").write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "study1_phase4_arms.py").write_text("# stand-in\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    env = {"PATH": SYSTEM_PATH, "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "R"]):
        subprocess.run([*git, *args], env=env, check=True, capture_output=True, timeout=60)
    sha = subprocess.run(
        [*git, "rev-parse", "HEAD"], env=env, check=True, capture_output=True, text=True
    ).stdout.strip()
    text = _ARMS_JOB.read_text(encoding="utf-8")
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


_FIT_ENV = {"PRIMARY_OUTDIR": "/p", "CLONE_ARCHIVE": "/ca", "PHASE1_VERDICT": "/p1"}


class TestTheArmsJob:
    def test_an_unpinned_job_runs_nothing(self, tmp_path: Path) -> None:
        venv = tmp_path / "venv" / "bin"
        venv.mkdir(parents=True)
        marker = tmp_path / "python_ran"
        (venv / "python").write_text(f"#!/bin/sh\ntouch {marker}\n")
        (venv / "python").chmod(0o755)
        (tmp_path / "repo").mkdir()
        done = subprocess.run(
            ["bash", str(_ARMS_JOB)],
            env=_job_env(tmp_path, STEP="fit", ARM=OOB, **_FIT_ENV),
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert done.returncode == 3, done.stderr
        assert not marker.exists()

    def test_the_job_carries_the_guards(self) -> None:
        """The primary job's guards (``tests/controls/test_phase4_run_driver.py``)."""
        code = _arms_job_code()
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
        assert "SCRIPT=scripts/study1_phase4_arms.py" in code
        assert code.index('mkdir -p "$OUTDIR/logs"') < code.index("tee ")

    @pytest.mark.parametrize("arm", SECTION_8_ARMS)
    def test_the_fit_passes_the_arm_and_what_it_waits_for(
        self, pinned_arms: PinnedJob, arm: str
    ) -> None:
        code, calls = pinned_arms.run(STEP="fit", ARM=arm, **_FIT_ENV)
        assert code == 0 and len(calls) == 1
        call = calls[0]
        assert call[1] == "fit"
        for flag, value in (
            ("--arm", arm),
            ("--primary-run", "/p"),
            ("--clone-archive", "/ca"),
            ("--phase1-verdict", "/p1"),
            ("--archive", str(pinned_arms.tmp / "archive")),
            ("--out", str(pinned_arms.tmp / "out")),
        ):
            assert call[call.index(flag) + 1] == value

    @pytest.mark.parametrize("missing", sorted(_FIT_ENV))
    def test_the_fit_runs_nothing_without_what_it_waits_for(
        self, pinned_arms: PinnedJob, missing: str
    ) -> None:
        """Unset, or set but empty, which ``set -u`` passes."""
        unset = {k: v for k, v in _FIT_ENV.items() if k != missing}
        code, calls = pinned_arms.run(STEP="fit", ARM=OOB, **unset)
        assert code != 0 and calls == []
        code, calls = pinned_arms.run(STEP="fit", ARM=OOB, **{**_FIT_ENV, missing: ""})
        assert code != 0 and calls == []

    def test_the_scan_names_its_block(self, pinned_arms: PinnedJob) -> None:
        """As an array subjob, or by ``BLOCK`` where one job scans the whole plan."""
        code, calls = pinned_arms.run(STEP="scan", ARM=EL)
        assert code != 0 and calls == []
        code, calls = pinned_arms.run(STEP="scan", ARM=EL, PBS_ARRAY_INDEX="4", NCPUS="12")
        assert code == 0 and calls[0][1:3] == ["scan", "--index"] and calls[0][3] == "4"
        assert calls[0][calls[0].index("--workers") + 1] == "12"
        assert "--read-by-day" in calls[0]
        code, calls = pinned_arms.run(STEP="scan", ARM=EL, BLOCK="0")
        assert code == 0 and calls[-1][3] == "0"

    def test_the_compose_reads_the_clones_run(self, pinned_arms: PinnedJob) -> None:
        code, calls = pinned_arms.run(STEP="compose", ARM=OOB)
        assert code != 0 and calls == []
        code, calls = pinned_arms.run(STEP="compose", ARM=OOB, CLONE_OUTDIR="/c")
        assert code == 0 and calls[0][1] == "compose"
        assert calls[0][calls[0].index("--clone-run") + 1] == "/c"

    @pytest.mark.parametrize(
        "env",
        [
            {"STEP": "fit", "ARM": "strata", **_FIT_ENV},
            {"STEP": "fit", **_FIT_ENV},
            {"STEP": "clone", "ARM": OOB},
            {"ARM": OOB},
        ],
        ids=["another_arm", "no_arm", "another_step", "no_step"],
    )
    def test_a_step_without_what_it_needs_runs_nothing(
        self, pinned_arms: PinnedJob, env: dict[str, str]
    ) -> None:
        code, calls = pinned_arms.run(**env)
        assert code != 0 and calls == []

    def test_the_header_prices_both_options_from_the_recorded_costs(self) -> None:
        """Oracle: the per-window costs in ``docs/phase4_diagnostics.md``'s 2026-09-26 third entry
        (read from the document's table and text, §2.8) and the main set's 5,844 days, scaled here.
        The header's core-hours for each option are these to the hour."""
        diag = (_ROOT / "docs" / "phase4_diagnostics.md").read_text(encoding="utf-8")
        entry = diag[diag.index("## 2026-09-26 (third entry)") :]
        entry = entry[: entry.index("\n## ", 1)]
        fit_s = float(entry.split("`fit_holdout_scorer`, per holdout window (201) | ")[1][:4])
        scan_s = float(entry.split("`run_scan`, per window, one day (286 windows) | ")[1][:4])
        assert (fit_s, scan_s) == (0.54, 0.90)
        assert "0.415 s per query" in entry
        knn_s = 0.415
        from gcpsig.config import MAIN_SET

        days = (MAIN_SET[1] - MAIN_SET[0]).days + 1
        assert days == 5844
        positions = days * 86_400 // 300
        holdout, scanned = positions * 0.1, positions * 0.9
        fit_h = holdout * fit_s / 3600
        scan_h = scanned * (scan_s + knn_s) / 3600
        el_fit_h = holdout * 2 * fit_s / 3600
        el_scan_h = scanned * (2 * scan_s + knn_s) / 3600
        header = _ARMS_JOB.read_text(encoding="utf-8")
        refit_oob, reuse_oob = round(fit_h + scan_h), round(scan_h)
        refit_el, reuse_el = round(el_fit_h + el_scan_h), round(el_scan_h)
        assert (refit_oob, reuse_oob, refit_el, reuse_el) == (579, 553, 982, 932)
        dash = "\N{EN DASH}"
        for figure in (
            f"≈{refit_oob} core-h",
            f"≈{reuse_oob} core-h",
            f"≈{refit_oob}{dash}{refit_el} core-h",
            f"≈{reuse_oob}{dash}{reuse_el} core-h",
        ):
            assert figure in header
        assert "1,683,072 grid positions" in header and f"{positions:,}" == "1,683,072"
        for option in HOLDOUT_FIT_OPTIONS:
            assert f'"{option}"' in header
