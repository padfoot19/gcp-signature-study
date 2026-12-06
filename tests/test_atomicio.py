"""Tests for the crash-safe atomic writers (:mod:`gcpsig.atomicio`).

Moved here on 2026-12-06 with the module (the repository split, step 1): it was Study 2's
``streaming/atomicio.py``, and Study 1's event-set calibration driver writes through it. These are
the tests that need nothing but the module; the two that drive it through Study 2's sharded
manifest stay with Study 2's tests. Assertions unchanged.

This module had **zero** tests until 2026-09-10 (`grep -rn atomicio tests/` returned
nothing), while its header claimed "a kill at any point leaves either the previous file
intact or the fully-written new one — never a truncated file" and both streaming manifests
plus the raw staging writer depended on it. Review finding I1 then showed the claim was true
of crashes and **false of concurrency**, which is the condition `manifest.flush_date`
documents as reproduced on 2026-08-06.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.atomicio import (
    PART_SUFFIX,
    fsync_dir,
    temp_path,
    write_bytes_atomic,
    write_table_atomic,
)

_TABLE = pa.table({"a": pa.array([1, 2, 3], pa.int64())})


def test_the_temp_name_is_unique_per_writer_not_derived_from_the_target() -> None:
    """I1 — a shared temp name made two writers race on one path.

    It was `path.with_name(path.name + PART_SUFFIX)`, a pure function of the target, so both
    processes wrote the same temp: the first `os.replace` moved it away and the second either
    raised `FileNotFoundError` or installed a partially-overwritten file. Measured before the
    fix, 12 trials x 4 processes recording 24 slices each: **12/12 writers crashed**.

    Two properties matter and both are asserted — uniqueness, and that the temp stays in the
    target's own directory, because `os.replace` is only atomic within one filesystem.
    """
    target = Path("/tmp/x/2015-02-19.parquet")
    first, second = temp_path(target), temp_path(target)
    assert first != second
    assert first.parent == second.parent == target.parent
    assert first.name.endswith(PART_SUFFIX), "the *.parquet glob must keep ignoring it"
    assert first.name.startswith(target.name)


def test_a_failure_at_the_rename_leaves_no_debris(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A unique temp name cannot be reclaimed by the next writer, so it must clean up itself.

    This is the cost of fixing I1 and it is paid here: with a shared name a crashed writer's
    temp was overwritten by the next one, and with a unique name it would accumulate forever.

    *Fixture corrected 2026-09-10 (review finding V1).* It used
    `compression="no-such-codec"`, which cannot reach the cleanup at all — twice over.
    `pyarrow` rejects the codec inside `ParquetWriter.__cinit__` before any temp file is
    created (measured: `temp file created? False`), and even past that point
    `pyarrow.parquet` does `except Exception: os.remove(where); raise`, so it deletes the
    output itself. Measured: deleting the whole `except BaseException` handler left the
    entire streaming suite green at 114 passed.

    The failure has to land at the rename, which is the only point where a written temp
    exists and the target does not yet. `test_manifest.py` already uses this idiom.
    """
    target = tmp_path / "out.parquet"

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("kill at rename")

    monkeypatch.setattr(os, "replace", _boom)
    with pytest.raises(RuntimeError, match="kill at rename"):
        write_table_atomic(_TABLE, target)
    assert not target.exists()
    assert list(tmp_path.glob(f"*{PART_SUFFIX}")) == [], "the written temp must be cleaned up"


def test_write_bytes_atomic_also_cleans_up_a_failed_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The byte-stream writer's cleanup handler had no failure test of any kind (V1)."""
    target = tmp_path / "raw" / "slice.zip"

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("kill at rename")

    monkeypatch.setattr(os, "replace", _boom)
    with pytest.raises(RuntimeError, match="kill at rename"):
        write_bytes_atomic(b"payload", target)
    assert not target.exists()
    assert list(target.parent.glob(f"*{PART_SUFFIX}")) == []


def test_an_interrupted_write_leaves_the_previous_file_intact(tmp_path: Path) -> None:
    """The module's headline durability claim, on the path a caller can actually reach."""
    target = tmp_path / "out.parquet"
    write_table_atomic(_TABLE, target)
    before = target.read_bytes()

    bigger = pa.table({"a": pa.array([9, 9, 9, 9], pa.int64())})
    with pytest.raises(pa.ArrowException):
        write_table_atomic(bigger, target, compression="no-such-codec")
    assert target.read_bytes() == before
    assert pq.read_table(str(target)).num_rows == 3


def test_write_table_atomic_creates_parents_and_round_trips(tmp_path: Path) -> None:
    target = tmp_path / "a" / "b" / "out.parquet"
    write_table_atomic(_TABLE, target)
    assert pq.read_table(str(target)).equals(_TABLE)
    assert list(target.parent.glob(f"*{PART_SUFFIX}")) == []


def test_write_table_atomic_accepts_a_zero_row_table(tmp_path: Path) -> None:
    """A zero-row shard is legitimate — `write_shard(rows=[])` produces one."""
    empty = _TABLE.schema.empty_table()
    target = tmp_path / "empty.parquet"
    write_table_atomic(empty, target)
    assert pq.read_table(str(target)).num_rows == 0


def test_a_stale_part_from_a_pre_fix_crash_is_left_alone_not_reclaimed(tmp_path: Path) -> None:
    """Debris from a pre-fix crash neither blocks a later write nor gets cleaned up.

    *Renamed and strengthened 2026-09-10 (review finding V4).* This was called
    `..._overwrites_a_stale_part_from_an_earlier_crash`, and since round 3's unique temp
    names the writer never opens, stats or unlinks `out.parquet.part` — so nothing was
    overwritten, its only assertion duplicated the round-trip test, and the debris was still
    on disk when the test ended. Measured: deleting the debris-creating line entirely left
    the test passing.

    The behavioural change round 3 actually introduced is that a shared-name leftover is now
    inert rather than reclaimed, which is the cost of closing the concurrency race. That is
    what this pins.
    """
    target = tmp_path / "out.parquet"
    debris = tmp_path / f"out.parquet{PART_SUFFIX}"
    debris.write_bytes(b"garbage from an old crash")
    write_table_atomic(_TABLE, target)
    assert pq.read_table(str(target)).num_rows == 3
    assert debris.exists(), "a shared-name leftover is deliberately not reclaimed"
    assert debris.read_bytes() == b"garbage from an old crash"


def test_write_bytes_atomic_round_trips_including_empty(tmp_path: Path) -> None:
    target = tmp_path / "raw" / "slice.zip"
    write_bytes_atomic(b"payload", target)
    assert target.read_bytes() == b"payload"
    write_bytes_atomic(b"", target)
    assert target.read_bytes() == b""
    assert list(target.parent.glob(f"*{PART_SUFFIX}")) == []


def _fsync_recorder(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[str, int]]:
    """Record the durability syscalls in order, with the fsynced size for regular files.

    The module's header states the recipe as *temp + fsync + atomic rename + parent-directory
    fsync*. Every step of that is a syscall whose omission is invisible to any in-process
    oracle — the bytes land correctly either way, and only a kernel crash tells the
    difference. The mutation campaign of 2026-09-10 measured exactly that: six surviving
    ``stmt:drop-call`` mutants over ``handle.flush()``, ``os.fsync(handle.fileno())``,
    ``fsync_dir(path.parent)`` (both writers) and ``os.fsync(dir_fd)``.

    So the oracle is the **sequence**, which is the substance of the claim and not merely its
    implementation: an ``fsync`` after the rename would not make the rename durable, and an
    ``fsync`` on an unflushed handle syncs an empty file. Recording the fsynced ``st_size``
    is what makes the second observable — with ``handle.flush()`` dropped, the payload is
    still sitting in Python's buffer and the kernel sees 0 bytes.
    """
    trace: list[tuple[str, int]] = []
    real_fsync = os.fsync
    real_replace = os.replace

    def spy_fsync(fd: int) -> None:
        st = os.fstat(fd)
        trace.append(("fsync-dir" if stat.S_ISDIR(st.st_mode) else "fsync-file", st.st_size))
        real_fsync(fd)

    def spy_replace(src: object, dst: object) -> None:
        trace.append(("replace", 0))
        real_replace(src, dst)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "fsync", spy_fsync)
    monkeypatch.setattr(os, "replace", spy_replace)
    return trace


def test_write_bytes_atomic_syncs_flushed_data_then_renames_then_syncs_the_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The documented order, and that the file fsync sees the whole payload."""
    trace = _fsync_recorder(monkeypatch)
    payload = b"x" * 3000  # < the default 8 KiB buffer, so an unflushed handle reads as 0
    write_bytes_atomic(payload, tmp_path / "raw" / "slice.zip")

    assert [step for step, _ in trace] == ["fsync-file", "replace", "fsync-dir"], (
        f"durability recipe out of order or incomplete: {trace}"
    )
    synced_size = next(size for step, size in trace if step == "fsync-file")
    assert synced_size == len(payload), (
        f"fsync saw {synced_size} of {len(payload)} bytes — the handle was not flushed first"
    )


def test_write_table_atomic_syncs_then_renames_then_syncs_the_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same recipe on the parquet writer — the path both manifests take."""
    trace = _fsync_recorder(monkeypatch)
    write_table_atomic(_TABLE, tmp_path / "m" / "2015-11-13.parquet")
    assert [step for step, _ in trace] == ["fsync-file", "replace", "fsync-dir"], (
        f"durability recipe out of order or incomplete: {trace}"
    )


def test_fsync_dir_closes_its_descriptor(tmp_path: Path) -> None:
    """A leaked descriptor per write exhausts the table part-way through the span.

    ``fsync_dir`` runs on every atomic write, and ``ShardedManifest.record`` flushes once
    per slice: 96 slices x 3 streams per UTC day over a 4,061-date span. At the default
    ``RLIMIT_NOFILE`` of 1024 a one-descriptor leak per write dies inside the first four
    days — and it dies in the *middle* of a resumable run, which is the failure mode this
    module exists to make impossible. Nothing about the written bytes shows it, so the
    ``os.close(dir_fd)`` drop survived the campaign.
    """
    open_fds = Path("/proc/self/fd")
    if not open_fds.is_dir():  # pragma: no cover - Linux-only introspection
        pytest.skip("no /proc/self/fd on this platform")
    before = len(list(open_fds.iterdir()))
    for _ in range(64):
        fsync_dir(tmp_path)
    assert len(list(open_fds.iterdir())) == before, "fsync_dir leaked a directory descriptor"


def test_a_failure_before_the_temp_file_exists_propagates_the_real_error(
    tmp_path: Path,
) -> None:
    """The cleanup must not mask the exception that triggered it.

    The ``except BaseException`` tail added on 2026-09-10 (finding V1) unlinks the temp file
    so a unique name leaves no debris. But ``pq.write_table`` validates its codec *before*
    opening the file, so on a bad codec there is nothing to unlink — and ``missing_ok=False``
    would raise ``FileNotFoundError`` from inside the handler, replacing the diagnosis with a
    lie about a missing file. The campaign's surviving ``const:bool-flip`` on that keyword is
    precisely this.
    """
    path = tmp_path / "m" / "shard.parquet"
    with pytest.raises(pa.ArrowException):
        write_table_atomic(_TABLE, path, compression="not-a-codec")
    assert not path.exists()
    assert list(path.parent.glob(f"*{PART_SUFFIX}")) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory mode bits")
def test_a_failure_before_the_temp_file_exists_propagates_it_for_bytes_too(
    tmp_path: Path,
) -> None:
    """The byte writer's analogue: ``open`` fails, so the unlink has no file to remove.

    ``unlink`` of a name that does not exist in an unwritable directory raises
    ``FileNotFoundError`` — ``ENOENT`` is reported ahead of ``EACCES`` — so with
    ``missing_ok=False`` the handler would convert a permission problem into a
    file-not-found one.
    """
    target_dir = tmp_path / "ro"
    target_dir.mkdir()
    os.chmod(target_dir, 0o500)
    try:
        with pytest.raises(PermissionError):
            write_bytes_atomic(b"payload", target_dir / "slice.zip")
    finally:
        os.chmod(target_dir, 0o700)
