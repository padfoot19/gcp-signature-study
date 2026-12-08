r"""The §6.6 Phase-4 run on the main set, in steps: fit once, scan in chunks, compose the verdict.

Why this exists
---------------
:func:`~gcpsig.controls.runners.phase4_anomaly_scan.run_phase4_anomaly_scan` fits and scans in one
process. A full-archive scan was priced at about 560 core-hours, so "the scan must run as
date-range blocks on one fitted scorer" (``docs/phase4_diagnostics.md`` 2026-09-26, third entry).
§6.8.5's real-scan replicates already run that way (:mod:`gcpsig.controls.phase4_scan_run`), but
their path ends in a field and no §6.6 verdict. This module is the real run's path: it reuses
§6.8.5's chunk machinery unchanged and composes the chunks' field through the runner's own
:func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan`, so its verdict is
the one the one-process runner writes (tested on a small archive).

Steps (``scripts/study1_phase4_run.py``)
-----------------------------------------
1. :func:`fit_run` — the inputs checked as the runner checks them
   (:func:`~gcpsig.controls.runners.phase4_anomaly_scan.check_phase4_inputs`), before the fit: a real
   run off the main set, or on another calendar, is refused there, and so is a real run without a
   reproduced Phase-1 verdict (the Phase-1 hold, below). Then the scorer is fitted once on the
   uniform 10% holdout at the production defaults, and the fit and its record are written once.
2. :func:`scan_block` — one array task: a block of the plan's date-range chunks scored on that one
   fit, each chunk saved with its own record as it finishes
   (:func:`~gcpsig.controls.phase4_scan_run.scan_and_save_chunks`), so a resubmitted block scans only
   what is missing. A chunk over ``[s, e + 600 s)`` scores exactly the windows starting in
   ``[s, e)``, so the chunks concatenate to the whole scan, byte for byte (tested there).
3. :func:`compose_run` — the fit's record and every chunk's read, all naming the composing commit and
   the fit's archive; the two unscored counts over the whole grid, the chunks' sums and the holdout's
   from the fit's record; the field formed from the
   chunks (:func:`~gcpsig.controls.phase4_scan_run.load_replicate_field`); the §6.6 test, its three
   sensitivity arms, Outcome 5's Q and the seasonal amplitude run by the runner's composition, which
   checks the inputs again. :func:`write_run_verdict` writes it once.
4. :func:`read_phase4_verdict` — the post-lock assembly's reading of a real verdict: its registered
   constants, its span and its calendar audited, the two counts accounted for, and the two values
   the outcome assembly reads (``OutcomeInputs.phase4_enrichment`` and
   ``phase4_event_independent_anomalies``) re-derived from the numbers the verdict records.

Layout under the run's directory ``out_dir``: ``cache/`` (the holdout draw),
``rep00/fit.pkl`` and ``rep00/fit.json``, ``rep00/chunk_NNN.parquet`` with ``rep00/chunk_NNN.json``,
``rep00/block_II_<stamp>.json``, and the verdict ``phase4_anomaly_scan.json``. The run is the one
replicate, 0, of its own scan directory, so §6.8.5's chunk functions read and write it unchanged.

The main-set clone's run, and the order
---------------------------------------
The Lock-in clause (amendment 2026-11-13, fourth entry): "The first read of the main set's files
after K builds a pseudorandom clone of the main set and pushes it through the Phase-4 scan (§6.8 item
5 (a-iv)). The real scan's result is read after it." The clone's run is these steps on the clone
(the owner's decision of 2026-11-28, ``s1-phase4-pseudorandom-arms``):

0. :func:`build_main_set_clone` — the main set's daily files cloned by §6.8.1's construction
   (:func:`~gcpsig.controls.pseudorandom_clone.clone_archive`, replicate
   :data:`MAIN_SET_CLONE_REPLICATE`), cleaned as the archive is, and the cleaned directory labelled
   (:data:`~gcpsig.controls.pseudorandom_clone.CLONE_MARKER_NAME`) before the cleaning writes a file.
1. :func:`fit_run` on a plan of the third kind (``pseudorandom_clone``), which reads the main set and
   the registered calendar as a real run does; it refuses an archive that is not the main-set
   clone's (:func:`read_clone_label`), as a real run refuses one that is.
2. :func:`scan_block`, unchanged.
3. :func:`compose_clone_run` — :func:`compose_run`'s records, chunks and composition, its echo's
   ``pseudorandom_clone`` ``True``; then the single-replicate Q read against 18.42 and (c)'s
   diurnality measured on the field. :func:`write_clone_verdict` writes it under its own control id,
   :data:`CLONE_CONTROL_ID`, and :func:`read_clone_verdict` reads it.

The real run's :func:`fit_run` refuses, before it fits, unless the main-set clone's archive is built
at the same commit (``clone_archive``, read by :func:`read_clone_label`), and records which clone it
saw. Its :func:`compose_run` then refuses, before it reads a score, unless the clone's verdict admits
it (:func:`require_clone_verdict`): the clone's, at the same commit, on the main set and the
registered calendar, of another archive, and the clone the fit saw. So a clone verdict cannot pass for the real one (its control
id, its echo and its archive's label are each refused there) and the real one cannot pass for the
clone's.

The Phase-1 hold
----------------
``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold". The real run's :func:`fit_run`, its
first read of the archive, refuses before it touches the archive unless it is given a Phase-1
verdict that releases it (:func:`gcpsig.acquisition.phase1_run.require_reproduced`: reproduced, at
the same commit, on an archive covering the main set), and records the verdict it saw. Only the
real run waits: the main-set clone's run takes no verdict, since the protocol builds the clone and
pushes it through the scan before §11's check 2 reads the archive (amendment 2026-11-29, eighth
entry), and neither does a dry run.

The real run's verdict names the Phase-1 verdict its fit was released on, as Phases 3 and 5 name
theirs: :func:`write_run_verdict` writes the fit's record of it beside the envelope's fields, as
``phase1_verdict`` (its path, sha256, commit and span), and :func:`read_phase4_verdict` refuses a
real verdict without one, or naming another commit than its own. The main-set outcome composer then
holds it to the Phase-1 verdict it is given, by sha256, as it holds Phases 3 and 5 (2026-12-06,
``s1-phase4-run-driver``). Beside it the verdict names the cleaning its fit read, by its clean
record's sha256 (``phase1_cleaning``, ``{"primary": ...}``, the fit record's
``phase1_cleaning_seen``), which the reader requires too and the composer holds to the cleaning
the Phase-1 verdict names, as it holds Phases 3 and 5's (2026-12-06). The two fields are the real
run's alone: the dry run's verdict, the clone's, the one-process runner's and §6.8.5's control's
are written as before.

The archive's cleaning
----------------------
A real run's :func:`fit_run` reads its archive as Phase 1 reads the archive it reproduces on: Phase
1's primary cleaning of the whole span (:func:`gcpsig.acquisition.phase1_run.clean_span`,
``span="archive"``, ``arm="primary"``), at the same commit, its parquet the parquet its record lists
by sha256 (:func:`gcpsig.acquisition.phase1_run.read_clean_record`). Its record must be the one the
Phase-1 verdict that released the run names by sha256 (``clean_record_sha256``, which Phase 1 writes
beside its reproduction), so the fit reads the very cleaning Phase 1 reproduced on, and not another
valid one (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`, the reading the real Phase-3
and Phase-5 runs make too). It refuses any other before it fits, after the clone it waits for, and
records the cleaning's record by sha256. The scan and compose steps then hold the archive to
the fit's by path and by that record's sha256 (:func:`_require_the_cleaning_read`), so an archive
cleaned again or replaced under the same path between the steps is refused. §8's out-of-bound arm
reads the primary's archive (:mod:`gcpsig.controls.phase4_arms`), so it reads a checked one, and
holds it to the record the primary's fit read.

What this does not check
------------------------
Which cleaning ran, beyond its record: the parquet are hashed against the record at the fit alone;
the steps after it compare the record's sha256, not the parquet's, so a parquet rewritten between the
steps under an unchanged record is not seen. The runner's own archive is a path, as before (its
``synthetic_stand_in`` flag is self-declared). The clone's label is the clone step's: a clone cleaned by hand, unlabelled, is
refused by a real run's fit for want of Phase 1's cleaning record, not for being a clone. And the
order checked is this driver's: the clone built before the real fit,
and its scan recorded before the real scan's result is read (the owner's decision on the clone-arm
build's second question, 2026-11-28). The real archive's own cleaning is outside this driver; since
2026-11-29 the Phase-1 driver's whole-span cleaning (:func:`gcpsig.acquisition.phase1_run.
clean_span`) refuses until :func:`read_clone_label` admits the clone at the same commit, and, since
review round 11 (F-S-B), until the clone is of the main set as fetched: the days it drew, read from
its own label in its raw directory at the path recorded when it was built, are exactly the main-set
days the fetch manifest records as fetched. That raw directory is therefore kept where it was
built until the whole span is cleaned (:func:`build_main_set_clone`). That the
clone's build was the very first read of the main set's files after K is checked only so far as
these two drivers go: a read outside them is not seen.

References
----------
- ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, 2026-10-02, 2026-10-10, 2026-11-15 and
  2026-11-27, second entry), §6.8 item 5 (a-iv) and (c), §2.2, §4.3, §7.4 Outcome 5, the Lock-in
  clause, Appendix A ("§6.8.5 main-set clone through the scan").
- ``docs/amendments.md`` 2026-10-02 (K2: the real verdict is read after lock-in; K4: the span);
  2026-11-10 (fifth entry: the clone); 2026-11-13 (fourth entry: the main-set clone through the scan
  after K, labelled by its directory).
- ``docs/phase4_diagnostics.md`` 2026-09-26 (third entry: the per-window costs that size the
  chunks).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, TypeGuard

from gcpsig.acquisition.clean import clean_archive
from gcpsig.anomaly import scan as scan_module
from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    SHIFT_DAYS,
    STRUCTURE_Q_BAND,
    AggregateScoreField,
    EventWindow,
)
from gcpsig.anomaly.scan import HOLDOUT_FRACTION, STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.anomaly.score import K_NEIGHBORS
from gcpsig.audit.post_lock_freeze import commit_chain_failures
from gcpsig.config import MAIN_SET as MAIN_SET
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_scan_run import (
    CHUNKS_PER_BLOCK,
    FIT_RECORD,
    SCAN_CHUNK_DAYS,
    ScanBlock,
    ScanChunk,
    block_record_name,
    chunk_path,
    chunk_record_path,
    load_fit,
    load_replicate_field,
    read_record,
    recorded_chunks,
    replicate_dir,
    save_fit,
    scan_and_save_chunks,
    scan_blocks,
    scan_chunks,
    write_exclusive,
)
from gcpsig.controls.pseudorandom_clone import (
    CLONE_MARKER_NAME,
    CLONE_STREAM,
    CloneReport,
    clone_archive,
)
from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    VerdictPayload,
    run_provenance,
    write_verdict,
)
from gcpsig.controls.runners.phase4_anomaly_scan import (
    ARMS,
    CONTROL_ID,
    PREREGISTERED_ECHO,
    Phase4AnomalyScanResult,
    check_phase4_inputs,
    compose_phase4_anomaly_scan,
    write_phase4_anomaly_scan_verdict,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    FIDELITY_SINGLE_BAND,
    DiurnalityResult,
    diurnality_from_field,
    events_digest,
    load_calendar,
    load_main_set_calendar,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_CALENDAR_SHA256 as PHASE4_CALENDAR_SHA256,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_REJECTED_SHA256 as PHASE4_REJECTED_SHA256,
)

#: The run is replicate 0 of its own scan directory, so §6.8.5's chunk functions serve it unchanged.
RUN_REPLICATE: Final[int] = 0
#: The fitted scorer, pickled beside its record.
FIT_PICKLE: Final[str] = "fit.pkl"
#: The holdout draw's cache, under the run's directory.
CACHE_DIR: Final[str] = "cache"
#: The verdict the outcome assembly reads, under the run's directory.
VERDICT_FILE: Final[str] = f"{CONTROL_ID}.json"
#: Grid positions at the span's end whose 900-s window would overrun it: never scored, never held
#: out, never counted (§6.6, "the last grid positions").
END_POSITIONS: Final[int] = WINDOW_SECONDS // STRIDE_SECONDS - 1

#: The main-set clone's scan verdict (§6.8 item 5 (a-iv)), under the clone run's directory. Its
#: control id is its own, so the real verdict's reading refuses it at its first check, and the real
#: run's composition takes no verdict but one of these as the clone's.
CLONE_CONTROL_ID: Final[str] = "phase4_pseudorandom_clone"
CLONE_VERDICT_FILE: Final[str] = f"{CLONE_CONTROL_ID}.json"
#: The one main-set clone is replicate 0 of the clone stream, over the main set's days. A clone's
#: values are seeded by the project's seed, the stream, the replicate and the day
#: (:func:`gcpsig.controls.pseudorandom_clone.clone_draws`), and §6.8.1's replicates draw the tuning
#: set's days, so no day's values are drawn for both. Fixed, and checked at the clone run's fit: a run
#: on another replicate would be a second clone to choose a reading from.
MAIN_SET_CLONE_REPLICATE: Final[int] = 0
#: The clone stream's name, as the clone's own label writes it.
CLONE_STREAM_NAME: Final[str] = "".join(chr(code) for code in CLONE_STREAM)
#: What the label of the clone's cleaned directory says it is.
_CLONE_ARCHIVE_WHAT: Final[str] = (
    "The main set's pseudorandom clone, cleaned as the archive is cleaned (pre-registration §6.8 "
    "item 5 (a-iv), the Lock-in clause). Each trial value is a draw from a seeded generator. This is "
    "not GCP data."
)
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Phase4RunPlan:
    """A run's span, kind and chunking, fixed at the fit and read back by every later step.

    ``chunk_days`` and ``per_block`` lay out the work only: the chunks concatenate to the whole scan
    byte for byte, so they change no score.

    The run is one of three kinds (:attr:`kind`): **real**, the main set's archive after lock-in; the
    **pseudorandom clone**'s, the main set's clone pushed through the scan after K and before the
    real scan's result is read (§6.8 item 5 (a-iv)), which reads the main set and the registered
    calendar as a real run does; and a **dry run** (``synthetic_stand_in``), any synthetic archive,
    span and calendar.

    Raises
    ------
    TypeError
        If ``synthetic_stand_in`` or ``pseudorandom_clone`` is not a ``bool``.
    ValueError
        If both are set, or ``chunk_days`` or ``per_block`` is not positive.
    """

    grid: ControlGrid
    synthetic_stand_in: bool
    chunk_days: int = SCAN_CHUNK_DAYS
    per_block: int = CHUNKS_PER_BLOCK
    pseudorandom_clone: bool = False

    def __post_init__(self) -> None:
        """Validate the kind and the chunking."""
        for flag in ("synthetic_stand_in", "pseudorandom_clone"):
            if type(getattr(self, flag)) is not bool:
                raise TypeError(f"{flag} must be a bool; got {getattr(self, flag)!r}")
        if self.synthetic_stand_in and self.pseudorandom_clone:
            raise ValueError(
                "a run is a dry run or the main set's clone, not both: the clone run reads the main "
                "set and the registered calendar"
            )
        for name in ("chunk_days", "per_block"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive int; got {value!r}")

    @property
    def kind(self) -> str:
        """``"real"``, ``"pseudorandom_clone"`` or ``"synthetic_stand_in"``."""
        if self.pseudorandom_clone:
            return "pseudorandom_clone"
        return "synthetic_stand_in" if self.synthetic_stand_in else "real"

    def chunks(self) -> list[ScanChunk]:
        """Return the run's date-range chunks."""
        return scan_chunks(self.grid, chunk_days=self.chunk_days)

    def blocks(self) -> list[ScanBlock]:
        """Return the scan array's table: the chunks in runs of ``per_block``."""
        return scan_blocks(
            self.grid, (RUN_REPLICATE,), chunk_days=self.chunk_days, per_block=self.per_block
        )


def main_set_grid() -> ControlGrid:
    """Return the main set's grid (§4.3): ``MAIN_SET``'s first day for all its days."""
    start = datetime(MAIN_SET[0].year, MAIN_SET[0].month, MAIN_SET[0].day, tzinfo=timezone.utc)
    return ControlGrid(start, (MAIN_SET[1] - MAIN_SET[0]).days + 1)


def whole_weeks(grid: ControlGrid) -> int:
    """Return the whole weeks of §6.6's shift circle on ``grid``.

    The span's days are padded at the end to whole weeks, and §6.6's null is every one of the
    ``W - 1`` shifts: the main set's 5,844 days and one padding day make 835 weeks and 834 shifts
    (§6.6, amendment 2026-11-15). The reader's own count, from the span, so that it audits the
    group :func:`~gcpsig.anomaly.enrichment.aggregate_enrichment` reports rather than repeats it.
    """
    return -(-grid.n_days // SHIFT_DAYS)


def run_dir(out_dir: Path) -> Path:
    """Return the directory that holds the run's fit and chunks."""
    return replicate_dir(out_dir, RUN_REPLICATE)


def load_run_calendar(
    path: Path, *, synthetic_stand_in: bool
) -> tuple[list[EventWindow], list[EventWindow]]:
    """Read a run's accepted and Include-rejected events from a calendar file.

    A real run reads the pinned main-set calendar
    (:func:`~gcpsig.controls.runners.phase4_enrichment_control.load_main_set_calendar`, which refuses any file but
    the pinned one and any events but the registered calendar); its rejected events are the same
    file's. A dry run reads any calendar file.

    Raises
    ------
    ValueError
        For a real run, if the file is not the pinned main-set calendar.
    """
    if synthetic_stand_in:
        return load_calendar(path)
    events = load_main_set_calendar(path)
    _, rejected = load_calendar(path)
    return events, rejected


def plan_record(plan: Phase4RunPlan) -> dict[str, Any]:
    """Return the plan as the fit record carries it."""
    return {
        "start": plan.grid.start.isoformat(),
        "n_days": plan.grid.n_days,
        "synthetic_stand_in": plan.synthetic_stand_in,
        "pseudorandom_clone": plan.pseudorandom_clone,
        "chunk_days": plan.chunk_days,
        "per_block": plan.per_block,
    }


def plan_from_record(doc: Mapping[str, Any]) -> Phase4RunPlan:
    """Rebuild the plan a fit record carries.

    Raises
    ------
    ValueError
        If the record has no plan, or its plan is malformed or names two kinds.
    """
    raw = doc.get("plan")
    if not isinstance(raw, dict):
        raise ValueError("the fit record carries no plan")
    try:
        grid = ControlGrid(datetime.fromisoformat(raw["start"]), raw["n_days"])
        return Phase4RunPlan(
            grid=grid,
            synthetic_stand_in=raw["synthetic_stand_in"],
            chunk_days=raw["chunk_days"],
            per_block=raw["per_block"],
            pseudorandom_clone=raw["pseudorandom_clone"],
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"the fit record's plan is malformed: {raw!r}") from exc


def read_fit_record(out_dir: Path) -> dict[str, Any]:
    """Return the run's fit record.

    Raises
    ------
    FileNotFoundError
        If the run is not fitted: no record, or a record with no fit beside it.
    """
    rep = run_dir(out_dir)
    if not (rep / FIT_RECORD).exists() or not (rep / FIT_PICKLE).exists():
        raise FileNotFoundError(f"the run in {out_dir} is not fitted")
    return read_record(rep / FIT_RECORD)


def _write_json(path: Path, doc: Mapping[str, Any]) -> None:
    write_exclusive(path, json.dumps(doc, indent=1, default=str).encode("utf-8"))


def _no_check() -> None:
    return None


# ------------------------------------------------------------------------------ the main-set clone


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _parquet_digests(archive: Path) -> dict[str, str]:
    return {p.name: _sha256(p) for p in sorted(archive.glob("*.parquet"))}


def _clone_archive_label(
    report: CloneReport,
    *,
    complete: bool,
    git_head: str,
    clone_label_sha256: str,
    parquet: Mapping[str, str],
) -> dict[str, Any]:
    return {
        "what": _CLONE_ARCHIVE_WHAT,
        "complete": complete,
        "git_head": git_head,
        "seed": report.seed,
        "stream": CLONE_STREAM_NAME,
        "replicate": report.replicate,
        "first_day": report.first_day.isoformat(),
        "last_day": report.last_day.isoformat(),
        "n_files": len(report.files),
        "n_values": report.n_values,
        "mean": report.mean if report.n_values else None,
        "chi2": report.chi2,
        "clone_directory": str(report.directory.resolve()),
        "clone_label_sha256": clone_label_sha256,
        "parquet_sha256": dict(parquet),
    }


def _write_label(path: Path, doc: Mapping[str, Any]) -> None:
    """Write a label whole: to a sibling first, then moved over the one there."""
    staged = path.with_name(f".{path.name}.partial")
    staged.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    staged.replace(path)


def build_main_set_clone(
    raw_dir: Path,
    clone_dir: Path,
    archive_dir: Path,
    *,
    git_head: str,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Clone the main set's daily files, clean the clone as the archive is cleaned, and label it.

    §6.8 item 5 (a-iv) and the Lock-in clause: "The first read of the main set's files after K builds
    a pseudorandom clone of the main set and pushes it through the Phase-4 scan." The clone is
    §6.8.1's construction (:func:`~gcpsig.controls.pseudorandom_clone.clone_archive`) over the main
    set's days, :data:`MAIN_SET_CLONE_REPLICATE` of the clone stream, written to ``clone_dir`` and
    labelled there by the clone itself; it is then cleaned into ``archive_dir`` by the archive's own
    cleaning (:func:`~gcpsig.acquisition.clean.clean_archive`, §4.2's error list), the directory the
    clone run's fit reads. ``clone_dir`` is kept where it is: the cleaned directory's label records
    its absolute path, and Phase 1's whole-span cleaning reads the days the clone drew from the
    label there (:func:`gcpsig.acquisition.phase1_run.clean_span`), refusing without it.

    The cleaned directory is labelled too, by :data:`~gcpsig.controls.pseudorandom_clone.
    CLONE_MARKER_NAME`, since the cleaning keeps nothing of its source: the label is written before
    the cleaning writes a file, saying ``"complete": false``, so a directory holding the clone's
    parquet always says what it is, and the real run's fit refuses it. After the cleaning, and after
    ``before_record`` (the driver's check that its code did not move), the label is rewritten whole
    with ``"complete": true``, the commit, the clone's seed, stream, replicate, days, mean and χ²
    (§6.8.1 reports each clone's), and the sha256 of every parquet file beside it, which the clone
    run's fit checks (:func:`read_clone_label`).

    Raises
    ------
    ValueError
        If ``archive_dir`` holds anything or is ``clone_dir``; or as
        :func:`~gcpsig.controls.pseudorandom_clone.clone_archive` refuses (``clone_dir`` holds
        files, the main set has no daily file in ``raw_dir``, a source is not well formed).
    CloneVerificationError
        If a clone file reads back wrong (the clone's own check).
    """
    first, last = MAIN_SET
    clone, archive = Path(clone_dir), Path(archive_dir)
    if archive.exists() and any(archive.iterdir()):
        raise ValueError(
            f"{archive} holds files already; the clone is cleaned into a new directory"
        )
    if archive.resolve() == clone.resolve():
        raise ValueError(f"the clone and its cleaning are one directory, {archive}")
    report = clone_archive(
        raw_dir, clone, first_day=first, last_day=last, replicate=MAIN_SET_CLONE_REPLICATE
    )
    clone_label_sha256 = _sha256(clone / CLONE_MARKER_NAME)
    archive.mkdir(parents=True, exist_ok=True)
    label = archive / CLONE_MARKER_NAME
    _write_label(
        label,
        _clone_archive_label(
            report,
            complete=False,
            git_head=git_head,
            clone_label_sha256=clone_label_sha256,
            parquet={},
        ),
    )
    clean_archive(clone, archive)
    before_record()
    doc = _clone_archive_label(
        report,
        complete=True,
        git_head=git_head,
        clone_label_sha256=clone_label_sha256,
        parquet=_parquet_digests(archive),
    )
    _write_label(label, doc)
    return doc


def _clone_identity_failures(doc: Mapping[str, Any]) -> list[str]:
    """Return each way ``doc`` does not name the one main-set clone.

    That clone has the project's seed, the clone stream, replicate
    :data:`MAIN_SET_CLONE_REPLICATE`, and the main set's first and last days.
    """
    expected: dict[str, object] = {
        "seed": int(RNG_SEED),
        "stream": CLONE_STREAM_NAME,
        "replicate": MAIN_SET_CLONE_REPLICATE,
        "first_day": MAIN_SET[0].isoformat(),
        "last_day": MAIN_SET[1].isoformat(),
    }
    return [
        f"the clone's {key} is {doc.get(key)!r}, not the main-set clone's {value!r}"
        for key, value in expected.items()
        if doc.get(key) != value or type(doc.get(key)) is not type(value)
    ]


def read_clone_label(archive_dir: Path, *, git_head: str) -> dict[str, Any]:
    """Return the label of the main-set clone's cleaned archive, refusing it unless it is that clone.

    The label is :func:`build_main_set_clone`'s: complete, written at ``git_head`` (the clone run's
    commit, so the clone was drawn and cleaned by the code that scans it) or at an earlier commit
    whose only difference from it is §7.8-D2's era freeze (the era check's commit chain, decided by
    the owner on 2026-12-06: :func:`gcpsig.audit.post_lock_freeze.commit_chain_failures`), naming
    the one main-set clone (:func:`_clone_identity_failures`), and listing by sha256 exactly the
    parquet files beside it, so a label copied beside other parquet, the real archive's among them,
    is refused.

    Returns
    -------
    dict
        The label without its parquet list, with ``label_sha256``, the sha256 of the label's bytes:
        what the clone run's fit record and verdict carry.

    Raises
    ------
    ValueError
        Listing every failure: no label, a label that is not a JSON object, or any check above.
    """
    archive = Path(archive_dir)
    path = archive / CLONE_MARKER_NAME
    if not path.is_file():
        raise ValueError(f"{archive} is not labelled a pseudorandom clone: it has no {path.name}")
    doc = read_record(path)
    failures = []
    if doc.get("complete") is not True:
        failures.append(
            f"the label reads complete={doc.get('complete')!r}: the clone was not built"
        )
    # Built at this commit, or at an earlier one that differs from it by §7.8-D2's era freeze
    # alone: the era check's commit chain (the owner's decision of 2026-12-06).
    chain = commit_chain_failures(doc.get("git_head"), git_head)
    if chain:
        failures.append(
            f"the clone was built at {doc.get('git_head')!r}, not at {git_head!r} nor at an "
            f"earlier commit differing from it by the era freeze alone: {'; '.join(chain)}"
        )
    failures.extend(_clone_identity_failures(doc))
    listed = doc.get("parquet_sha256")
    if not isinstance(listed, dict) or not listed:
        failures.append(f"the label lists no parquet: {listed!r}")
    elif listed != _parquet_digests(archive):
        failures.append(
            "the parquet beside the label is not the parquet it lists, by name and sha256"
        )
    if failures:
        raise ValueError(f"{path} is not the main-set clone's label: " + "; ".join(failures))
    summary = {key: value for key, value in doc.items() if key != "parquet_sha256"}
    summary["label_sha256"] = _sha256(path)
    return summary


def _clone_label_of(archive: Path, plan: Phase4RunPlan, *, git_head: str) -> dict[str, Any] | None:
    """Read the run's archive for its kind: the clone's label for a clone run, ``None`` otherwise.

    A real run refuses an archive labelled a clone, complete or not; a dry run reads any archive.

    Raises
    ------
    ValueError
        For a clone run, as :func:`read_clone_label`; for a real run, if the archive holds the label.
    """
    if plan.pseudorandom_clone:
        return read_clone_label(archive, git_head=git_head)
    marker = archive / CLONE_MARKER_NAME
    if not plan.synthetic_stand_in and (marker.exists() or marker.is_symlink()):
        raise ValueError(
            f"{archive} is labelled a pseudorandom clone ({marker.name}); a real run reads the "
            "archive, and the clone is run as one (--pseudorandom-clone)"
        )
    return None


def _clone_archive_seen(
    clone_archive: Path | None, plan: Phase4RunPlan, *, git_head: str
) -> dict[str, str] | None:
    """Read the built main-set clone a real run's fit waits for; ``None`` for another kind.

    Raises
    ------
    ValueError
        If a real run is given no clone archive or one :func:`read_clone_label` refuses, or a dry
        run or the clone's own run is given one.
    """
    if plan.synthetic_stand_in or plan.pseudorandom_clone:
        if clone_archive is not None:
            raise ValueError(
                f"a {plan.kind} run is fitted without a clone archive; a real run waits for it"
            )
        return None
    if clone_archive is None:
        raise ValueError(
            "a real run is fitted only once the main-set clone is built (the Lock-in clause, §6.8 "
            "item 5 (a-iv)): no clone archive was given"
        )
    label = read_clone_label(Path(clone_archive), git_head=git_head)
    return {
        "archive": str(Path(clone_archive).resolve()),
        "label_sha256": str(label["label_sha256"]),
    }


def _phase1_verdict_seen(
    phase1_verdict: Path | None, plan: Phase4RunPlan, *, git_head: str
) -> dict[str, Any] | None:
    """Hold a real run's fit on the Phase-1 verdict; ``None`` for a dry run or the clone's run.

    The Phase-1 hold (``proposal_v2.tex``, Phase 1; §11), by
    :func:`gcpsig.acquisition.phase1_run.require_reproduced`. The main-set clone's run takes no
    verdict: the protocol builds and scans the clone before §11's check 2 reads the archive.

    Raises
    ------
    Phase1HoldError
        For a real run, if the verdict is missing or does not release it.
    ValueError
        If a dry run or the clone's own run is given one.
    """
    # Imported here: phase1_run imports this module (the whole span's cleaning waits for the clone's
    # label, read_clone_label), so a module-level import would be a cycle.
    from gcpsig.acquisition.phase1_run import require_reproduced

    if plan.synthetic_stand_in or plan.pseudorandom_clone:
        if phase1_verdict is not None:
            raise ValueError(
                f"a {plan.kind} run is fitted without a Phase-1 verdict; a real run waits for one"
            )
        return None
    return require_reproduced(phase1_verdict, git_head=git_head)


def _require_the_cleaning_read(archive: Path, recorded: object, *, by: str) -> None:
    """Refuse a step unless ``archive``'s Phase-1 clean record is still the one a fit read.

    A fit reads its archive's cleaning by its record and records the record's sha256; the steps
    after it name the archive by path. An archive cleaned again, or replaced, under that path
    between the steps would otherwise be scanned or composed as the one the fit read. Called by
    the real run's :func:`scan_block` and :func:`compose_run`, and by §8's arms
    (:mod:`gcpsig.controls.phase4_arms`) on the archive each arm's fit read.

    Raises
    ------
    ValueError
        If ``recorded`` is not a sha256, or the archive holds no record or another.
    """
    # Imported here, as require_reproduced is: phase1_run imports this module.
    from gcpsig.acquisition.phase1_run import clean_record_sha256

    found = clean_record_sha256(archive)
    if not isinstance(recorded, str) or _SHA256_HEX.fullmatch(recorded) is None:
        raise ValueError(f"{by} names no Phase-1 clean record it read: {recorded!r}")
    if found != recorded:
        raise ValueError(
            f"{archive}'s Phase-1 clean record is {found!r}, not the one {by} read ({recorded}): "
            "the archive was cleaned again or replaced since"
        )


def _phase1_cleaning_seen(
    archive: Path,
    plan: Phase4RunPlan,
    *,
    git_head: str,
    phase1_seen: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Read a real run's archive as the cleaning Phase 1 reproduced on; ``None`` otherwise.

    The archive a real run reads is the one Phase 1 cleans for the primary analysis: the whole §4.1
    span under §4.2's list (:func:`gcpsig.acquisition.phase1_run.clean_span` with
    ``span="archive"`` and ``arm="primary"``), at ``git_head``, its parquet the parquet its record
    lists, by name and sha256. It is read as Phase 1's reproduction reads its archive and as §8's
    error-list arm reads its own (:func:`gcpsig.acquisition.phase1_run.read_clean_record`). And it
    is the cleaning Phase 1 reproduced on: its record is the one the Phase-1 verdict that released
    the run names, by sha256 (:func:`gcpsig.acquisition.phase1_run.released_cleaning`), so a valid
    cleaning other than that one is refused too. The reading is Phase 1's own, shared with the real
    Phase-3 and Phase-5 runs (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`). The
    main-set clone's run and a dry run read another archive and take no record.

    Returns
    -------
    dict or None
        What the fit's record carries of the cleaning: its record's sha256, its span, arm, commit and
        days.

    Raises
    ------
    ValueError
        For a real run, if the archive holds no cleaning record, or one
        :func:`~gcpsig.acquisition.phase1_run.read_clean_record` refuses: not complete, of another
        span, arm or commit, under another list, or beside parquet it does not list; or if the record
        is not the one the releasing verdict names, or that verdict names none.
    """
    # Imported here, as require_reproduced is: phase1_run imports this module.
    from gcpsig.acquisition.phase1_run import read_released_cleaning

    if plan.synthetic_stand_in or plan.pseudorandom_clone:
        return None
    if phase1_seen is None:  # pragma: no cover -- the hold refused a real run without a verdict
        raise ValueError(
            "a real run's cleaning is read against the Phase-1 verdict that released it"
        )
    return read_released_cleaning(archive, git_head=git_head, phase1_seen=phase1_seen)


def fit_run(
    archive_dir: Path,
    out_dir: Path,
    plan: Phase4RunPlan,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
    clone_archive: Path | None = None,
    phase1_verdict: Path | None = None,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Check the run's inputs, fit the scorer once on the holdout, and write the fit and its record.

    A real run is fitted only once Phase 1 has reproduced: ``phase1_verdict`` is the Phase-1
    verdict file, which must release the run (:func:`gcpsig.acquisition.phase1_run.
    require_reproduced`: a Phase-1 verdict, ``reproduced``, written at ``git_head``, on an archive
    covering the main set). It is read after the inputs are checked and before the archive is
    touched, so the fit is the real run's first read of the archive and it waits (the Phase-1
    hold, ``proposal_v2.tex``, Phase 1). A dry run and the main-set clone's run take none: the
    protocol runs the clone through the scan before §11's check 2 (amendment 2026-11-29, eighth
    entry). The record names the verdict it was released on, by path and sha256.

    A real run is fitted only once the main-set clone is built: ``clone_archive`` is its cleaned
    archive, read as the clone run's fit reads it (:func:`read_clone_label`: complete, built at
    ``git_head``, the one main-set clone), before the real archive is fitted. The Lock-in clause's
    "The first read of the main set's files after K builds a pseudorandom clone" is held this far
    (the owner's decision on the clone-arm build's second question, 2026-11-28); a dry run and the
    clone's own run take none. The record names the clone archive it saw and its label's sha256,
    and :func:`compose_run` requires the clone verdict it reads to be that clone's.

    The checks are the runner's (:func:`check_phase4_inputs`), before the fit: a real run, and the
    main-set clone's, read the main set and the registered calendar. Then the archive is read for its
    kind (:func:`_clone_label_of`): a real run refuses an archive labelled a pseudorandom clone, and
    the clone's run refuses one that is not the main-set clone's cleaned archive, built at
    ``git_head`` (:func:`read_clone_label`). After the clone it waits for, a real run's archive must
    be Phase 1's primary cleaning of the whole span at ``git_head``, by its clean record
    (:func:`_phase1_cleaning_seen`, :func:`gcpsig.acquisition.phase1_run.read_clean_record`), and
    that record the one the releasing Phase-1 verdict names by sha256 (``clean_record_sha256``), so
    the fit reads the cleaning Phase 1 reproduced on, and §8's out-of-bound arm, which reads the
    primary's archive, reads a checked one. The fit is the
    runner's call at the production defaults (holdout seed, fraction, ``k``, window, stride). The
    record names the plan, the archive (resolved), the calendar's two digests, the clone's label
    (``None`` for another kind), the cleaning's record (``None`` for another kind), the fit's values
    and counts (the holdout's windows unscored for no feature and as partial among them, which the
    composition adds to the scan's), and ``git_head``; it is written last, whole or not at all, after
    ``before_record`` (the driver's check that its code did not move), so a fit with no record is a
    job killed between the two and is fitted again.

    Raises
    ------
    TypeError, ValueError
        As :func:`check_phase4_inputs`, before the fit; ``ValueError`` too for an archive of another
        kind than the run's, a real run given no clone archive or one that is not the main-set
        clone's built archive, a real run's archive that is not Phase 1's primary cleaning of the
        whole span at ``git_head`` or not the cleaning its Phase-1 verdict names
        (:func:`_phase1_cleaning_seen`), and a dry or clone run given a clone archive or a Phase-1
        verdict.
    Phase1HoldError
        For a real run whose Phase-1 verdict is missing or does not release it
        (:class:`gcpsig.acquisition.phase1_run.Phase1HoldError`), before the archive is touched.
    FileNotFoundError
        If ``archive_dir`` is not a directory.
    FileExistsError
        If the run is already fitted: a fit is written once.
    """
    check_phase4_inputs(
        start_date=plan.grid.start,
        end_date=plan.grid.end,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=plan.synthetic_stand_in,
    )
    phase1_seen = _phase1_verdict_seen(phase1_verdict, plan, git_head=git_head)
    archive = Path(archive_dir)
    if not archive.is_dir():
        raise FileNotFoundError(f"archive_dir does not exist: {archive}")
    clone_label = _clone_label_of(archive, plan, git_head=git_head)
    clone_seen = _clone_archive_seen(clone_archive, plan, git_head=git_head)
    cleaning_seen = _phase1_cleaning_seen(archive, plan, git_head=git_head, phase1_seen=phase1_seen)
    rep = run_dir(out_dir)
    if (rep / FIT_RECORD).exists():
        raise FileExistsError(f"the run is fitted already: {rep / FIT_RECORD}")
    rep.mkdir(parents=True, exist_ok=True)
    (rep / FIT_PICKLE).unlink(missing_ok=True)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    fit = scan_module.fit_holdout_scorer(
        archive,
        plan.grid.start,
        plan.grid.end,
        holdout_cache_dir=out_dir / CACHE_DIR,
        seed=RNG_SEED,
        window_seconds=WINDOW_SECONDS,
        stride_seconds=STRIDE_SECONDS,
        holdout_fraction=HOLDOUT_FRACTION,
        k_neighbors=K_NEIGHBORS,
    )
    save_fit(fit, rep / FIT_PICKLE)
    before_record()
    doc = {
        "plan": plan_record(plan),
        "archive": str(archive.resolve()),
        "calendar_sha256": events_digest(events),
        "rejected_sha256": events_digest(rejected_events),
        "clone_label": clone_label,
        "clone_archive_seen": clone_seen,
        "phase1_verdict_seen": phase1_seen,
        "phase1_cleaning_seen": cleaning_seen,
        "seed": int(RNG_SEED),
        "holdout_fraction": float(HOLDOUT_FRACTION),
        "k_neighbors": int(fit.scorer.k),
        "n_holdout": len(fit.holdout_window_starts),
        "n_holdout_signatures_fit": int(fit.n_holdout_signatures_fit),
        # The holdout's unscored windows by kind, which the scan never reads: §6.6's two counts
        # are the whole grid's (review round 13, K2).
        "n_holdout_skipped": int(fit.n_holdout_skipped_windows),
        "n_holdout_partial": int(fit.n_holdout_partial_windows),
        "cache_key": fit.cache_key,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=1, git_head=git_head
        ),
    }
    _write_json(rep / FIT_RECORD, doc)
    return doc


def _fit_commit(fit_doc: Mapping[str, Any]) -> object:
    provenance = fit_doc.get("provenance")
    return provenance.get("git_head") if isinstance(provenance, dict) else None


def _fit_cleaning(fit_doc: Mapping[str, Any]) -> object:
    """Return the sha256 of the clean record a real run's fit read (``phase1_cleaning_seen``)."""
    seen = fit_doc.get("phase1_cleaning_seen")
    return seen.get("record_sha256") if isinstance(seen, dict) else None


def scan_block(
    archive_dir: Path,
    out_dir: Path,
    index: int,
    *,
    workers: int,
    git_head: str,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Scan one block of the run's chunks on its one fit; write the block's record.

    Each chunk is saved with its own record (its commit and archive) as it finishes, and a
    resubmitted block scans only the chunks not yet recorded
    (:func:`~gcpsig.controls.phase4_scan_run.scan_and_save_chunks`). The block's record, written
    after ``before_record``, carries the block's provenance: wall time and peak memory, which the
    run's job files are sized from.

    A real run's archive is held to the fit's by path and by its Phase-1 clean record, which must
    be the one the fit read (:func:`_require_the_cleaning_read`): an archive cleaned again or
    replaced under the same path is not scanned on this fit.

    Raises
    ------
    FileNotFoundError
        If the run is not fitted.
    ValueError
        If ``index`` is not a block of the plan, ``archive_dir`` is not the archive the run was
        fitted on (by path, and for a real run by its clean record's sha256), or the fit was made at
        another commit than ``git_head``: chunks scanned there could never be composed with it.
    """
    fit_doc = read_fit_record(out_dir)
    plan = plan_from_record(fit_doc)
    blocks = plan.blocks()
    if not 0 <= index < len(blocks):
        raise ValueError(f"block {index} is outside the plan's {len(blocks)} blocks")
    if _fit_commit(fit_doc) != git_head:
        raise ValueError(f"the run was fitted at {_fit_commit(fit_doc)!r}, not at {git_head!r}")
    archive = Path(archive_dir)
    if archive.resolve() != Path(str(fit_doc.get("archive"))).resolve():
        raise ValueError(f"the run was fitted on {fit_doc.get('archive')!r}, not on {archive}")
    if plan.kind == "real":
        _require_the_cleaning_read(archive, _fit_cleaning(fit_doc), by="the run's fit")
    fit = load_fit(run_dir(out_dir) / FIT_PICKLE)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    skipped = scan_and_save_chunks(
        archive,
        fit,
        plan.grid,
        blocks[index].chunks,
        out_dir,
        RUN_REPLICATE,
        workers=workers,
        git_head=git_head,
    )
    before_record()
    doc = {
        "index": index,
        "replicate": RUN_REPLICATE,
        "chunks_scanned": sorted(skipped),
        "windows_skipped": {str(k): v for k, v in sorted(skipped.items())},
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=workers, git_head=git_head
        ),
    }
    # To the microsecond: a resubmitted block whose chunks are all recorded finishes at once, and
    # two runs of it in one second named one record, the second refused (found by this module's
    # resume test; §6.8.5's driver stamps to the second).
    stamp = started.strftime("%Y%m%dT%H%M%S%f")
    _write_json(run_dir(out_dir) / block_record_name(index, stamp), doc)
    return doc


def _count(value: object) -> TypeGuard[int]:
    """Whether ``value`` is a count: an ``int`` (not a ``bool``) at least 0."""
    return type(value) is int and value >= 0


@dataclass(frozen=True)
class _RunField:
    """A run's field formed from its chunks, with what the composition echoes beside it."""

    field: AggregateScoreField
    archive: Path
    n_skipped: int
    n_partial: int
    n_holdout_skipped: int
    n_holdout_partial: int


def _run_field(
    out_dir: Path,
    fit_doc: Mapping[str, Any],
    plan: Phase4RunPlan,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
) -> _RunField:
    """Read the run's records and chunks, as :func:`compose_run` documents, and form its field.

    ``n_skipped`` and ``n_partial`` are the chunks' sums, the windows outside the holdout;
    ``n_holdout_skipped`` and ``n_holdout_partial`` the fit record's, inside it.
    """
    if _fit_commit(fit_doc) != git_head:
        raise ValueError(f"the run was fitted at {_fit_commit(fit_doc)!r}, not at {git_head!r}")
    if (events_digest(events), events_digest(rejected_events)) != (
        fit_doc.get("calendar_sha256"),
        fit_doc.get("rejected_sha256"),
    ):
        raise ValueError(
            "the events are not the ones the run was fitted with: accepted "
            f"{events_digest(events)} and rejected {events_digest(rejected_events)}, against "
            f"{fit_doc.get('calendar_sha256')} and {fit_doc.get('rejected_sha256')}"
        )
    archive = Path(str(fit_doc.get("archive")))
    if not archive.is_absolute():
        raise ValueError(f"the fit record's archive is not an absolute path: {archive}")
    held_skipped, held_partial = fit_doc.get("n_holdout_skipped"), fit_doc.get("n_holdout_partial")
    if not (_count(held_skipped) and _count(held_partial)):
        raise ValueError(
            f"the fit record counts {held_skipped!r} and {held_partial!r} unscored holdout windows"
        )
    n_skipped = n_partial = 0
    for chunk in plan.chunks():
        path = chunk_record_path(out_dir, RUN_REPLICATE, chunk)
        if not path.exists():
            raise ValueError(f"chunk {chunk.index} has no record: {path}")
        doc = read_record(path)
        provenance = doc.get("provenance")
        provenance = provenance if isinstance(provenance, dict) else {}
        recorded = provenance.get("archive")
        if doc.get("chunk") != chunk.index:
            raise ValueError(f"{path} is the record of chunk {doc.get('chunk')!r}")
        if provenance.get("git_head") != git_head:
            raise ValueError(f"{path} names commit {provenance.get('git_head')!r}, not {git_head}")
        if not isinstance(recorded, str) or Path(recorded).resolve() != archive.resolve():
            raise ValueError(f"{path} names archive {recorded!r}, not the fit's {archive}")
        skipped, partial = doc.get("n_skipped_windows"), doc.get("n_partial_windows")
        if not (_count(skipped) and _count(partial)):
            raise ValueError(f"{path} counts {skipped!r} and {partial!r} unscored windows")
        n_skipped += skipped
        n_partial += partial
    score_field = load_replicate_field(
        out_dir, RUN_REPLICATE, plan.grid, chunk_days=plan.chunk_days
    )
    return _RunField(
        field=score_field,
        archive=archive,
        n_skipped=n_skipped,
        n_partial=n_partial,
        n_holdout_skipped=held_skipped,
        n_holdout_partial=held_partial,
    )


def _compose_field(
    run: _RunField,
    fit_doc: Mapping[str, Any],
    plan: Phase4RunPlan,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
) -> Phase4AnomalyScanResult:
    return compose_phase4_anomaly_scan(
        run.field,
        start_date=plan.grid.start,
        end_date=plan.grid.end,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=plan.synthetic_stand_in,
        archive_dir=str(run.archive.resolve()),
        holdout_size=int(fit_doc["n_holdout"]),
        n_skipped=run.n_skipped,
        n_partial=run.n_partial,
        n_holdout_skipped=run.n_holdout_skipped,
        n_holdout_partial=run.n_holdout_partial,
        holdout_fraction=float(fit_doc["holdout_fraction"]),
        k_neighbors=int(fit_doc["k_neighbors"]),
        seed=int(fit_doc["seed"]),
        pseudorandom_clone=plan.pseudorandom_clone,
    )


def require_clone_verdict(
    clone_verdict: Mapping[str, Any] | None, *, git_head: str, real_archive: Path
) -> None:
    """Refuse the real run's composition unless the main-set clone's scan is recorded.

    The Lock-in clause: "The first read of the main set's files after K builds a pseudorandom clone
    of the main set and pushes it through the Phase-4 scan (§6.8 item 5 (a-iv)). The real scan's
    result is read after it." The real run's composition is where its result is first read, so it
    calls this before it reads a score. The clone's verdict must pass its own audit
    (:func:`clone_verdict_failures`: the clone run's, real-run inputs, the registered constants,
    the main set, the registered calendar, the one main-set clone), have been composed at
    ``git_head``, the real run's commit, and have read another archive than ``real_archive``.

    Raises
    ------
    ValueError
        If there is no clone verdict, or listing every reason this one is not admitted.
    """
    if clone_verdict is None:
        raise ValueError(
            "the real run's result is read only after the main-set clone's scan (the Lock-in "
            "clause, §6.8 item 5 (a-iv)): no clone verdict was given"
        )
    failures = clone_verdict_failures(clone_verdict, git_head=git_head, real_archive=real_archive)
    if failures:
        raise ValueError(
            "the main-set clone's verdict does not admit the real run's composition: "
            + "; ".join(failures)
        )


def compose_run(
    out_dir: Path,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
    clone_verdict: Mapping[str, Any] | None = None,
) -> Phase4AnomalyScanResult:
    """Compose the run's chunks into the §6.6 result, as the one-process runner composes its scan.

    A real run is composed only after the main-set clone's scan, whose verdict is ``clone_verdict``
    (:func:`require_clone_verdict`), checked before anything else is read; a dry run takes none. A
    real run's archive must still hold the Phase-1 clean record its fit read, by sha256
    (:func:`_require_the_cleaning_read`), before a score is read. The clone's own run is composed by
    :func:`compose_clone_run`.

    The fit's record and every planned chunk's own record must name ``git_head``, the composing
    commit, so the verdict's commit names the code that computed every part; and every chunk's
    record must name the fit's archive. The events must be the ones the fit read, by both digests.
    The two unscored counts are the whole grid's: the chunks' sums, and the holdout's from the fit
    record, which the scan never reads (review round 13, K2). The field is formed from the chunk files, which
    must be the plan's, each scanned on the plan's span by its own record (review round 13, I1: not
    read from whether the span's first and last days hold a scored window, which the archive
    decides), and the result is
    :func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan` of it with the
    fit's recorded values, which checks the inputs again: a real run is refused off the main set or
    on any calendar but the registered one.

    Raises
    ------
    FileNotFoundError
        If the run is not fitted.
    ValueError
        If the run is the clone's; a real run's clone verdict is missing or not admitted, or is not
        the clone's whose archive the real fit waited for; or a dry run is given one; a real run's
        archive no longer holds the clean record its fit read; a record names another commit or
        archive, a planned chunk has no record of
        its own, a chunk record's counts are not counts, the events are not the fit's, the chunk
        files are not the plan's or a chunk was scanned on another span than the plan's
        (:func:`~gcpsig.controls.phase4_scan_run.load_replicate_field`), or the runner's
        composition refuses.
    TypeError
        If the composition refuses its inputs' types.
    """
    fit_doc = read_fit_record(out_dir)
    plan = plan_from_record(fit_doc)
    if plan.pseudorandom_clone:
        raise ValueError(f"{out_dir} is the main-set clone's run; compose_clone_run composes it")
    if plan.synthetic_stand_in:
        if clone_verdict is not None:
            raise ValueError("a dry run is composed without a clone verdict")
    else:
        require_clone_verdict(
            clone_verdict, git_head=git_head, real_archive=Path(str(fit_doc.get("archive")))
        )
        _require_the_clone_the_fit_saw(fit_doc, clone_verdict)
        _require_the_cleaning_read(
            Path(str(fit_doc.get("archive"))), _fit_cleaning(fit_doc), by="the run's fit"
        )
    run = _run_field(out_dir, fit_doc, plan, events, rejected_events, git_head=git_head)
    return _compose_field(run, fit_doc, plan, events, rejected_events)


def _require_the_clone_the_fit_saw(
    fit_doc: Mapping[str, Any], clone_verdict: Mapping[str, Any] | None
) -> None:
    """Refuse a clone verdict other than the clone's whose built archive the real fit waited for.

    Raises
    ------
    ValueError
        If the fit record names no clone archive, or its label's sha256 is not the verdict's.
    """
    seen = fit_doc.get("clone_archive_seen")
    result = clone_verdict.get("result") if isinstance(clone_verdict, Mapping) else None
    label = result.get("clone_label") if isinstance(result, Mapping) else None
    read = label.get("label_sha256") if isinstance(label, Mapping) else None
    if not isinstance(seen, Mapping) or not isinstance(seen.get("label_sha256"), str):
        raise ValueError(
            f"the real run's fit record names no clone archive it waited for: {seen!r}"
        )
    if seen["label_sha256"] != read:
        raise ValueError(
            f"the real fit waited for the clone labelled {seen['label_sha256']}, and the clone "
            f"verdict read is of the clone labelled {read!r}"
        )


@dataclass(frozen=True)
class Phase4CloneRunResult:
    """The main-set clone's scan, as its verdict records it (§6.8 item 5 (a-iv) and (c)).

    Attributes
    ----------
    scan
        The run's §6.6 composition, the real run's in every step
        (:func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan`), its echo's
        ``pseudorandom_clone`` ``True``. Its ``structure_q`` is the single-replicate statistic,
        Outcome 5's Box–Pierce Q over day lags 1–7 (the same statistic (a-iv) reads on each
        replicate), and its counts are the archive's coverage: what "its outages, its changes in
        which eggs report, its partial windows" give with random values.
    clone_label
        The cleaned clone's label as the fit read it (:func:`read_clone_label`): the seed, stream,
        replicate, days, mean and χ² of the clone, the commit that built it, and the label's sha256.
    single_band
        The single-replicate band Q is read against, 18.42
        (:data:`~gcpsig.controls.runners.phase4_enrichment_control.FIDELITY_SINGLE_BAND`).
    q_above_band
        ``structure_q > single_band``; ``None`` when Q is unread. Reported beside Outcome 5's Q, and
        gating nothing.
    diurnality
        (c), measured on the clone's field as on (a-iv)'s
        (:func:`~gcpsig.controls.runners.phase4_enrichment_control.diurnality_from_field`): the 24-h
        autocorrelation of the de-seasonalised normal scores and the time-of-day amplitude.
        Reported.
    """

    scan: Phase4AnomalyScanResult
    clone_label: dict[str, Any]
    single_band: float
    q_above_band: bool | None
    diurnality: DiurnalityResult


def compose_clone_run(
    out_dir: Path,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
) -> Phase4CloneRunResult:
    """Compose the main-set clone's run: the real run's composition, then (a-iv)'s Q and (c).

    The records, the chunks and the composition are :func:`compose_run`'s, and the composition reads
    the main set and the registered calendar as a real run's does; the clone's label comes from the
    fit record. Then the single-replicate Q is read against
    :data:`~gcpsig.controls.runners.phase4_enrichment_control.FIDELITY_SINGLE_BAND`, and (c)'s
    diurnality is measured on the same field.

    Raises
    ------
    FileNotFoundError
        If the run is not fitted.
    ValueError
        If the run is not the clone's, its fit record carries no clone label, or as
        :func:`compose_run`.
    """
    fit_doc = read_fit_record(out_dir)
    plan = plan_from_record(fit_doc)
    if not plan.pseudorandom_clone:
        raise ValueError(f"{out_dir} is a {plan.kind} run, not the main-set clone's")
    label = fit_doc.get("clone_label")
    if not isinstance(label, dict):
        raise ValueError(f"the clone run's fit record carries no clone label: {label!r}")
    run = _run_field(out_dir, fit_doc, plan, events, rejected_events, git_head=git_head)
    scan = _compose_field(run, fit_doc, plan, events, rejected_events)
    q = scan.structure_q
    return Phase4CloneRunResult(
        scan=scan,
        clone_label=dict(label),
        single_band=float(FIDELITY_SINGLE_BAND),
        q_above_band=None if q is None else q > FIDELITY_SINGLE_BAND,
        diurnality=diurnality_from_field(run.field),
    )


def write_clone_verdict(
    result: Phase4CloneRunResult, out_dir: Path, *, git_commit: str, notes: str = ""
) -> VerdictPayload:
    """Write the clone run's verdict once, under :data:`CLONE_CONTROL_ID`, naming ``git_commit``.

    Raises
    ------
    FileExistsError
        If the verdict exists.
    """
    return write_verdict(
        result,
        out_dir / CLONE_VERDICT_FILE,
        control_id=CLONE_CONTROL_ID,
        notes=notes,
        allow_overwrite=False,
        git_commit=git_commit,
    )


def write_run_verdict(
    result: Phase4AnomalyScanResult, out_dir: Path, *, git_commit: str, notes: str = ""
) -> VerdictPayload:
    """Write the run's verdict once, naming ``git_commit``: never over an existing one.

    A real run's verdict names the Phase-1 verdict its fit was released on, beside the envelope's
    fields: ``phase1_verdict``, the fit record's ``phase1_verdict_seen`` as the hold returned it
    (:func:`gcpsig.acquisition.phase1_run.require_reproduced`: the verdict's path, sha256, commit
    and span), the form in which Phases 3 and 5 record theirs. Beside it, ``phase1_cleaning``, the
    cleaning its fit read by arm, ``{"primary": ...}``, the fit record's ``phase1_cleaning_seen``
    (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`'s return: the clean record's
    sha256, its span, arm, commit and days), the form in which Phases 3 and 5 record theirs too
    (2026-12-06). Any other run's verdict is written as before, naming neither: the hold releases
    only a real run.

    Raises
    ------
    FileExistsError
        If the verdict exists.
    FileNotFoundError
        If the run is not fitted.
    ValueError
        If a real fit's record names no Phase-1 verdict by a sha256, or one at another commit than
        ``git_commit``, or no primary cleaning by its record's sha256:
        :func:`read_phase4_verdict` would refuse the verdict after the one write it gets.
    """
    fit_doc = read_fit_record(out_dir)
    plan = plan_from_record(fit_doc)
    extra: dict[str, Any] | None = None
    if plan.kind == "real":
        seen = fit_doc.get("phase1_verdict_seen")
        cleaning = fit_doc.get("phase1_cleaning_seen")
        named = {"primary": dict(cleaning) if isinstance(cleaning, dict) else cleaning}
        problems = [
            *_released_on_failures(seen, git_commit=git_commit),
            *_cleaning_read_failures(named),
        ]
        if problems:
            raise ValueError(f"{out_dir}'s fit: " + "; ".join(problems))
        assert isinstance(seen, dict)  # _released_on_failures refuses anything else
        extra = {"phase1_verdict": dict(seen), "phase1_cleaning": named}
    return write_phase4_anomaly_scan_verdict(
        result,
        out_dir / VERDICT_FILE,
        allow_overwrite=False,
        notes=notes,
        git_commit=git_commit,
        extra=extra,
    )


def _released_on_failures(seen: object, *, git_commit: object) -> list[str]:
    """Why ``seen`` is not the Phase-1 verdict a real run at ``git_commit`` was released on.

    Its sha256 names the verdict's bytes, which the main-set composer holds to the Phase-1 verdict
    it is given, and its commit is the run's: the hold releases a run only on a verdict written at
    the run's own commit (:func:`gcpsig.acquisition.phase1_run.require_reproduced`), and a fit and
    the composition run at one commit (:func:`compose_run`).
    """
    if not isinstance(seen, dict):
        return [f"no Phase-1 verdict it was released on is named: {seen!r:.80}"]
    failures = []
    sha = seen.get("sha256")
    if not isinstance(sha, str) or _SHA256_HEX.fullmatch(sha) is None:
        failures.append(f"the Phase-1 verdict it was released on has no sha256: {sha!r}")
    if seen.get("git_commit") != git_commit:
        failures.append(
            f"it was released on a Phase-1 verdict at {seen.get('git_commit')!r}, not at its own "
            f"commit {git_commit!r}"
        )
    return failures


def _cleaning_read_failures(named: object) -> list[str]:
    """Why ``named`` is not a real run's record of the cleaning its fit read, by arm.

    The run reads one archive, the primary analysis's: ``{"primary": ...}``, naming its clean
    record by a sha256 and its arm as ``primary``. The main-set composer holds that sha256 to the
    cleaning the Phase-1 verdict it is given names, as it holds Phases 3 and 5's
    (:func:`gcpsig.supervised.main_set_outcome.cleaning_release_failures`).
    """
    primary = named.get("primary") if isinstance(named, dict) else None
    sha = primary.get("record_sha256") if isinstance(primary, dict) else None
    if (
        not isinstance(named, dict)
        or set(named) != {"primary"}
        or not isinstance(primary, dict)
        or not isinstance(sha, str)
        or _SHA256_HEX.fullmatch(sha) is None
        or primary.get("arm") != "primary"
    ):
        return [f"no primary cleaning it read is named by its record's sha256: {named!r:.80}"]
    return []


def run_status(out_dir: Path) -> dict[str, Any]:
    """Return the run's progress: its kind, fitted, chunks done of the plan's, verdict written."""
    rep = run_dir(out_dir)
    if not (rep / FIT_RECORD).exists():
        return {"kind": None, "fitted": False, "chunks_done": 0, "chunks": None, "verdict": False}
    plan = plan_from_record(read_record(rep / FIT_RECORD))
    recorded = recorded_chunks(out_dir, RUN_REPLICATE)
    chunks = plan.chunks()
    done = sum(
        c.index in recorded and chunk_path(out_dir, RUN_REPLICATE, c).exists() for c in chunks
    )
    verdict = CLONE_VERDICT_FILE if plan.pseudorandom_clone else VERDICT_FILE
    return {
        "kind": plan.kind,
        "fitted": (rep / FIT_PICKLE).exists(),
        "chunks_done": done,
        "chunks": len(chunks),
        "blocks": len(plan.blocks()),
        "verdict": (out_dir / verdict).exists(),
    }


# ------------------------------------------------------------------------------- the reading


@dataclass(frozen=True)
class Phase4Reading:
    """What the outcome assembly reads from the real Phase-4 verdict, once audited.

    Attributes
    ----------
    enrichment
        ``OutcomeInputs.phase4_enrichment``: the headline's min-p below §6.6's 0.01.
    event_independent_anomalies
        ``OutcomeInputs.phase4_event_independent_anomalies``: Outcome 5's criterion, Q above 18.42
        and the headline not enriched (§7.4).
    p_value, structure_q, seasonal_amplitude, structure_empty_days
        The headline's p, Outcome 5's Q, the harmonic's amplitude and the days Q leaves out, as
        reported beside the decision.
    n_skipped, n_partial
        The two unscored counts over the whole grid, holdout included (§6.6 item 1; review round
        13, K2): windows with no feature, and windows with some complete sub-paths but not all
        (amendment 2026-11-27, second entry).
    git_commit
        The commit the verdict names.
    full_p_value, central_p_value
        The headline's two rules' own p, which §6.6 reports beside the min-p: Outcome 13's
        reading states which rule carried the enrichment (amendment 2026-11-28, third entry).
    sensitivity_arm_p_values
        §6.6's three sensitivity arms' min-p by arm (:data:`SENSITIVITY_ARMS`), each audited as the
        headline's is; ``None`` for the Peace-Day arm where it has no scored event, which the
        composer reports absent. §6.6 reports them and they decide nothing; they were dropped
        here until review round 13 (K3).
    """

    enrichment: bool
    event_independent_anomalies: bool
    p_value: float
    structure_q: float
    seasonal_amplitude: float
    structure_empty_days: int
    n_skipped: int
    n_partial: int
    git_commit: str
    full_p_value: float
    central_p_value: float
    sensitivity_arm_p_values: dict[str, float | None]


#: §6.6's sensitivity arms, reported beside the headline and deciding nothing: every arm the verdict
#: reports after the headline.
SENSITIVITY_ARMS: Final[tuple[str, ...]] = ARMS[1:]
#: The one sensitivity arm the composer reports absent, where it has no scored event: the headline
#: less Peace Day (:func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan`).
#: The other two contain the headline, so they hold a scored event whenever it does.
_MAY_BE_ABSENT: Final[str] = "headline_minus_peace_day"


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _span_failures(echo: Mapping[str, Any]) -> list[str]:
    grid = main_set_grid()
    try:
        start = datetime.fromisoformat(str(echo.get("start_date")))
        end = datetime.fromisoformat(str(echo.get("end_date")))
    except ValueError:
        return [f"the span {echo.get('start_date')!r} to {echo.get('end_date')!r} is not readable"]
    if start.tzinfo is None or end.tzinfo is None or (start, end) != (grid.start, grid.end):
        return [
            f"the span [{echo.get('start_date')}, {echo.get('end_date')}) is not the main set "
            f"[{grid.start.isoformat()}, {grid.end.isoformat()})"
        ]
    return []


def _registered_value_failures(echo: Mapping[str, Any]) -> list[str]:
    """Each audited constant of the echo that is not its registered value, compared exactly.

    The registered row is the runner's :data:`PREREGISTERED_ECHO`, the lock-in gate's Phase-4 row.
    The gate compares floats to a relative 1e-9; here the comparison is exact, after the row has been
    through JSON as the echo has: every value in the row is a constant echoed as written, and JSON
    round-trips a float exactly, so a tolerance could only admit a value that is not the constant.
    """
    failures = []
    for key, expected in PREREGISTERED_ECHO.items():
        registered = json.loads(json.dumps(expected))
        if key not in echo or echo[key] != registered or type(echo[key]) is not type(registered):
            failures.append(
                f"{key}: registered {registered!r}, the verdict echoes {echo.get(key)!r}"
            )
    return failures


def _calendar_failures(echo: Mapping[str, Any]) -> list[str]:
    failures = []
    if echo.get("calendar_sha256") != PHASE4_CALENDAR_SHA256:
        failures.append(
            f"read on calendar {echo.get('calendar_sha256')!r}, not the registered "
            f"{PHASE4_CALENDAR_SHA256}"
        )
    if echo.get("rejected_sha256") != PHASE4_REJECTED_SHA256:
        failures.append(
            f"arm (iii) read the rejected events {echo.get('rejected_sha256')!r}, not the "
            f"registered {PHASE4_REJECTED_SHA256}"
        )
    return failures


def _commit_failures(envelope: Mapping[str, Any]) -> list[str]:
    commit = envelope.get("git_commit")
    if not isinstance(commit, str) or not commit or commit == GIT_COMMIT_UNAVAILABLE:
        return [f"the verdict names no commit: {commit!r}"]
    return []


#: The echo's counts that account for the grid: scored, held out, the two unscored counts over the
#: whole grid, and the holdout's share of each (review round 13, K2).
GRID_COUNTS: Final[tuple[str, ...]] = (
    "n_scored",
    "holdout_size",
    "n_skipped",
    "n_partial",
    "n_holdout_skipped",
    "n_holdout_partial",
)


def grid_count_failures(echo: Mapping[str, Any], enrichment: Mapping[str, Any]) -> list[str]:
    """Why the echo's counts do not account for the grid an enrichment result was read on.

    Each grid position is scored, held out, unscored outside the holdout for no feature or as
    partial, or one of the :data:`END_POSITIONS` overrunning end positions. The echo's ``n_skipped``
    and ``n_partial`` are §6.6's counts over the whole grid, holdout included, and
    ``n_holdout_skipped`` and ``n_holdout_partial`` the holdout's share of each (review round 13,
    K2), so scored + held out + the two counts − the holdout's share + the end positions is the
    grid's positions, and the result scored the windows the echo did. The real verdict's reader and
    §8's arms' read the counts here.
    """
    counts = {k: echo.get(k) for k in GRID_COUNTS}
    values = {k: v for k, v in counts.items() if _count(v)}
    if len(values) != len(counts):
        return [f"the counts {counts!r} are not all counts"]
    held = values["n_holdout_skipped"] + values["n_holdout_partial"]
    if (
        values["n_holdout_skipped"] > values["n_skipped"]
        or values["n_holdout_partial"] > values["n_partial"]
        or held > values["holdout_size"]
    ):
        return [f"the holdout's unscored windows in {counts!r} are not a share of its counts"]
    grid_windows = enrichment.get("n_grid_windows")
    total = (
        values["n_scored"]
        + values["holdout_size"]
        + values["n_skipped"]
        + values["n_partial"]
        - held
        + END_POSITIONS
    )
    if total != grid_windows or enrichment.get("n_windows_scored") != values["n_scored"]:
        return [
            f"the counts {counts!r} and {END_POSITIONS} end positions do not account for the "
            f"{grid_windows!r} grid positions, of which §6.6 scored "
            f"{enrichment.get('n_windows_scored')!r}"
        ]
    return []


def aggregate_failures(name: str, entry: Mapping[str, Any], *, weeks: int) -> list[str]:
    """Why one event set's §6.6 result does not read: each rule's p, the min-p and the group.

    - each of the two rules, ``full`` and ``central``, reports its own p in (0, 1] (amendment
      2026-11-28, third entry);
    - the min-p is a probability, and lies between the smaller rule's p and twice it, at most 1.
      Every shift at which that rule's p is the calendar's or below counts against the calendar,
      so the min-p is never below it; §6.6: it is "never above twice the smaller rule's p". Each p
      is a count over the same group, so both bounds hold exactly in floats;
    - the group is the span's: ``weeks`` whole weeks and all ``weeks - 1`` shifts (§6.6: 835 and
      834 on the main set; :func:`whole_weeks`).

    The headline's reader and each sensitivity arm's read it (review round 13, K3).
    """
    failures: list[str] = []
    rule_p: list[float] = []
    for rule in ("full", "central"):
        rule_entry = entry.get(rule)
        p_rule = _number(rule_entry.get("p_value")) if isinstance(rule_entry, dict) else None
        if p_rule is None or not 0.0 < p_rule <= 1.0:
            failures.append(f"the {name}'s {rule} rule reports no p: {rule_entry!r:.80}")
        else:
            rule_p.append(p_rule)
    p = _number(entry.get("p_value"))
    if p is None or not 0.0 < p <= 1.0:
        failures.append(f"the {name} p {entry.get('p_value')!r} is not a probability")
    elif len(rule_p) == 2 and not min(rule_p) <= p <= min(1.0, 2.0 * min(rule_p)):
        failures.append(
            f"the {name}'s min-p {p!r} is not between the smaller rule's p {min(rule_p)!r} and "
            "twice it, at most 1"
        )
    group = (entry.get("n_weeks"), entry.get("n_shifts"))
    if group != (weeks, weeks - 1) or any(type(v) is not int for v in group):
        failures.append(
            f"the {name}'s null has {group[0]!r} weeks and {group[1]!r} shifts, not the span's "
            f"{weeks} and {weeks - 1}"
        )
    return failures


def phase4_verdict_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every reason the post-lock assembly cannot read ``envelope`` as the real Phase-4 run.

    Each check reads one thing the verdict records, and an empty list is a pass:

    - it names the **Phase-1 verdict** its fit was released on (``phase1_verdict``, written by
      :func:`write_run_verdict` since 2026-12-06), by a sha256, at the verdict's own commit; the
      main-set composer holds that sha256 to the Phase-1 verdict it is given. A verdict written
      before has none and is refused;
    - it names the **cleaning** its fit read (``phase1_cleaning``, ``{"primary": ...}``, written
      by :func:`write_run_verdict` since 2026-12-06), by its clean record's sha256; the main-set
      composer holds that sha256 to the cleaning the Phase-1 verdict it is given names;
    - it is the Phase-4 run's verdict, at a known commit, and **real**: both copies of
      ``synthetic_stand_in`` say ``False`` (a dry run is the lock-in gate's to audit), and the echo's
      ``pseudorandom_clone`` says ``False`` (the main-set clone's scan is recorded under its own
      control id, :data:`CLONE_CONTROL_ID`, and refused at the first check);
    - its **registered constants** are the lock-in gate's Phase-4 row, the runner's
      :data:`~gcpsig.controls.runners.phase4_anomaly_scan.PREREGISTERED_ECHO`, compared exactly;
    - its **span** is the main set (``s1-phase4-run-span``);
    - its **calendar** is the registered one, ``calendar_sha256`` against ``PHASE4_CALENDAR_SHA256``
      and ``rejected_sha256`` against ``PHASE4_REJECTED_SHA256`` (``s1-phase4-calendar``);
    - its **counts** account for the grid (:func:`grid_count_failures`): scored, held out, unscored
      outside the holdout for no feature or as partial, and the :data:`END_POSITIONS` overrunning
      end positions sum to the headline's grid positions, and the headline scored the windows the
      scan did. The two unscored counts are the whole grid's, the holdout's share of each beside
      them. A verdict without the partial count was scored before amendment 2026-11-27 (second
      entry), and one without the holdout's share before review round 13 (K2); both are refused;
    - its **zone** is the headline p's against 0.01, and **Outcome 5's** reading is Q's against
      18.42 beside it, re-derived from the numbers rather than read from the producer's flags;
    - each of the headline's two rules, ``full`` and ``central``, reports its own p, which
      Outcome 13's reading reads (amendment 2026-11-28, third entry); its min-p lies between the
      smaller rule's p and twice it, and its null is the main set's 835 weeks and 834 shifts
      (:func:`aggregate_failures`);
    - each of §6.6's three **sensitivity arms** (:data:`SENSITIVITY_ARMS`) is audited as the
      headline is, and ``significant`` is its min-p against 0.01; only the Peace-Day arm may be
      absent (review round 13, K3: the reading dropped them).
    """
    failures: list[str] = []
    if envelope.get("control_id") != CONTROL_ID:
        return [f"control_id {envelope.get('control_id')!r} is not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, dict):
        return ["the verdict has no result"]
    echo = result.get("config_echo")
    if not isinstance(echo, dict):
        return ["the result has no config_echo"]
    failures.extend(_commit_failures(envelope))
    if not _commit_failures(envelope):
        failures.extend(
            _released_on_failures(envelope.get("phase1_verdict"), git_commit=envelope["git_commit"])
        )
    elif not isinstance(envelope.get("phase1_verdict"), dict):
        failures.append("the verdict names no Phase-1 verdict it was released on")
    failures.extend(_cleaning_read_failures(envelope.get("phase1_cleaning")))
    if result.get("synthetic_stand_in") is not False or echo.get("synthetic_stand_in") is not False:
        failures.append(
            "the verdict is not a real run: synthetic_stand_in reads "
            f"{result.get('synthetic_stand_in')!r} and its echo {echo.get('synthetic_stand_in')!r}"
        )
    if echo.get("pseudorandom_clone") is not False:
        failures.append(
            "the verdict is not the real archive's: its echo's pseudorandom_clone reads "
            f"{echo.get('pseudorandom_clone')!r}"
        )
    failures.extend(_registered_value_failures(echo))
    failures.extend(_span_failures(echo))
    failures.extend(_calendar_failures(echo))

    aggregate = result.get("aggregate")
    headline = aggregate.get("headline") if isinstance(aggregate, dict) else None
    if not isinstance(aggregate, dict) or not isinstance(headline, dict):
        failures.append("the verdict has no headline arm")
        return failures
    failures.extend(grid_count_failures(echo, headline))
    weeks = whole_weeks(main_set_grid())
    failures.extend(aggregate_failures("headline", headline, weeks=weeks))
    failures.extend(_sensitivity_arm_failures(aggregate, weeks=weeks))

    p = _number(headline.get("p_value"))
    q = _number(result.get("structure_q"))
    if p is not None and 0.0 < p <= 1.0:
        zone = "enriched" if p < AGGREGATE_P_THRESHOLD else "not_enriched"
        if result.get("verdict_zone") != zone or headline.get("significant") is not (
            zone == "enriched"
        ):
            failures.append(
                f"p = {p!r} is the {zone} zone; the verdict reads {result.get('verdict_zone')!r} "
                f"and significant={headline.get('significant')!r}"
            )
        if q is None:
            failures.append(f"Outcome 5's Q {result.get('structure_q')!r} was not read")
        elif result.get("event_independent_anomalies") is not (
            zone == "not_enriched" and q > STRUCTURE_Q_BAND
        ):
            failures.append(
                f"Q = {q!r} beside the {zone} zone gives Outcome 5 "
                f"{zone == 'not_enriched' and q > STRUCTURE_Q_BAND}; the verdict reads "
                f"{result.get('event_independent_anomalies')!r}"
            )
    if _number(result.get("seasonal_amplitude")) is None or not _count(
        result.get("structure_empty_days")
    ):
        failures.append(
            f"the seasonal amplitude {result.get('seasonal_amplitude')!r} or the empty-day count "
            f"{result.get('structure_empty_days')!r} is missing"
        )
    return failures


def _sensitivity_arm_failures(aggregate: Mapping[str, Any], *, weeks: int) -> list[str]:
    """Each of §6.6's sensitivity arms audited as the headline is, ``significant`` its min-p's."""
    failures: list[str] = []
    for arm in SENSITIVITY_ARMS:
        entry = aggregate.get(arm)
        if entry is None and arm == _MAY_BE_ABSENT and arm in aggregate:
            continue
        if not isinstance(entry, dict):
            failures.append(f"the verdict reports no {arm} arm: {entry!r:.80}")
            continue
        failures.extend(aggregate_failures(arm, entry, weeks=weeks))
        p = _number(entry.get("p_value"))
        if (
            p is not None
            and 0.0 < p <= 1.0
            and entry.get("significant") is not (p < AGGREGATE_P_THRESHOLD)
        ):
            failures.append(
                f"the {arm} arm's p = {p!r} against {AGGREGATE_P_THRESHOLD} reads "
                f"significant={entry.get('significant')!r}"
            )
    return failures


def read_phase4_verdict(envelope: Mapping[str, Any]) -> Phase4Reading:
    """Read the real Phase-4 verdict as the post-lock outcome assembly does, refusing it unless audited.

    The audits are :func:`phase4_verdict_failures`. The two booleans returned are re-derived from
    the verdict's numbers, which the audit has shown agree with its flags.

    Raises
    ------
    ValueError
        Listing every audit that fails.
    """
    failures = phase4_verdict_failures(envelope)
    if failures:
        raise ValueError("the Phase-4 verdict cannot be read: " + "; ".join(failures))
    result = envelope["result"]
    echo = result["config_echo"]
    p = float(result["aggregate"]["headline"]["p_value"])
    q = float(result["structure_q"])
    enriched = p < AGGREGATE_P_THRESHOLD
    return Phase4Reading(
        enrichment=enriched,
        event_independent_anomalies=(not enriched) and q > STRUCTURE_Q_BAND,
        p_value=p,
        structure_q=q,
        seasonal_amplitude=float(result["seasonal_amplitude"]),
        structure_empty_days=int(result["structure_empty_days"]),
        n_skipped=int(echo["n_skipped"]),
        n_partial=int(echo["n_partial"]),
        git_commit=str(envelope["git_commit"]),
        full_p_value=float(result["aggregate"]["headline"]["full"]["p_value"]),
        central_p_value=float(result["aggregate"]["headline"]["central"]["p_value"]),
        sensitivity_arm_p_values={
            arm: (
                None
                if result["aggregate"][arm] is None
                else float(result["aggregate"][arm]["p_value"])
            )
            for arm in SENSITIVITY_ARMS
        },
    )


# ------------------------------------------------------------------------ the clone's reading


def _clone_label_failures(label: object) -> list[str]:
    if not isinstance(label, dict):
        return [f"the verdict carries no clone label: {label!r}"]
    failures = _clone_identity_failures(label)
    if label.get("complete") is not True:
        failures.append(f"the clone label reads complete={label.get('complete')!r}")
    sha = label.get("label_sha256")
    if not isinstance(sha, str) or _SHA256_HEX.fullmatch(sha) is None:
        failures.append(f"the clone label names no label sha256: {sha!r}")
    return failures


def _clone_p_values(scan: Mapping[str, Any]) -> dict[str, float | None]:
    """Return the clone's §6.6 p for the headline and each arm, ``None`` for an absent arm."""
    aggregate = scan.get("aggregate")
    out: dict[str, float | None] = {}
    for arm in ARMS:
        entry = aggregate.get(arm) if isinstance(aggregate, dict) else None
        p = _number(entry.get("p_value")) if isinstance(entry, dict) else None
        out[arm] = p if p is not None and 0.0 <= p <= 1.0 else None
    return out


def _clone_reading_failures(result: Mapping[str, Any], scan: Mapping[str, Any]) -> list[str]:
    """Q against the single band, (c)'s two numbers and the headline's §6.6 p, as recorded."""
    failures = []
    headline = _clone_p_values(scan)["headline"]
    if headline is None:
        failures.append("the clone's §6.6 headline p is not a probability")
    raw_q = scan.get("structure_q")
    q = None if raw_q is None else _number(raw_q)
    band = result.get("single_band")
    if type(band) is not float or band != FIDELITY_SINGLE_BAND:
        failures.append(f"the clone's Q is read against {band!r}, not {FIDELITY_SINGLE_BAND}")
    if raw_q is not None and q is None:
        failures.append(f"the clone's Q {raw_q!r} is not a number")
    else:
        expected = None if q is None else q > FIDELITY_SINGLE_BAND
        if result.get("q_above_band") is not expected:
            failures.append(
                f"Q = {raw_q!r} against {FIDELITY_SINGLE_BAND} is above the band: {expected}; the "
                f"verdict reads {result.get('q_above_band')!r}"
            )
    diurnality = result.get("diurnality")
    if not isinstance(diurnality, dict) or any(
        _number(diurnality.get(k)) is None for k in ("acf_at_period", "tod_amplitude")
    ):
        failures.append(f"(c)'s diurnality was not measured: {diurnality!r}")
    echo = scan.get("config_echo")
    counts = {
        "n_skipped": echo.get("n_skipped") if isinstance(echo, dict) else None,
        "n_partial": echo.get("n_partial") if isinstance(echo, dict) else None,
        "structure_empty_days": scan.get("structure_empty_days"),
    }
    if not all(_count(v) for v in counts.values()):
        failures.append(f"the clone's counts {counts!r} are not all counts")
    return failures


def clone_verdict_failures(
    envelope: Mapping[str, Any],
    *,
    git_head: str | None = None,
    real_archive: Path | None = None,
) -> list[str]:
    """Return every reason ``envelope`` is not the main-set clone's scan verdict; empty is a pass.

    The identity checks, each reading one thing the verdict records:

    - it is the clone run's verdict (:data:`CLONE_CONTROL_ID`), at a known commit, and ``git_head``'s
      when given (the real run's composition passes its own);
    - it is **neither a dry run nor the real archive's**: both copies of ``synthetic_stand_in`` say
      ``False`` (the run read the main set and the registered calendar), the echo's
      ``pseudorandom_clone`` says ``True``, and its clone label names the one main-set clone,
      complete, with the label's sha256; given ``real_archive``, the archive it read is another;
    - its **registered constants** are
      :data:`~gcpsig.controls.runners.phase4_anomaly_scan.PREREGISTERED_ECHO`, its **span** is the
      main set and its **calendar** the registered one, as the real verdict's must be.

    And the two things it carries: Q read against the single-replicate band, 18.42, re-derived from
    the number, and (c)'s two numbers measured; the counts are counts.
    """
    if envelope.get("control_id") != CLONE_CONTROL_ID:
        return [f"control_id {envelope.get('control_id')!r} is not {CLONE_CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, dict):
        return ["the verdict has no result"]
    scan = result.get("scan")
    if not isinstance(scan, dict):
        return ["the clone's verdict has no scan"]
    echo = scan.get("config_echo")
    if not isinstance(echo, dict):
        return ["the clone's scan has no config_echo"]
    failures = _commit_failures(envelope)
    if not failures and git_head is not None and envelope.get("git_commit") != git_head:
        failures.append(
            f"the clone's scan was composed at {envelope.get('git_commit')!r}, not at the real "
            f"run's commit {git_head!r}"
        )
    if scan.get("synthetic_stand_in") is not False or echo.get("synthetic_stand_in") is not False:
        failures.append(
            "the clone's run is a dry run: synthetic_stand_in reads "
            f"{scan.get('synthetic_stand_in')!r} and its echo {echo.get('synthetic_stand_in')!r}"
        )
    if echo.get("pseudorandom_clone") is not True:
        failures.append(
            "the scan is not the clone's: its echo's pseudorandom_clone reads "
            f"{echo.get('pseudorandom_clone')!r}"
        )
    failures.extend(_clone_label_failures(result.get("clone_label")))
    if real_archive is not None:
        recorded = echo.get("archive_dir")
        if not isinstance(recorded, str) or Path(recorded).resolve() == real_archive.resolve():
            failures.append(
                f"the clone's scan read {recorded!r}, which is not another archive than the real "
                f"run's {real_archive}"
            )
    failures.extend(_registered_value_failures(echo))
    failures.extend(_span_failures(echo))
    failures.extend(_calendar_failures(echo))
    failures.extend(_clone_reading_failures(result, scan))
    return failures


@dataclass(frozen=True)
class Phase4CloneReading:
    """The main-set clone's scan, as reported beside Outcome 5 (§6.8 item 5 (a-iv) and (c)).

    Attributes
    ----------
    structure_q, q_above_band, single_band
        The single-replicate Q, whether it lies above the single-replicate band, and the band,
        18.42; ``None`` twice when Q is unread. Reported beside Outcome 5's Q; gates nothing.
    structure_empty_days
        The days with no scored window, which Q leaves out.
    acf_at_period, tod_amplitude
        (c) on the clone: the 24-h autocorrelation and the time-of-day amplitude.
    n_skipped, n_partial
        The clone's two unscored counts over the whole grid, holdout included: its coverage's
        damage.
    clone_mean, clone_chi2
        The clone's mean and χ² against Binomial(200, ½), from its label.
    p_values
        The clone's §6.6 p, the headline's and each sensitivity arm's
        (:data:`~gcpsig.controls.runners.phase4_anomaly_scan.ARMS`), ``None`` for an arm with no
        scored event. A null replicate's p, reported as (a-iv) reports each replicate's, gating
        nothing (the owner's decision on the clone-arm build's fifth question, 2026-11-28).
    git_commit
        The commit the clone's verdict names.
    """

    structure_q: float | None
    q_above_band: bool | None
    single_band: float
    structure_empty_days: int
    acf_at_period: float
    tod_amplitude: float
    n_skipped: int
    n_partial: int
    clone_mean: float | None
    clone_chi2: float | None
    p_values: dict[str, float | None]
    git_commit: str


def read_clone_verdict(envelope: Mapping[str, Any]) -> Phase4CloneReading:
    """Read the main-set clone's scan verdict, refusing it unless it passes its audit.

    The audit is :func:`clone_verdict_failures`; Q's reading is re-derived from the number.

    Raises
    ------
    ValueError
        Listing every audit that fails.
    """
    failures = clone_verdict_failures(envelope)
    if failures:
        raise ValueError("the clone's verdict cannot be read: " + "; ".join(failures))
    result = envelope["result"]
    scan = result["scan"]
    echo = scan["config_echo"]
    label = result["clone_label"]
    q = None if scan.get("structure_q") is None else float(scan["structure_q"])
    return Phase4CloneReading(
        structure_q=q,
        q_above_band=None if q is None else q > FIDELITY_SINGLE_BAND,
        single_band=float(FIDELITY_SINGLE_BAND),
        structure_empty_days=int(scan["structure_empty_days"]),
        acf_at_period=float(result["diurnality"]["acf_at_period"]),
        tod_amplitude=float(result["diurnality"]["tod_amplitude"]),
        n_skipped=int(echo["n_skipped"]),
        n_partial=int(echo["n_partial"]),
        clone_mean=_number(label.get("mean")),
        clone_chi2=_number(label.get("chi2")),
        p_values=_clone_p_values(scan),
        git_commit=str(envelope["git_commit"]),
    )
