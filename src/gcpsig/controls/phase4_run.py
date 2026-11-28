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
   run off the main set, or on another calendar, is refused there. Then the scorer is fitted once on
   the uniform 10% holdout at the production defaults, and the fit and its record are written once.
2. :func:`scan_block` — one array task: a block of the plan's date-range chunks scored on that one
   fit, each chunk saved with its own record as it finishes
   (:func:`~gcpsig.controls.phase4_scan_run.scan_and_save_chunks`), so a resubmitted block scans only
   what is missing. A chunk over ``[s, e + 600 s)`` scores exactly the windows starting in
   ``[s, e)``, so the chunks concatenate to the whole scan, byte for byte (tested there).
3. :func:`compose_run` — the fit's record and every chunk's read, all naming the composing commit and
   the fit's archive; the two unscored counts summed over the chunks; the field formed from the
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

What this does not check
------------------------
Which archive ran: the archive is a path, recorded and compared between steps, and nothing ties it
to the cleaned GCP archive, as nothing does for the runner (its ``synthetic_stand_in`` flag is
self-declared). And the Lock-in clause's order — the main-set clone pushed through the scan before
the real scan's result is read (§6.8 item 5 (a-iv), amendment 2026-11-13, fourth entry) — is not
enforced here: that clone's scan has no driver or record yet (``s1-phase4-pseudorandom-arms``).

References
----------
- ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, 2026-10-02, 2026-10-10, 2026-11-15 and
  2026-11-27, second entry), §6.8 item 5 (a-iv), §2.2, §4.3, §7.4 Outcome 5, the Lock-in clause.
- ``docs/amendments.md`` 2026-10-02 (K2: the real verdict is read after lock-in; K4: the span).
- ``docs/phase4_diagnostics.md`` 2026-09-26 (third entry: the per-window costs that size the
  chunks).
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, TypeGuard

from gcpsig.anomaly import scan as scan_module
from gcpsig.anomaly.enrichment import AGGREGATE_P_THRESHOLD, STRUCTURE_Q_BAND, EventWindow
from gcpsig.anomaly.scan import HOLDOUT_FRACTION, STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.anomaly.score import K_NEIGHBORS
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
from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE, VerdictPayload, run_provenance
from gcpsig.controls.runners.phase4_anomaly_scan import (
    CONTROL_ID,
    PREREGISTERED_ECHO,
    Phase4AnomalyScanResult,
    check_phase4_inputs,
    compose_phase4_anomaly_scan,
    write_phase4_anomaly_scan_verdict,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_CALENDAR_SHA256 as PHASE4_CALENDAR_SHA256,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    PHASE4_REJECTED_SHA256 as PHASE4_REJECTED_SHA256,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    events_digest,
    load_calendar,
    load_main_set_calendar,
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


@dataclass(frozen=True)
class Phase4RunPlan:
    """A run's span, kind and chunking, fixed at the fit and read back by every later step.

    ``chunk_days`` and ``per_block`` lay out the work only: the chunks concatenate to the whole scan
    byte for byte, so they change no score.

    Raises
    ------
    TypeError
        If ``synthetic_stand_in`` is not a ``bool``.
    ValueError
        If ``chunk_days`` or ``per_block`` is not positive.
    """

    grid: ControlGrid
    synthetic_stand_in: bool
    chunk_days: int = SCAN_CHUNK_DAYS
    per_block: int = CHUNKS_PER_BLOCK

    def __post_init__(self) -> None:
        """Validate the kind and the chunking."""
        if type(self.synthetic_stand_in) is not bool:
            raise TypeError(f"synthetic_stand_in must be a bool; got {self.synthetic_stand_in!r}")
        for name in ("chunk_days", "per_block"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive int; got {value!r}")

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
        "chunk_days": plan.chunk_days,
        "per_block": plan.per_block,
    }


def plan_from_record(doc: Mapping[str, Any]) -> Phase4RunPlan:
    """Rebuild the plan a fit record carries.

    Raises
    ------
    ValueError
        If the record has no plan, or its plan is malformed.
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


def fit_run(
    archive_dir: Path,
    out_dir: Path,
    plan: Phase4RunPlan,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Check the run's inputs, fit the scorer once on the holdout, and write the fit and its record.

    The checks are the runner's (:func:`check_phase4_inputs`), before the fit: a real run reads the
    main set and the registered calendar. The fit is the runner's call at the production defaults
    (holdout seed, fraction, ``k``, window, stride). The record names the plan, the archive
    (resolved), the calendar's two digests, the fit's values and counts, and ``git_head``; it is
    written last, whole or not at all, after ``before_record`` (the driver's check that its code did
    not move), so a fit with no record is a job killed between the two and is fitted again.

    Raises
    ------
    TypeError, ValueError
        As :func:`check_phase4_inputs`, before the fit.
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
    archive = Path(archive_dir)
    if not archive.is_dir():
        raise FileNotFoundError(f"archive_dir does not exist: {archive}")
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
        "seed": int(RNG_SEED),
        "holdout_fraction": float(HOLDOUT_FRACTION),
        "k_neighbors": int(fit.scorer.k),
        "n_holdout": len(fit.holdout_window_starts),
        "n_holdout_signatures_fit": int(fit.n_holdout_signatures_fit),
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

    Raises
    ------
    FileNotFoundError
        If the run is not fitted.
    ValueError
        If ``index`` is not a block of the plan, ``archive_dir`` is not the archive the run was
        fitted on, or the fit was made at another commit than ``git_head``: chunks scanned there
        could never be composed with it.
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


def compose_run(
    out_dir: Path,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
) -> Phase4AnomalyScanResult:
    """Compose the run's chunks into the §6.6 result, as the one-process runner composes its scan.

    The fit's record and every planned chunk's own record must name ``git_head``, the composing
    commit, so the verdict's commit names the code that computed every part; and every chunk's
    record must name the fit's archive. The events must be the ones the fit read, by both digests.
    The two unscored counts are the chunks' sums. The field is formed from the chunk files, which
    must be the plan's, and the result is
    :func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan` of it with the
    fit's recorded values, which checks the inputs again: a real run is refused off the main set or
    on any calendar but the registered one.

    Raises
    ------
    FileNotFoundError
        If the run is not fitted.
    ValueError
        If a record names another commit or archive, a planned chunk has no record of its own, a
        chunk record's counts are not counts, the events are not the fit's, the chunk files are not
        the plan's (:func:`~gcpsig.controls.phase4_scan_run.replicate_field`), or the runner's
        composition refuses.
    TypeError
        If the composition refuses its inputs' types.
    """
    fit_doc = read_fit_record(out_dir)
    plan = plan_from_record(fit_doc)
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
    return compose_phase4_anomaly_scan(
        score_field,
        start_date=plan.grid.start,
        end_date=plan.grid.end,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=plan.synthetic_stand_in,
        archive_dir=str(archive.resolve()),
        holdout_size=int(fit_doc["n_holdout"]),
        n_skipped=n_skipped,
        n_partial=n_partial,
        holdout_fraction=float(fit_doc["holdout_fraction"]),
        k_neighbors=int(fit_doc["k_neighbors"]),
        seed=int(fit_doc["seed"]),
    )


def write_run_verdict(
    result: Phase4AnomalyScanResult, out_dir: Path, *, git_commit: str, notes: str = ""
) -> VerdictPayload:
    """Write the run's verdict once, naming ``git_commit``: never over an existing one.

    Raises
    ------
    FileExistsError
        If the verdict exists.
    """
    return write_phase4_anomaly_scan_verdict(
        result, out_dir / VERDICT_FILE, allow_overwrite=False, notes=notes, git_commit=git_commit
    )


def run_status(out_dir: Path) -> dict[str, Any]:
    """Return the run's progress: fitted, chunks done of the plan's, verdict written."""
    rep = run_dir(out_dir)
    if not (rep / FIT_RECORD).exists():
        return {"fitted": False, "chunks_done": 0, "chunks": None, "verdict": False}
    plan = plan_from_record(read_record(rep / FIT_RECORD))
    recorded = recorded_chunks(out_dir, RUN_REPLICATE)
    chunks = plan.chunks()
    done = sum(
        c.index in recorded and chunk_path(out_dir, RUN_REPLICATE, c).exists() for c in chunks
    )
    return {
        "fitted": (rep / FIT_PICKLE).exists(),
        "chunks_done": done,
        "chunks": len(chunks),
        "blocks": len(plan.blocks()),
        "verdict": (out_dir / VERDICT_FILE).exists(),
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
        The two unscored counts: windows with no feature, and windows with some complete sub-paths
        but not all (amendment 2026-11-27, second entry).
    git_commit
        The commit the verdict names.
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


def phase4_verdict_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every reason the post-lock assembly cannot read ``envelope`` as the real Phase-4 run.

    Each check reads one thing the verdict records, and an empty list is a pass:

    - it is the Phase-4 run's verdict, at a known commit, and **real**: both copies of
      ``synthetic_stand_in`` say ``False`` (a dry run is the lock-in gate's to audit);
    - its **registered constants** are the lock-in gate's Phase-4 row, the runner's
      :data:`~gcpsig.controls.runners.phase4_anomaly_scan.PREREGISTERED_ECHO`, compared exactly;
    - its **span** is the main set (``s1-phase4-run-span``);
    - its **calendar** is the registered one, ``calendar_sha256`` against ``PHASE4_CALENDAR_SHA256``
      and ``rejected_sha256`` against ``PHASE4_REJECTED_SHA256`` (``s1-phase4-calendar``);
    - its **counts** account for the grid: scored, held out, unscored for no feature, unscored as
      partial, and the :data:`END_POSITIONS` overrunning end positions sum to the headline's grid
      positions, and the headline scored the windows the scan did. A verdict without the partial
      count was scored before amendment 2026-11-27 (second entry) and is refused;
    - its **zone** is the headline p's against 0.01, and **Outcome 5's** reading is Q's against
      18.42 beside it, re-derived from the numbers rather than read from the producer's flags.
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
    commit = envelope.get("git_commit")
    if not isinstance(commit, str) or not commit or commit == GIT_COMMIT_UNAVAILABLE:
        failures.append(f"the verdict names no commit: {commit!r}")
    if result.get("synthetic_stand_in") is not False or echo.get("synthetic_stand_in") is not False:
        failures.append(
            "the verdict is not a real run: synthetic_stand_in reads "
            f"{result.get('synthetic_stand_in')!r} and its echo {echo.get('synthetic_stand_in')!r}"
        )
    failures.extend(_registered_value_failures(echo))
    failures.extend(_span_failures(echo))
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

    aggregate = result.get("aggregate")
    headline = aggregate.get("headline") if isinstance(aggregate, dict) else None
    if not isinstance(headline, dict):
        failures.append("the verdict has no headline arm")
        return failures
    counts: dict[str, object] = {
        k: echo.get(k) for k in ("n_scored", "holdout_size", "n_skipped", "n_partial")
    }
    values = [v for v in counts.values() if _count(v)]
    if len(values) != len(counts):
        failures.append(f"the counts {counts!r} are not all counts")
    else:
        grid_windows = headline.get("n_grid_windows")
        total = sum(values) + END_POSITIONS
        if total != grid_windows or headline.get("n_windows_scored") != counts["n_scored"]:
            failures.append(
                f"the counts {counts!r} and {END_POSITIONS} end positions do not account for the "
                f"headline's {grid_windows!r} grid positions, of which it scored "
                f"{headline.get('n_windows_scored')!r}"
            )

    p = _number(headline.get("p_value"))
    q = _number(result.get("structure_q"))
    if p is None or not 0.0 < p <= 1.0:
        failures.append(f"the headline p {headline.get('p_value')!r} is not a probability")
    else:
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
    )
