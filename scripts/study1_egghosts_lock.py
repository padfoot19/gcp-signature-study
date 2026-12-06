r"""Build §6.9.1's locked egg-host file from the 2026-11-20 snapshot and the reviewed mapping.

Why this exists
---------------
§11's auxiliary-data list: ``data/auxiliary/egghosts_locked.csv`` is "built by
``gcpsig.alternatives.egghosts`` from the egghosts snapshot of 2026-11-20 and the mapping below,
once the owner has reviewed the mapping". The parser, the periods and the writer were built and
tested, and the battery's archive runner reads the file (:func:`gcpsig.alternatives.egghosts.
read_locked`), but nothing ran the writer to make it: :func:`~gcpsig.alternatives.egghosts.
write_locked` had no caller outside the tests (the census of unused code, 2026-12-06). This is that
step, for the owner to run once the mapping's review is done. It reads no archive file.

Steps
-----
1. **The mapping and its snapshot.** ``configs/device_family_mapping.yaml`` is read
   (:func:`~gcpsig.alternatives.egghosts.load_mapping`), and the snapshot must be the one it was
   written for: its SHA-256 against the mapping's ``snapshot_sha256``, which a test holds to
   ``docs/auxiliary/egghosts_provenance.md``'s, as the measurement drivers that read the table
   check it.
2. **The periods.** The table is parsed and every egg ID's periods built
   (:func:`~gcpsig.alternatives.egghosts.build_periods`).
3. **The file, once.** It is written by :func:`~gcpsig.alternatives.egghosts.write_locked`. A file
   already at the path is refused: once its hash is filed in ``configs/auxiliary_manifest.yaml`` the
   file is frozen, and a rebuild over it would be a silent replacement.
4. **Read back.** The file is read as the battery reads it
   (:func:`~gcpsig.alternatives.egghosts.read_locked`) and must give the periods built; one that
   does not is removed and refused, since the battery would read something else.
5. **The hash.** Its SHA-256 is printed with the manifest line, ``egghosts: <sha256>``, which the
   owner commits before R. The driver writes nothing but the file.

Usage::

    python scripts/study1_egghosts_lock.py [--snapshot FILE] [--mapping FILE] [--out FILE]

Exit status: 0, the file built and printed; 2, the snapshot is not the mapping's, the file exists,
or it does not read back as the periods built.

References
----------
- ``docs/pre_registration.md`` §6.9.1 (Auxiliary data), §11 (the locked auxiliary datasets).
- ``docs/amendments.md`` 2026-11-20 (third entry): one row per egg ID per device-and-site period.
- ``docs/preregistration_design_notes.md`` 2026-12-05, battery-runner forks, item 2: the hashes
  frozen in ``configs/auxiliary_manifest.yaml`` at R.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from gcpsig.alternatives import egghosts as eh

_REPO = Path(__file__).resolve().parents[1]
#: §11's paths, under the repository.
SNAPSHOT_REL = "data/auxiliary/egghosts_raw_2026-11-20/markers.xml"
MAPPING_REL = "configs/device_family_mapping.yaml"
LOCKED_REL = "data/auxiliary/egghosts_locked.csv"
#: The file's key in ``configs/auxiliary_manifest.yaml``.
MANIFEST_KEY = "egghosts"


class LockRefusedError(Exception):
    """A precondition of the build failed; nothing is left at the output path."""


@dataclass(frozen=True)
class Locked:
    """What was built: the file, its SHA-256, and how many periods and egg IDs it holds."""

    path: Path
    sha256: str
    n_periods: int
    n_eggs: int


def build_locked(snapshot: Path, mapping_path: Path, out: Path) -> Locked:
    """Build the locked file from the snapshot and the mapping, once, and check it reads back.

    Raises
    ------
    LockRefusedError
        If the snapshot is not the one the mapping names, ``out`` exists, or the file written does
        not read back as the periods built (the file is then removed).
    ValueError
        As :func:`gcpsig.alternatives.egghosts.load_mapping`, ``parse_markers`` and
        ``build_periods`` refuse their inputs.
    """
    mapping = eh.load_mapping(mapping_path)
    got = eh.snapshot_sha256(snapshot)
    if got != mapping.snapshot_sha256:
        raise LockRefusedError(
            f"the snapshot {snapshot} (sha256 {got}) is not the one the mapping was written for "
            f"({mapping.snapshot_sha256})"
        )
    if out.exists():
        raise LockRefusedError(f"the locked file already exists: {out}")
    periods = eh.build_periods(eh.parse_markers(snapshot.read_text(encoding="utf-8")), mapping)
    eh.write_locked(periods, out)
    if eh.read_locked(out) != periods:
        out.unlink()
        raise LockRefusedError(f"{out} does not read back as the periods built; it was removed")
    return Locked(
        path=out,
        sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
        n_periods=len(periods),
        n_eggs=len({p.egg_id for p in periods}),
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Build the file, or say why not."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--repo", type=Path, default=_REPO)
    parser.add_argument("--snapshot", type=Path, default=None, help="default: REPO/" + SNAPSHOT_REL)
    parser.add_argument("--mapping", type=Path, default=None, help="default: REPO/" + MAPPING_REL)
    parser.add_argument("--out", type=Path, default=None, help="default: REPO/" + LOCKED_REL)
    args = parser.parse_args(argv)
    repo: Path = args.repo
    try:
        locked = build_locked(
            args.snapshot or repo / SNAPSHOT_REL,
            args.mapping or repo / MAPPING_REL,
            args.out or repo / LOCKED_REL,
        )
    except LockRefusedError as refused:
        print(f"refused: {refused}")
        return 2
    print(
        f"built {locked.path}: {locked.n_periods} periods over {locked.n_eggs} egg IDs, "
        f"sha256 {locked.sha256}"
    )
    print(f"the manifest's line, for the owner to commit before R: {MANIFEST_KEY}: {locked.sha256}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
