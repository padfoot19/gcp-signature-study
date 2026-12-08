r"""Orchestration of §6.8.5's real-scan parts: (a-iv) scan fidelity, (c) diurnality, scan recall.

Each part reads full-archive pseudo-archives through the production scan → score path, at about
560 core-hours a replicate (``docs/phase4_diagnostics.md`` 2026-09-26, third entry). A replicate
therefore runs in steps a cluster array can share:

1. :func:`emit_replicate` — the span, 30 eggs, the diurnal network composition of §6.8.5 (c), the
   binomial null. The recall replicate adds generator-(ii) plants in their integer form:
   :func:`plant_overlays` turns window positions into
   :class:`~gcpsig.controls.synthetic.SecondOverlay` s.
2. :func:`fit_replicate` — the production holdout fit, once per replicate, at the production
   defaults (holdout seed, fraction, ``k``).
3. :func:`scan_chunk` — the production scan over one date range with that one fit.
   :func:`scan_chunks` lays out the ranges. A scan over ``[s, e + 600 s)`` scores exactly the
   windows starting in ``[s, e)``, so the chunks concatenate to the whole scan, byte for byte
   (tested); :func:`scan_and_save_chunks` runs them over a fork pool and saves each as it
   finishes. *(This named ``scan_chunks_parallel``, which no production path called, until
   2026-10-30: the ``controls/`` round, chunk 2, lens 1, K6.)*
4. :func:`replicate_field` — the chunks' scores, checked complete and concatenated in order, as
   the §6.6 field. Normal scores come from one ranking of every scored window, so the field is
   formed only once every chunk is in; :func:`save_chunk` and :func:`load_chunk` keep the chunks,
   and the field is rebuilt from them wherever it is read.

The control's own functions then read the fields: :func:`scan_fidelity` over the three null
fields, :func:`diurnality_from_field`, and :func:`scan_recall` on the recall field's planted
windows (:func:`planted_scores`).

References
----------
- ``docs/pre_registration.md`` §6.8 item 5 as amended 2026-09-26; §6.6.
- ``docs/amendments.md`` 2026-09-26 (the split; (a-iv)'s band; recall on its own replicate).
- ``docs/phase4_diagnostics.md`` 2026-09-26 (third entry: the per-window costs that size the
  chunks).
"""

from __future__ import annotations

import io
import json
import multiprocessing as mp
import os
import pickle
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.acquisition._gcp_format import SECONDS_PER_DAY
from gcpsig.anomaly.enrichment import AggregateScoreField, EventWindow, build_aggregate_score_field
from gcpsig.anomaly.scan import (
    STRIDE_SECONDS,
    WINDOW_SECONDS,
    HoldoutFit,
    ScanResult,
    WindowFeatures,
    fit_holdout_scorer,
    run_scan,
)
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_fields import ControlGrid, diurnal_offline_mask
from gcpsig.controls.runners._verdict import GIT_COMMIT_UNAVAILABLE, code_commit
from gcpsig.controls.runners.phase4_enrichment_control import (
    FIDELITY_REPLICATES,
    SCAN_ARCHIVE_STREAM,
    DiurnalityResult,
    ScanFidelity,
    ScanRecall,
    diurnality_from_field,
    recall_placements,
    scan_fidelity,
    scan_recall,
)
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    EmittedArchive,
    PseudoArchiveEmitter,
    SecondOverlay,
    TrialSumGenerator,
)

#: Eggs in a real-scan replicate: the §6.8.7 calibration network, as the sizing job used.
N_EGGS: Final[int] = 30
#: Days per scan chunk: ≈24k scored windows at ≈1.3 s each (read and full-corpus query) ≈ 9 h.
SCAN_CHUNK_DAYS: Final[int] = 92
#: Chunks per scan array task: one per worker of a 12-core job.
CHUNKS_PER_BLOCK: Final[int] = 12
#: (a-iv)'s null replicates are 0, 1 and 2; the recall replicate is the next.
FIDELITY_REPLICATE_IDS: Final[tuple[int, ...]] = tuple(range(FIDELITY_REPLICATES))
RECALL_REPLICATE: Final[int] = FIDELITY_REPLICATES
# The replicates' archives draw seed stream ``SCAN_ARCHIVE_STREAM`` (70), apart from the
# control's (30-34, 101, 110-116), the design measurements' (1, 10-16; amendment 2026-10-21), the
# kNN archives' (40-46) and the response archives' (60-62). It is the control module's, which the
# §6.8.5 verdict echoes for the lock-in gate (§11; the ``controls/`` round, chunk 2, lens 1, K2).

#: The records the scan driver writes beside a replicate's chunks: the archive's emission (copied
#: from the archive root when the replicate is fitted), the scorer's fit, and one per scan block
#: run. Each carries ``provenance.git_head``, which :func:`scan_part_commit` reads.
EMIT_RECORD: Final[str] = "emitted.json"
FIT_RECORD: Final[str] = "fit.json"
_BLOCK_RECORD: Final[str] = "block_{index:02d}_{stamp}.json"
_BLOCK_RECORDS: Final[str] = "block_*.json"
#: Each chunk's own record, written after its scores: the commit and the archive that scanned it.
#: A block's record is written only when the whole block finishes, so a killed block's finished
#: chunks were claimed by nothing and its replicate could never be composed (lens 4, S3).
_CHUNK_RECORD: Final[str] = "chunk_{index:03d}.json"
#: The real-scan parts a verdict composes, and the replicates whose records name each one's commit.
#: (c), diurnality, is read on (a-iv)'s replicate 0 and shares its commit.
SCAN_PART_REPLICATES: Final[dict[str, tuple[int, ...]]] = {
    "fidelity": FIDELITY_REPLICATE_IDS,
    "recall": (RECALL_REPLICATE,),
}


def replicate_seed(replicate: int, *, seed: int = RNG_SEED) -> int:
    """Return the archive seed of real-scan replicate ``replicate``."""
    state = np.random.SeedSequence([seed, SCAN_ARCHIVE_STREAM, replicate]).generate_state(
        1, np.uint64
    )
    return int(state[0])


def _last_day(grid: ControlGrid) -> date:
    return (grid.start + timedelta(days=grid.n_days - 1)).date()


def window_seconds_mask(
    grid: ControlGrid, positions: Sequence[int] | npt.NDArray[np.int64]
) -> dict[date, npt.NDArray[np.bool_]]:
    """Return, per day, the seconds covered by the 900-s windows at the grid ``positions``.

    Raises
    ------
    ValueError
        If a position is off the grid.
    """
    pos = np.asarray(positions, dtype=np.int64)
    if pos.size and (pos.min() < 0 or pos.max() >= grid.n_windows):
        raise ValueError(
            f"positions must lie in [0, {grid.n_windows}); got {pos.min()}..{pos.max()}"
        )
    covered = np.zeros(grid.n_days * SECONDS_PER_DAY, dtype=np.bool_)
    for p in pos:
        s = int(p) * STRIDE_SECONDS
        covered[s : s + WINDOW_SECONDS] = True
    by_day = covered.reshape(grid.n_days, SECONDS_PER_DAY)
    return {
        (grid.start + timedelta(days=int(d))).date(): by_day[d].copy()
        for d in np.flatnonzero(by_day.any(axis=1))
    }


def plant_overlays(
    grid: ControlGrid,
    groups: Sequence[tuple[Sequence[int] | npt.NDArray[np.int64], float]],
    *,
    plant: Callable[[float], TrialSumGenerator],
) -> tuple[SecondOverlay, ...]:
    """Return one overlay per ``(positions, rho)`` group, planting its windows whole.

    Every second of each window is drawn from ``plant(rho)``: the recall replicate's
    :class:`~gcpsig.controls.synthetic.SharedCoinInterEggGenerator` (generator (ii) with the null's
    integer marginal), or :class:`~gcpsig.controls.synthetic.InterEggCorrelationGenerator` for the
    2026-09-27 measurements. Required, not defaulted: the two differ in what the scan sees, so a
    caller names which it plants. Groups whose windows share a second are refused by the emitter.
    """
    return tuple(
        SecondOverlay(plant(rho), window_seconds_mask(grid, positions)) for positions, rho in groups
    )


def emit_replicate(
    archive_dir: Path,
    grid: ControlGrid,
    replicate: int,
    *,
    overlays: Sequence[SecondOverlay] = (),
    seed: int = RNG_SEED,
) -> EmittedArchive:
    """Emit replicate ``replicate``'s archive: 30 eggs, diurnal composition, the binomial null."""
    emitter = PseudoArchiveEmitter(
        out_dir=archive_dir,
        egg_ids=tuple(range(1, N_EGGS + 1)),
        offline=diurnal_offline_mask(N_EGGS),
    )
    return emitter.emit(
        grid.start.date(),
        _last_day(grid),
        BinomialNullGenerator(),
        seed=replicate_seed(replicate, seed=seed),
        overlays=overlays,
    )


def fit_replicate(archive_dir: Path, grid: ControlGrid, holdout_cache_dir: Path) -> HoldoutFit:
    """Fit the production scorer on the replicate's whole span, at the production defaults."""
    return fit_holdout_scorer(
        archive_dir, grid.start, grid.end, holdout_cache_dir=holdout_cache_dir
    )


@dataclass(frozen=True)
class ScanChunk:
    """The windows starting in ``[start, end)``; ``index`` orders the chunks."""

    index: int
    start: datetime
    end: datetime


def scan_chunks(grid: ControlGrid, *, chunk_days: int = SCAN_CHUNK_DAYS) -> list[ScanChunk]:
    """Split the grid into whole-day ranges of ``chunk_days`` days, the last one shorter.

    Raises
    ------
    ValueError
        If ``chunk_days`` is not positive.
    """
    if chunk_days < 1:
        raise ValueError(f"chunk_days must be positive; got {chunk_days}")
    return [
        ScanChunk(
            i,
            grid.start + timedelta(days=first),
            grid.start + timedelta(days=min(first + chunk_days, grid.n_days)),
        )
        for i, first in enumerate(range(0, grid.n_days, chunk_days))
    ]


def chunk_span(grid: ControlGrid, chunk: ScanChunk) -> dict[str, str]:
    """Return the span a chunk is scanned on, as its record names it: the grid's and the chunk's.

    :func:`scan_chunk` scores the windows starting in ``[chunk.start, chunk.end)`` and reads the
    final chunk to the grid's end, so the two together fix what a chunk could score. Each chunk's
    record carries this (:func:`scan_and_save_chunks`), and :func:`load_replicate_field` holds it to
    the plan's (review round 13, I1).
    """
    return {
        "grid_start": grid.start.isoformat(),
        "grid_end": grid.end.isoformat(),
        "start": chunk.start.isoformat(),
        "end": chunk.end.isoformat(),
    }


def scan_chunk(
    archive_dir: Path,
    fit: HoldoutFit,
    grid: ControlGrid,
    chunk: ScanChunk,
    *,
    features: WindowFeatures | None = None,
) -> ScanResult:
    """Score the windows starting in the chunk, as the whole scan scores them.

    A window starting at ``t`` reads ``[t, t + 900 s)``, so the last one starting before ``end``
    needs data to ``end + 600 s``; the final chunk ends where the whole scan does. ``features`` is
    :func:`~gcpsig.anomaly.scan.run_scan`'s: §8's arms pass theirs
    (:mod:`gcpsig.controls.phase4_arms`), and every other caller leaves it out.
    """
    final = chunk.end >= grid.end
    until = grid.end if final else chunk.end + timedelta(seconds=WINDOW_SECONDS - STRIDE_SECONDS)
    return run_scan(
        archive_dir,
        chunk.start,
        until,
        fit.scorer,
        holdout_window_starts=fit.holdout_window_starts,
        features=features,
    )


@dataclass(frozen=True)
class ScanBlock:
    """One array task's work: a run of one replicate's chunks."""

    replicate: int
    chunks: tuple[ScanChunk, ...]


def scan_blocks(
    grid: ControlGrid,
    replicates: Sequence[int],
    *,
    chunk_days: int = SCAN_CHUNK_DAYS,
    per_block: int = CHUNKS_PER_BLOCK,
) -> list[ScanBlock]:
    """Return the scan array's table: each replicate's chunks in runs of ``per_block``.

    Raises
    ------
    ValueError
        If ``per_block`` is not positive.
    """
    if per_block < 1:
        raise ValueError(f"per_block must be positive; got {per_block}")
    chunks = scan_chunks(grid, chunk_days=chunk_days)
    return [
        ScanBlock(r, tuple(chunks[i : i + per_block]))
        for r in replicates
        for i in range(0, len(chunks), per_block)
    ]


_CONTEXT: dict[str, Any] = {}


def _scan_one(chunk: ScanChunk) -> ScanResult:
    return scan_chunk(
        _CONTEXT["archive"],
        _CONTEXT["fit"],
        _CONTEXT["grid"],
        chunk,
        features=_CONTEXT.get("features"),
    )


def write_exclusive(path: Path, data: bytes) -> None:
    """Write ``path`` whole or not at all, refusing to replace a file already there.

    The bytes go to a temporary sibling first, linked into place, so a job killed mid-write
    leaves at most the temporary, never a partial ``path`` that a resumed run counts as done
    (lens 4, S3: chunks and fits were written in place). The link is the refusal: it fails if
    ``path`` exists, at the instant it would be made, so of two writers racing one path (a
    resubmitted array beside a subjob still running) exactly one lands. This checked
    ``path.exists()`` and then renamed, which replaces whatever is there: two writers past the
    check both succeeded, the second silently replacing the first's record, in 100 of 100 forked
    races (the ``scripts/`` round, lens 8, L3). The temporary's name is unique, not the process
    id, which two nodes' jobs can share. A filesystem without hard links raises ``OSError``.

    Raises
    ------
    FileExistsError
        If ``path`` exists.
    """
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def chunk_record_path(scan_dir: Path, replicate: int, chunk: ScanChunk) -> Path:
    """Return where a chunk's record (its commit and archive) is kept, beside its scores."""
    return replicate_dir(scan_dir, replicate) / _CHUNK_RECORD.format(index=chunk.index)


def _scan_and_save(job: tuple[ScanChunk, Path, Path, dict[str, str]]) -> tuple[int, int]:
    chunk, path, record, provenance = job
    result = _scan_one(chunk)
    save_chunk(result, path)
    doc = {
        "chunk": chunk.index,
        # What the scan read: the grid and the chunk :func:`_scan_one` was given.
        "span": chunk_span(_CONTEXT["grid"], chunk),
        "n_skipped_windows": result.n_skipped_windows,
        "n_partial_windows": result.n_partial_windows,
        "provenance": provenance,
    }
    try:
        write_exclusive(record, json.dumps(doc, indent=1).encode("utf-8"))
    except BaseException:
        # Another job's record landed during this scan, and it does not name these scores, so they
        # do not stay beside it (the ``controls/`` round, chunk 2, lens 3, I1). Nor beside one that
        # lands after a failed write, a full disk's as much as a race's (lens 8, L1).
        path.unlink(missing_ok=True)
        raise
    return chunk.index, result.n_skipped_windows


def scan_and_save_chunks(
    archive_dir: Path,
    fit: HoldoutFit,
    grid: ControlGrid,
    chunks: Sequence[ScanChunk],
    scan_dir: Path,
    replicate: int,
    *,
    workers: int,
    git_head: str | None = None,
    features: WindowFeatures | None = None,
) -> dict[int, int]:
    """Scan the chunks not yet recorded, saving each as it finishes; return skipped-window counts.

    A job killed part-way keeps the chunks it finished, and a rerun scans only the rest. A chunk is
    done when its scores and its record are both written (:func:`recorded_chunks`); scores with no
    record, which a kill between the two leaves, are removed and the chunk is scanned again. So is a
    record with no scores: the rescan's scores used to land and its record be refused, which left
    them beside the old commit, composed as that commit's and read as done (the ``controls/`` round,
    chunk 2, lens 3, I1). A chunk a finished block claims, whose scores are gone, is refused: a
    claim cannot be removed, so a rescan interrupted between its scores and its record would read as
    done and compose as the claim's commit (lens 8, L1). Each chunk's record names ``archive_dir``, resolved here because a relative
    path means something only at this job (I2), and ``git_head``, the commit the calling task
    started at, or failing one the commit current at this call (:func:`scan_part_commit`). The scan
    driver passes its start commit: resolved here, a commit landing after the task started labelled
    chunks the old code computed (the ``scripts/`` round, chunk 3, lens 8, L3). The record names the
    span the chunk was scanned on, ``grid`` and the chunk (:func:`chunk_span`), which
    :func:`load_replicate_field` reads (review round 13, I1). ``features`` is
    :func:`scan_chunk`'s, set for every call, so a call without one never reads a feature an
    earlier call in the process left behind.

    Raises
    ------
    ValueError
        If a finished block's record claims a chunk whose scores are gone. Moving that record aside
        allows the rescan, of that chunk and of every other it claimed with no record of its own: on
        a scan made before chunk records, the whole block's scores are removed and scanned again.
    """
    rep = replicate_dir(scan_dir, replicate)
    rep.mkdir(parents=True, exist_ok=True)
    done = recorded_chunks(scan_dir, replicate)
    claims, _ = _legacy_claims(rep)
    todo = []
    for c in chunks:
        if c.index in done and chunk_path(scan_dir, replicate, c).exists():
            continue
        if c.index in claims:
            raise ValueError(
                f"replicate {replicate}: chunk {c.index}'s scores are gone and "
                f"{claims[c.index][0][0].name} claims it; moving that record aside rescans it and "
                "every other chunk it claimed with no record of its own"
            )
        chunk_path(scan_dir, replicate, c).unlink(missing_ok=True)  # scores with no record
        chunk_record_path(scan_dir, replicate, c).unlink(missing_ok=True)  # a record with no scores
        todo.append(c)
    provenance = {
        "git_head": git_head if git_head is not None else code_commit(),
        "archive": str(Path(archive_dir).resolve()),
    }
    jobs = [
        (
            c,
            chunk_path(scan_dir, replicate, c),
            chunk_record_path(scan_dir, replicate, c),
            provenance,
        )
        for c in todo
    ]
    _CONTEXT.update(archive=archive_dir, fit=fit, grid=grid, features=features)
    if workers <= 1 or len(jobs) <= 1:
        return dict(_scan_and_save(j) for j in jobs)
    with mp.get_context("fork").Pool(min(workers, len(jobs))) as pool:
        return dict(pool.imap_unordered(_scan_and_save, jobs, chunksize=1))


def replicate_field(
    frames: Mapping[int, pd.DataFrame],
    grid: ControlGrid,
    *,
    chunk_days: int = SCAN_CHUNK_DAYS,
) -> AggregateScoreField:
    """Form the §6.6 field from every chunk's scores, keyed by chunk index.

    The span each chunk was scanned on is not seen here: chunks scanned on a shorter span keep the
    plan's indices, and :func:`load_replicate_field`, which every caller reaches this through,
    holds each chunk's record to the plan's span. A day with no scored window is the archive's to
    give, and is kept: §6.6 reads such a day as having none (review round 13, I1).

    Raises
    ------
    ValueError
        If a chunk is missing or unplanned — a field from part of the span would rank its windows
        among the wrong set — or, through the field's own checks, if a window repeats.
    """
    planned = {c.index for c in scan_chunks(grid, chunk_days=chunk_days)}
    if set(frames) != planned:
        missing, extra = sorted(planned - set(frames)), sorted(set(frames) - planned)
        raise ValueError(f"chunks missing {missing[:5]} or unplanned {extra[:5]}")
    scores = pd.concat([frames[i] for i in sorted(frames)], ignore_index=True)
    return build_aggregate_score_field(scores, start_date=grid.start, end_date=grid.end)


def save_chunk(result: ScanResult, path: Path) -> None:
    """Write a chunk's scores as parquet, refusing to overwrite a chunk already there.

    The field is not kept: its normal scores come from ranking every chunk together, so it is
    rebuilt from the chunks by :func:`replicate_field` whenever it is read.

    Written whole or not at all (:func:`write_exclusive`).

    Raises
    ------
    FileExistsError
        If ``path`` exists.
    """
    buffer = io.BytesIO()
    result.scores.to_parquet(buffer, index=False)
    write_exclusive(path, buffer.getvalue())


def load_chunk(path: Path) -> pd.DataFrame:
    """Read a chunk's scores written by :func:`save_chunk`."""
    return pd.read_parquet(path)


def replicate_dir(scan_dir: Path, replicate: int) -> Path:
    """Return the directory holding one replicate's fit and chunks."""
    return scan_dir / f"rep{replicate:02d}"


def block_record_name(index: int, stamp: str) -> str:
    """Return the file name of scan block ``index``'s record, for a run started at ``stamp``."""
    return _BLOCK_RECORD.format(index=index, stamp=stamp)


def read_record(path: Path) -> dict[str, Any]:
    """Return a driver record's JSON object.

    Raises
    ------
    ValueError
        If the file is not JSON, or its JSON is not an object (the ``scripts/`` round, lens 3, I6:
        a list raised ``AttributeError`` where the callers document ``ValueError``).
    """
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path} is not a JSON object")
    return doc


def _resolved(path: str) -> str:
    """Return a recorded archive's real path.

    A relative path says where the archive was only at the job that wrote it. Resolved here it
    named the composer's working directory, so a fit and chunks recorded at two directories
    composed as one archive (the ``controls/`` round, chunk 2, lens 3, I2).

    Raises
    ------
    ValueError
        If ``path`` is not absolute.
    """
    if not Path(path).is_absolute():
        raise ValueError(f"a recorded archive must be an absolute path; got {path!r}")
    return str(Path(path).resolve())


def _record_head(path: Path, doc: Mapping[str, Any]) -> str:
    provenance = doc.get("provenance")
    head = provenance.get("git_head") if isinstance(provenance, dict) else None
    if not isinstance(head, str) or not head or head == GIT_COMMIT_UNAVAILABLE:
        raise ValueError(f"{path} names no commit")
    return head


def _legacy_claims(rep: Path) -> tuple[dict[int, list[tuple[Path, str | None]]], list[Path]]:
    """Each chunk's claims by block records, and the block records that do not say what they scanned.

    Not only old scans': the driver still writes ``chunks_scanned`` in every block that finishes.
    """
    claims: dict[int, list[tuple[Path, str | None]]] = {}
    keyless = []
    for path in sorted(rep.glob(_BLOCK_RECORDS)):
        doc = read_record(path)
        chunks = doc.get("chunks_scanned")
        if not isinstance(chunks, list):
            keyless.append(path)
            continue
        provenance = doc.get("provenance")
        head = provenance.get("git_head") if isinstance(provenance, dict) else None
        for c in chunks:
            claims.setdefault(int(c), []).append((path, head if isinstance(head, str) else None))
    return claims, keyless


def recorded_chunks(scan_dir: Path, replicate: int) -> set[int]:
    """Return the chunks a record says were scanned: their own record, or a block record's claim.

    Lenient, for resuming a scan: :func:`scan_part_commit` applies the composition's rule.
    """
    rep = replicate_dir(scan_dir, replicate)
    own = {int(p.stem.split("_")[1]) for p in rep.glob("chunk_*.json")}
    claims, _ = _legacy_claims(rep) if rep.exists() else ({}, [])
    return own | set(claims)


def scan_part_commit(
    scan_dir: Path,
    replicates: Sequence[int],
    grid: ControlGrid,
    *,
    chunk_days: int = SCAN_CHUNK_DAYS,
) -> str:
    """Return the one commit that computed the replicates: their emission, fit and every chunk.

    Each real-scan part of the §6.8.5 verdict names the commit that computed it (amendment
    2026-10-02, fourth entry). The scan driver writes ``provenance.git_head`` into the emission
    record (copied beside the fit when it fits), the fit record and each chunk's record, so the
    commit is read from them. Until 2026-10-21 it was typed on the command line and recorded as read
    from a log, which nothing read: a typed ``deadbeef`` composed (the ``scripts/`` round, lens 1,
    K2).

    The chunks are the computation, so the commit is read per chunk (the ``scripts/`` round, lens 3,
    I2): each planned chunk from its own record, which the scan writes as the chunk finishes (that
    round's lens 4, S3), or, for a scan
    made before those records, from the one block record that claims it. A chunk with neither, or
    claimed by two block records, is refused. A block record that scanned nothing is not counted,
    and one that does not say what it scanned is refused. Where the fit and the chunks name their
    archive, it must be one archive.

    Raises
    ------
    ValueError
        If a replicate has no emission or fit record; a planned chunk has no record and no single
        block claim, or a block record claims a chunk not planned or does not say what it scanned;
        the fit and a chunk name different archives, or one by a relative path; a record names
        no commit; or the records name more than one.
    """
    planned = [c.index for c in scan_chunks(grid, chunk_days=chunk_days)]
    commits: set[str] = set()
    for r in replicates:
        rep = replicate_dir(scan_dir, r)
        if not (rep / EMIT_RECORD).exists() or not (rep / FIT_RECORD).exists():
            raise ValueError(
                f"replicate {r}: no emission or no fit record in {rep}; a scan fitted before "
                "2026-10-21 is backfilled by `scan_run.py fit` with the archive root it was fitted on"
            )
        fit = read_record(rep / FIT_RECORD)
        commits.add(_record_head(rep / EMIT_RECORD, read_record(rep / EMIT_RECORD)))
        commits.add(_record_head(rep / FIT_RECORD, fit))
        # One archive spelled two ways (a symlinked root) is one archive: the driver compares
        # resolved paths, and this compared strings (lens 5, R4).
        archives = {_resolved(fit["archive"])} if isinstance(fit.get("archive"), str) else set()
        claims, keyless = _legacy_claims(rep)
        if keyless:
            raise ValueError(f"{keyless[0]} does not say which chunks it scanned")
        stray = sorted(set(claims) - set(planned))
        if stray:
            raise ValueError(
                f"replicate {r}: block records claim chunks {stray}, which are not planned"
            )
        for index in planned:
            own = rep / _CHUNK_RECORD.format(index=index)
            if own.exists():
                doc = read_record(own)
                if doc.get("chunk") != index:
                    raise ValueError(f"{own} is the record of chunk {doc.get('chunk')}")
                commits.add(_record_head(own, doc))
                provenance = doc.get("provenance")
                archive = provenance.get("archive") if isinstance(provenance, dict) else None
                if isinstance(archive, str):
                    archives.add(_resolved(archive))
                continue
            claimed = claims.get(index, [])
            if len(claimed) != 1:
                raise ValueError(
                    f"replicate {r}: chunk {index} has no record of its own and "
                    f"{len(claimed)} block claims, not one"
                )
            path, head = claimed[0]
            if head is None or not head or head == GIT_COMMIT_UNAVAILABLE:
                raise ValueError(f"{path} names no commit")
            commits.add(head)
        if len(archives) > 1:
            raise ValueError(f"replicate {r}: its fit and chunks name archives {sorted(archives)}")
    if len(commits) != 1:
        raise ValueError(f"the records of replicates {list(replicates)} name {sorted(commits)}")
    return commits.pop()


def scan_commits(
    scan_dir: Path,
    parts: Sequence[str],
    typed: Mapping[str, str | None] | None = None,
    *,
    grid: ControlGrid,
    chunk_days: int = SCAN_CHUNK_DAYS,
) -> dict[str, str]:
    """Return each composed scan part's commit, read from its records (:func:`scan_part_commit`).

    A commit typed for a part (``typed``, the driver's ``--fidelity-commit`` and
    ``--recall-commit``) is a cross-check: it must be a prefix of the recorded one, of at least 7
    characters.

    Raises
    ------
    ValueError
        If a part is not a scan part, its records name no single commit, or a typed commit
        disagrees with them or names a part not composed.
    """
    given_commits = {k: v for k, v in (typed or {}).items() if v}
    unknown = sorted(set(parts) - set(SCAN_PART_REPLICATES))
    if unknown:
        raise ValueError(f"not scan parts: {unknown}")
    stray = sorted(set(given_commits) - set(parts))
    if stray:
        raise ValueError(f"commits typed for parts not composed: {stray}")
    out = {
        part: scan_part_commit(scan_dir, SCAN_PART_REPLICATES[part], grid, chunk_days=chunk_days)
        for part in parts
    }
    for part, given in given_commits.items():
        if len(given) < 7 or not out[part].startswith(given):
            raise ValueError(f"{part}: typed commit {given!r}; its records name {out[part]!r}")
    return out


def chunk_path(scan_dir: Path, replicate: int, chunk: ScanChunk) -> Path:
    """Return where a replicate's chunk scores are kept."""
    return replicate_dir(scan_dir, replicate) / f"chunk_{chunk.index:03d}.parquet"


_CHUNK_FILE = re.compile(r"chunk_(\d{3})\.parquet")


def load_replicate_field(
    scan_dir: Path, replicate: int, grid: ControlGrid, *, chunk_days: int = SCAN_CHUNK_DAYS
) -> AggregateScoreField:
    """Form a replicate's field from every chunk file it has, each scanned on the plan's span.

    Before a score is read, each planned chunk's own record must name the span the plan gives it
    (:func:`chunk_span`): ``grid`` and the chunk. Chunks scanned on a shorter span keep the plan's
    indices: one day shorter at the end was accepted (review, chunk 6, S6), and at the start (the
    ``controls/`` round, chunk 2, lens 3, I5). Until review round 13 (I1) that was read from the
    field, a first or last day with no scored window taken for a shorter scan. That read the
    archive's coverage and not the scan: the main set ends on 2015-12-31, inside the archive's
    permanent gap of 2015-12-14 to 31 (``docs/phase1_diagnostics.md`` 2026-11-07), so every
    composition of the real archive and its clone was refused. A chunk with no record of its own
    (a scan made before chunk records, claimed by a block record alone) or whose record names no
    span (scanned before round 13) is refused: what it was scanned on is not recorded.

    Raises
    ------
    ValueError
        If a planned chunk has no record of its own, or its record names another span than the
        plan's; or if a planned chunk is missing or an unplanned one is present
        (:func:`replicate_field`).
    """
    for chunk in scan_chunks(grid, chunk_days=chunk_days):
        record = chunk_record_path(scan_dir, replicate, chunk)
        if not record.exists():
            raise ValueError(
                f"replicate {replicate}: chunk {chunk.index} has no record of its own, so the span "
                f"it was scanned on is not recorded: {record}"
            )
        planned = chunk_span(grid, chunk)
        scanned = read_record(record).get("span")
        if scanned != planned:
            raise ValueError(
                f"replicate {replicate}: chunk {chunk.index} was scanned on {scanned!r}, not on "
                f"the plan's {planned}"
            )
    frames = {
        int(m.group(1)): load_chunk(path)
        for path in sorted(replicate_dir(scan_dir, replicate).glob("chunk_*.parquet"))
        if (m := _CHUNK_FILE.fullmatch(path.name))
    }
    return replicate_field(frames, grid, chunk_days=chunk_days)


def save_fit(fit: HoldoutFit, path: Path) -> None:
    """Pickle a replicate's fit, refusing to overwrite one already there.

    Every chunk of a replicate must be scored with the one fit: a second fit on the same archive
    is identical, but a fit replaced mid-run by another replicate's would not be.

    Written whole or not at all (:func:`write_exclusive`).

    Raises
    ------
    FileExistsError
        If ``path`` exists.
    """
    write_exclusive(path, pickle.dumps(fit, protocol=pickle.HIGHEST_PROTOCOL))


def load_fit(path: Path) -> HoldoutFit:
    """Read a fit written by :func:`save_fit` — a trusted file this pipeline wrote.

    Raises
    ------
    TypeError
        If the file does not hold a :class:`~gcpsig.anomaly.scan.HoldoutFit`.
    """
    with path.open("rb") as fh:
        fit = pickle.load(fh)
    if not isinstance(fit, HoldoutFit):
        raise TypeError(f"{path} does not hold a HoldoutFit")
    return fit


def planted_scores(
    field_: AggregateScoreField, positions: Sequence[int] | npt.NDArray[np.int64]
) -> npt.NDArray[np.float64]:
    """Return the normal scores of the planted windows the scan scored (holdout windows are not).

    Raises
    ------
    ValueError
        If a position is off the grid; a negative one wrapped to the span's end (the ``controls/``
        round, chunk 2, lens 3, I7).
    """
    pos = np.asarray(positions, dtype=np.int64)
    n_grid = field_.present.size
    if pos.size and (pos.min() < 0 or pos.max() >= n_grid):
        raise ValueError(f"positions must lie in [0, {n_grid}); got {pos.min()}..{pos.max()}")
    scored = pos[field_.present[pos]]
    return np.asarray(field_.normal_scores[scored], dtype=np.float64)


def fidelity_and_diurnality(
    scan_dir: Path,
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    chunk_days: int = SCAN_CHUNK_DAYS,
) -> tuple[ScanFidelity, tuple[DiurnalityResult, ...]]:
    """Read (a-iv) over the three null replicates, and (c) on each of them, in replicate order.

    (c) is read on (a-iv)'s replicates, which carry the diurnal network composition it names
    (amendment 2026-09-26). Until 2026-11-28 the verdict carried replicate 0's reading alone,
    against the text's "(a-iv)'s replicates"; the owner's decision on the clone-arm build's first
    question.

    Raises
    ------
    ValueError
        If a replicate's chunks are incomplete.
    """
    fields = [
        load_replicate_field(scan_dir, r, grid, chunk_days=chunk_days)
        for r in FIDELITY_REPLICATE_IDS
    ]
    return scan_fidelity(fields, events), tuple(diurnality_from_field(f) for f in fields)


def planted_runs(
    field_: AggregateScoreField, positions: Sequence[int] | npt.NDArray[np.int64]
) -> list[npt.NDArray[np.float64]]:
    """Split the planted positions into contiguous runs; return each run's scored normal scores.

    A run whose windows all went to the holdout comes back empty, and :func:`scan_recall` skips it.
    """
    pos = np.unique(np.asarray(positions, dtype=np.int64))
    if pos.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(pos) > 1) + 1
    return [planted_scores(field_, run) for run in np.split(pos, breaks)]


def recall_from_field(
    field_: AggregateScoreField,
    grid: ControlGrid,
    events: Sequence[EventWindow],
    *,
    seed: int = RNG_SEED,
) -> ScanRecall:
    """Read scan recall from the recall replicate's field, at the positions it was planted."""
    aligned, independent = recall_placements(grid, events, seed=seed)
    return scan_recall(planted_runs(field_, aligned), planted_runs(field_, independent))
