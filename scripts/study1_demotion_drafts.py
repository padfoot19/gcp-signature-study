r"""Draft the amendment-log entries for the lock-in gate's demotions, into a file of their own.

§10 records each demotion in ``docs/amendments.md``. After K, the K step's ``lock_in_demotions.json``
holds the gate's demotions (``scripts/study1_lock_k.py``); this drafts one entry per failing control,
and one per demoted primary battery test, from it (:mod:`gcpsig.supervised.demotion_drafts`) and
writes them to ``--out``, a new file. It never writes the amendment log: the owner reads each draft
and commits it there. The K step drafts them itself, dated the day it runs
(``lock_in_demotion_drafts.md``); this re-drafts them on another date, when an entry is committed on
a later day and its ordinal must be read again.

Usage::

    python scripts/study1_demotion_drafts.py --demotions RESULTS/lock_in_demotions.json \
        --registration R --lock-record configs/calibration_lock_record.yaml \
        --date YYYY-MM-DD --out DRAFTS.md

Reads no archive file. Refuses (exit 1) a demotions file not tied to R and to the lock record by
its bytes, a gate that refused lock-in, and an ``--out`` that exists or is the amendment log.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from gcpsig.supervised.demotion_drafts import draft_entries, write_drafts


def main(argv: Sequence[str] | None = None) -> int:
    """Draft the entries and write them; 0 when written, 1 when refused."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("--demotions", required=True, help="the K step's lock_in_demotions.json")
    parser.add_argument("--registration", required=True, help="R, the registration commit")
    parser.add_argument("--lock-record", required=True, help="K's calibration lock record")
    parser.add_argument("--date", required=True, help="the drafts' date, YYYY-MM-DD")
    parser.add_argument("--out", required=True, help="a new file for the drafts")
    args = parser.parse_args(argv)
    try:
        text = draft_entries(
            Path(args.demotions),
            registration=args.registration,
            lock_record=Path(args.lock_record),
            date=args.date,
        )
        write_drafts(text, Path(args.out))
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {text.count(chr(10) + '## ')} draft entries to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
