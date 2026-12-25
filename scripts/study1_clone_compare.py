"""Compare the main set's pseudorandom clone as two commits built it, before the later is scanned.

The Lock-in clause as amended 2026-12-26: the clone is built again at the new calibration commit
K, and its files are compared with those the earlier registration commit's code built, by their
hashes alone, the two builds' labels without the commit and paths they name. This script compares both directories of a build, the clone's daily files and its
cleaned archive (:mod:`gcpsig.controls.clone_rebuild`), writes the result to ``--out``, and exits 0
where every file is the same. It exits 4 where any differs: the steps after K stop there, and the
difference is reported.

It reads no value, and changes neither build. It writes its record once: an ``--out`` that exists
is refused.

    python scripts/study1_clone_compare.py \
        --earlier <clone daily files> <cleaned clone> --later <the same two at K> --out <file>
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from gcpsig.controls.clone_rebuild import compare_builds
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import start_state, unmoved

#: The exit status where a file differs.
DIFFERS = 4


def main(argv: list[str] | None = None) -> int:
    """Compare the two builds and write the record."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("--earlier", "--later"):
        parser.add_argument(name, nargs=2, type=Path, required=True, metavar=("DAILY", "CLEANED"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"FATAL: {args.out} exists; the record is written once")
    commit = start_state(Path(__file__))
    try:
        daily, cleaned = compare_builds(args.earlier, args.later)
    except ValueError as refused:
        raise SystemExit(f"FATAL: {refused}") from None
    unmoved(commit, Path(__file__))
    same = daily.same and cleaned.same
    record = {
        "what": "the main set's pseudorandom clone, as two commits built it, by its files' hashes",
        "same": same,
        "git_commit": commit,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "earlier": [str(p.resolve()) for p in args.earlier],
        "later": [str(p.resolve()) for p in args.later],
        "daily_files": asdict(daily),
        "cleaned_archive": asdict(cleaned),
    }
    write_exclusive(args.out, (json.dumps(record, indent=1) + "\n").encode("utf-8"))
    for name, found in (("daily files", daily), ("cleaned archive", cleaned)):
        print(
            f"{name}: {found.n_same} the same, {len(found.different)} different, "
            f"{len(found.only_first)} in the earlier alone, {len(found.only_second)} in the later"
        )
    print("the two builds are the same" if same else "THE BUILDS DIFFER: stop, and report it")
    return 0 if same else DIFFERS


if __name__ == "__main__":
    sys.exit(main())
