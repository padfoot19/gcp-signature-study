"""Compare the main set's pseudorandom clone with the build an earlier commit did not finish.

The Lock-in clause as amended 2026-12-26: the clone is built again at the new calibration commit K,
and its daily files are compared, before its scan, with those the earlier registration commit's code
wrote before it stopped, by their hashes alone (:mod:`gcpsig.controls.clone_rebuild`). This script
writes the result to ``--out``, and exits 0 where every file is the same. It exits 4 where any
differs: the steps after K stop there, and the difference is reported.

``--earlier-files`` is how many daily files the unfinished build is recorded as having written: its
label names none, so a copy that has lost its last files would otherwise be compared as far as it
goes. Any other number is refused.

It reads no value, and changes neither build. It writes its record once: an ``--out`` that exists
is refused.

    python scripts/study1_clone_compare.py --earlier <the unfinished build's daily files> \
        --earlier-files <their number> --later <the new one's> --out <file>
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from gcpsig.controls.clone_rebuild import compare_with_unfinished
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import start_state, unmoved

#: The exit status where a file differs.
DIFFERS = 4


def main(argv: list[str] | None = None) -> int:
    """Compare the two builds and write the record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("--earlier", "--later"):
        parser.add_argument(name, type=Path, required=True)
    parser.add_argument("--earlier-files", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"FATAL: {args.out} exists; the record is written once")
    commit = start_state(Path(__file__))
    try:
        found = compare_with_unfinished(args.earlier, args.later)
    except ValueError as refused:
        raise SystemExit(f"FATAL: {refused}") from None
    held = found.n_same + len(found.different) + len(found.only_earlier)
    if held != args.earlier_files:
        raise SystemExit(
            f"FATAL: {args.earlier} holds {held} daily files, and {args.earlier_files} were written"
        )
    unmoved(commit, Path(__file__))
    record = {
        "what": "the main set's pseudorandom clone against an unfinished build, by its files' hashes",
        "same": found.same,
        "git_commit": commit,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "earlier": str(args.earlier.resolve()),
        "later": str(args.later.resolve()),
        "daily_files": asdict(found),
    }
    write_exclusive(args.out, (json.dumps(record, indent=1) + "\n").encode("utf-8"))
    print(
        f"daily files up to {found.last_compared}: {found.n_same} the same, {len(found.different)} "
        f"different, {len(found.only_earlier)} in the earlier alone, {len(found.only_later)} in the "
        f"later; {found.n_after} of later days are in the new build alone"
    )
    print("those files are the same" if found.same else "THE BUILDS DIFFER: stop, and report it")
    return 0 if found.same else DIFFERS


if __name__ == "__main__":
    sys.exit(main())
