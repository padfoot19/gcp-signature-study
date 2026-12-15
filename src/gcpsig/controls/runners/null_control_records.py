r"""The record store of §6.8.1's and §6.8.2's lock-in runs: one file a replicate, read back whole.

Each null control runs its replicates (at least §6.8's 200) as resumable tasks. A replicate's
record is written once, as ``{"git_commit", "plan_sha256", "contact", "record"}`` under
``<out>/<directory>/<replicate>.json``, after the driver's check that the code has not moved since
the run started; a resubmitted task reads only the replicates not yet recorded; and the
composition reads every replicate back at one commit, refusing a missing, stray, misnamed or other
commit's record, since the verdict's arms are re-derived from exactly these values by the lock-in
gate (:mod:`gcpsig.controls.runners.null_control_verdict`). Both lock-in drivers
(``scripts/study1_pseudorandom_control.py``, ``scripts/study1_shuffled_event_control.py``), the era
check's and §9.5's keep their records here, so they cannot come to read them differently.

The commit fixes the code; the run's plan (``<out>/plan.json``, written once) fixes what it read: c,
the span, the counts. ``plan_sha256`` is the plan file's digest when the record was written, and a
record of another plan is refused as another commit's is. Until 2026-12-15 a record named its commit
alone, so a dry run's records, at the provisional c and the same commit, could be resumed or composed
under a real plan written in their directory once the dry run's was deleted.

References
----------
- ``docs/pre_registration.md`` §6.8 items 1 and 2 ("over at least 200 replicates"), Appendix A
  ("Phase-6 null-control replicates").
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

from gcpsig.controls.phase4_scan_run import write_exclusive

#: The run's plan, at the top of the directory the records are kept under. Each driver writes it
#: once, before any replicate.
PLAN_FILE: Final[str] = "plan.json"


def record_path(out: Path | str, directory: str, replicate: int) -> Path:
    """Return where replicate ``replicate``'s record is written."""
    return Path(out) / directory / f"{replicate:03d}.json"


def plan_sha256(out: Path | str) -> str:
    """Return the digest of the run's plan as it stands."""
    return hashlib.sha256((Path(out) / PLAN_FILE).read_bytes()).hexdigest()


def _read(path: Path, *, commit: str, plan: str) -> dict[str, Any]:
    """Return a record's file, refusing one of another commit or another plan."""
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("git_commit") != commit:
        raise ValueError(f"{path.name} is a record of {doc.get('git_commit')}, not of {commit}")
    if doc.get("plan_sha256") != plan:
        raise ValueError(
            f"{path.name} is a record of the plan {doc.get('plan_sha256')}, not of this run's {plan}"
        )
    return doc


def recorded(out: Path | str, directory: str, replicate: int, commit: str) -> bool:
    """Return whether the replicate is recorded at ``commit`` under the run's plan.

    Raises
    ------
    ValueError
        If it is recorded at another commit or under another plan.
    """
    path = record_path(out, directory, replicate)
    if not path.exists():
        return False
    _read(path, commit=commit, plan=plan_sha256(out))
    return True


def write_record(
    out: Path | str,
    directory: str,
    record: Mapping[str, Any],
    *,
    commit: str,
    contact: Mapping[str, Any] | None,
    unmoved: Callable[[], None],
) -> Path:
    """Write a replicate's record once, after ``unmoved`` confirms the code has not moved.

    ``record["replicate"]`` names the file. ``contact`` is the lock state a real run was admitted
    under, ``None`` for a dry run. The run's plan is stamped by its digest (:func:`plan_sha256`).

    Raises
    ------
    FileExistsError
        If the replicate is recorded already.
    RuntimeError
        As ``unmoved`` raises; nothing is written.
    """
    unmoved()
    path = record_path(out, directory, int(record["replicate"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "git_commit": commit,
        "plan_sha256": plan_sha256(out),
        "contact": contact,
        "record": dict(record),
    }
    write_exclusive(path, (json.dumps(doc) + "\n").encode("utf-8"))
    return path


def read_records(out: Path | str, directory: str, n: int, commit: str) -> list[dict[str, Any]]:
    """Return replicates 0 to ``n − 1``'s records at ``commit``, in replicate order.

    Raises
    ------
    ValueError
        If a replicate is unrecorded, recorded at another commit, under another plan or as another
        replicate, or the directory holds a record no replicate names.
    """
    expected = {record_path(out, directory, p).name for p in range(n)}
    folder = Path(out) / directory
    stray = sorted(p.name for p in folder.glob("*.json") if p.name not in expected)
    if stray:
        raise ValueError(f"records no replicate names: {stray}")
    plan = plan_sha256(out)
    records = []
    for p in range(n):
        path = record_path(out, directory, p)
        if not path.exists():
            raise ValueError(f"replicate {p} is not recorded")
        record = _read(path, commit=commit, plan=plan)["record"]
        if record.get("replicate") != p:
            raise ValueError(f"{path.name} records replicate {record.get('replicate')}")
        records.append(record)
    return records


def bytes_without_plan(out: Path | str, directory: str, replicate: int) -> bytes:
    """Return a record's file as bytes with its plan's digest left out, for a digest of the draws.

    The plan names the run's directories, so its digest, and a record's bytes with it, differ
    between two runs that draw the same thing in different places. §7.8-D2's freeze hashes its
    placements, and must be the same wherever they are drawn.
    """
    doc = json.loads(record_path(out, directory, replicate).read_text(encoding="utf-8"))
    del doc["plan_sha256"]
    return (json.dumps(doc) + "\n").encode("utf-8")


def recorded_by_commit(out: Path | str, directory: str, n: int) -> dict[str, int]:
    """Return how many of replicates 0 to ``n − 1`` are recorded, by the commit each names."""
    counts: dict[str, int] = {}
    for p in range(n):
        path = record_path(out, directory, p)
        if path.exists():
            commit = str(json.loads(path.read_text(encoding="utf-8")).get("git_commit"))
            counts[commit] = counts.get(commit, 0) + 1
    return counts
