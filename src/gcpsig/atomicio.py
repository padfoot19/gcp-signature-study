"""Crash-safe atomic file writes (temp + fsync + atomic rename + parent-directory fsync), shared.

**Shared code since 2026-12-06** (the repository split, step 1). It was written for the second
study's streaming manifests, as ``gcpsig.study2.gdelt.streaming.atomicio``, and Study 1's event-set
calibration driver (``scripts/study1_event_set_calibration.py``) writes its checkpoints through
:func:`write_bytes_atomic`. The module moved here unchanged, and both studies import it from here.
The history below is from its first home, where it was built and reviewed.

:func:`temp_path` and :func:`fsync_dir` were private until 2026-09-10 and are public now
because a **third** consumer appeared (review finding R4): `families/novelty_io` streams
``.npy`` arrays and `study2/gdelt/acquisition/masterfilelist` streams an HTTP body, and
neither can use :func:`write_bytes_atomic`, which takes ``bytes``. What they share is the
durability tail, and importing a private name across packages to get it is how the drifting
copies this module exists to prevent start.

A single helper, :func:`write_table_atomic`, that writes a parquet file so that a
kill at any point leaves either the previous file intact or the fully-written new
one — never a truncated file. Since 2026-09-10 that holds under **concurrent writers**
too, not only under a kill: the temp name is unique per writer (see :func:`_temp_path`,
review finding I1), where it used to be a pure function of the target.

The recipe is *temp + fsync + atomic rename + parent-directory fsync*, the same
durability contract the route-A sharded manifest needs for its per-slice flushes and
the decoupled staging manifest reuses.

Factored out of the streaming manifest so its staging pass and its final slice manifest share
one audited implementation rather than drifting copies.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final
from uuid import uuid4

import pyarrow as pa
import pyarrow.parquet as pq

#: Suffix of the in-progress temp file written before the atomic rename.
PART_SUFFIX: Final[str] = ".part"


def temp_path(path: Path) -> Path:
    """Build a temp path unique to this writer, in the target's own directory.

    Unique per call since 2026-09-10 (review finding I1). It was
    ``path.with_name(path.name + PART_SUFFIX)`` — a pure function of the target — so two
    processes writing the same shard raced on one temp name: both wrote it, the first
    ``os.replace`` moved it away, and the second raised ``FileNotFoundError`` or installed a
    partially-overwritten file. Measured over 12 trials with 4 processes recording 24 slices
    each through the public ``ShardedManifest.record``: **12/12 writers crashed and 6/12 left
    a permanently unreadable shard** (``Unexpected end of stream``, ``Invalid data``, ``Could
    not read schema``). One unreadable shard costs a whole UTC day — 96 slices x 3 streams —
    which ``load_sharded_manifest`` drops behind a single ``WARNING`` while ``load_shard``
    raises on the same bytes and halts the resume. Per ``gcp3_exploratory_design_notes.md``
    §6 a missing manifest row is EXCLUDED from the analysis, not scored zero, so the analysed
    span shrinks silently.

    This module's own header claims "a kill at any point leaves either the previous file
    intact or the fully-written new one". That was true of crashes and false of concurrency —
    and ``manifest.flush_date`` documents concurrent writers as the condition it was hardened
    against on 2026-08-06, so concurrency is the live case, not a hypothetical.

    Same directory as the target, because ``os.replace`` is only atomic within a filesystem.
    Still ends in :data:`PART_SUFFIX`, so ``load_sharded_manifest``'s ``*.parquet`` glob keeps
    ignoring it.
    """
    return path.with_name(f"{path.name}.{os.getpid()}.{uuid4().hex}{PART_SUFFIX}")


def write_table_atomic(table: pa.Table, path: Path, *, compression: str = "zstd") -> None:
    """Write ``table`` to ``path`` atomically (temp + fsync + rename + dir fsync).

    The temp file is fully written and ``fsync``-ed before the rename, and the
    containing directory is ``fsync``-ed after, so the rename is durable. A crash
    at any point leaves either the old file intact or the fully-written new one —
    never a truncated file.

    Parameters
    ----------
    table
        The arrow table to persist.
    path
        Destination parquet path (parent directories are created).
    compression
        Parquet codec (``"zstd"`` is the route-A cache-wide default).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_path(path)
    try:
        pq.write_table(table, str(tmp), compression=compression)
        with open(tmp, "rb") as handle:
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        # A unique temp name cannot be reclaimed by the next writer the way a shared one
        # was, so a failure before the rename must not leave debris behind.
        tmp.unlink(missing_ok=True)
        raise
    fsync_dir(path.parent)


def write_bytes_atomic(data: bytes, path: Path) -> None:
    """Write ``data`` to ``path`` atomically (temp + fsync + rename + dir fsync).

    The byte-stream analogue of :func:`write_table_atomic`, used to stage a raw
    GDELT ``.zip`` durably: the file is whole on disk (and ``fsync``-ed) before the
    staging manifest records the slice ``STAGED``, so a STAGED row can never point
    at a torn file. A crash leaves either no file or the complete one.

    Parameters
    ----------
    data
        The bytes to write.
    path
        Destination path (parent directories are created).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_path(path)
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    fsync_dir(path.parent)


def fsync_dir(directory: Path) -> None:
    """``fsync`` a directory so a contained rename is durable."""
    dir_fd = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
