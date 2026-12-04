r"""The record store of §6.8.1's and §6.8.2's lock-in runs: one file a replicate, read back whole.

Each null control runs its replicates (at least §6.8's 200) as resumable tasks. A replicate's
record is written once, as ``{"git_commit", "contact", "record"}`` under
``<out>/<directory>/<replicate>.json``, after the driver's check that the code has not moved since
the run started; a resubmitted task reads only the replicates not yet recorded; and the
composition reads every replicate back at one commit, refusing a missing, stray, misnamed or other
commit's record, since the verdict's arms are re-derived from exactly these values by the lock-in
gate (:mod:`gcpsig.controls.runners.null_control_verdict`). Both lock-in drivers
(``scripts/study1_pseudorandom_control.py``, ``scripts/study1_shuffled_event_control.py``) keep
their records here, so the two cannot come to read them differently.

References
----------
- ``docs/pre_registration.md`` §6.8 items 1 and 2 ("over at least 200 replicates"), Appendix A
  ("Phase-6 null-control replicates").
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from gcpsig.controls.phase4_scan_run import write_exclusive


def record_path(out: Path | str, directory: str, replicate: int) -> Path:
    """Return where replicate ``replicate``'s record is written."""
    return Path(out) / directory / f"{replicate:03d}.json"


def recorded(out: Path | str, directory: str, replicate: int, commit: str) -> bool:
    """Return whether the replicate is recorded at ``commit``.

    Raises
    ------
    ValueError
        If it is recorded at another commit.
    """
    path = record_path(out, directory, replicate)
    if not path.exists():
        return False
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("git_commit") != commit:
        raise ValueError(f"{path.name} is a record of {doc.get('git_commit')}, not of {commit}")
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
    under, ``None`` for a dry run.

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
    doc = {"git_commit": commit, "contact": contact, "record": dict(record)}
    write_exclusive(path, (json.dumps(doc) + "\n").encode("utf-8"))
    return path


def read_records(out: Path | str, directory: str, n: int, commit: str) -> list[dict[str, Any]]:
    """Return replicates 0 to ``n − 1``'s records at ``commit``, in replicate order.

    Raises
    ------
    ValueError
        If a replicate is unrecorded, recorded at another commit or as another replicate, or the
        directory holds a record no replicate names.
    """
    expected = {record_path(out, directory, p).name for p in range(n)}
    folder = Path(out) / directory
    stray = sorted(p.name for p in folder.glob("*.json") if p.name not in expected)
    if stray:
        raise ValueError(f"records no replicate names: {stray}")
    records = []
    for p in range(n):
        path = record_path(out, directory, p)
        if not path.exists():
            raise ValueError(f"replicate {p} is not recorded")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("git_commit") != commit:
            raise ValueError(f"{path.name} is a record of {doc.get('git_commit')}, not of {commit}")
        record = doc["record"]
        if record.get("replicate") != p:
            raise ValueError(f"{path.name} records replicate {record.get('replicate')}")
        records.append(record)
    return records


def recorded_by_commit(out: Path | str, directory: str, n: int) -> dict[str, int]:
    """Return how many of replicates 0 to ``n − 1`` are recorded, by the commit each names."""
    counts: dict[str, int] = {}
    for p in range(n):
        path = record_path(out, directory, p)
        if path.exists():
            commit = str(json.loads(path.read_text(encoding="utf-8")).get("git_commit"))
            counts[commit] = counts.get(commit, 0) + 1
    return counts
