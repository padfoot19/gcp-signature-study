r"""Release the real runs of Phases 3 to 5 with check 2's failure disclosed (§11), written once.

Why this exists
---------------
§11's check 2 failed on 2026-12-26 and the study goes on with the failure disclosed (amendment
2026-12-27, second entry). The Phase-1 hold ends only when three conditions are met, and this step
holds the evidence to them (:func:`gcpsig.acquisition.failure_disclosed.release_result`):

1. the second program's two comparisons find every value of the main set's cleaned archives, the
   primary analysis's and §8's error-list arm's, in the files as fetched;
2. check 1 passes in the Phase-1 verdict;
3. check 2 gives each event the Z of the diagnosis's record there, to within 1e-6.

It writes ``phase1_failure_disclosed_release.json`` beside the Phase-1 verdict. Every real step after
check 2 reads the two files together and judges them again before it reads an archive. It runs after
``study1_phase1_run.py reproduce``, at the same commit, reads no archive's values, and takes seconds,
so it has no job file.

Usage::

    python scripts/study1_failure_disclosed_release.py \
        --phase1-verdict P1OUT/phase1_reproduction.json \
        --diagnosis-record record_final_2.json \
        --archive ARCHIVE --comparison primary.json \
        --error-list-archive EL_ARCHIVE --error-list-comparison error_list.json

Exit status: 0 the release written; 1 an input refused, or the release is there already; 3 a condition
is not met, and the hold stays.

References
----------
- ``docs/pre_registration.md`` §11 and the Lock-in clause ("The code that ends the hold with the
  failure disclosed"); ``docs/amendments.md`` 2026-12-27, second entry.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from gcpsig.acquisition.failure_disclosed import (
    CONTROL_ID,
    release_beside,
    release_result,
    require_disclosed_release,
)
from gcpsig.acquisition.phase1_run import Phase1HoldError
from gcpsig.controls.runners._verdict import start_state, unmoved, write_verdict

#: The Phase-1 hold's exit, as every driver it holds has it.
ORDER_REFUSED: Final[int] = 3


def main(argv: Sequence[str] | None = None) -> int:
    """Hold the evidence to §11's three conditions and write the release, or say why not."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    for name, said in (
        ("--phase1-verdict", "the Phase-1 verdict, written at this commit"),
        ("--diagnosis-record", "the record of the diagnosis of check 2's failure"),
        ("--archive", "the primary analysis's cleaned archive"),
        ("--comparison", "the second program's comparison of it"),
        ("--error-list-archive", "§8's error-list arm's cleaned archive"),
        ("--error-list-comparison", "the second program's comparison of it"),
    ):
        parser.add_argument(name, type=Path, required=True, help=said)
    args = parser.parse_args(argv)
    try:
        commit = start_state(Path(__file__))
        target = release_beside(args.phase1_verdict)
        if target.exists():
            raise FileExistsError(f"{target} is there already; the release is written once")
        result = release_result(
            args.phase1_verdict,
            args.diagnosis_record,
            {"primary": args.comparison, "error_list": args.error_list_comparison},
            {"primary": args.archive, "error_list": args.error_list_archive},
            git_head=commit,
        )
        unmoved(commit, Path(__file__))
        write_verdict(result, target, control_id=CONTROL_ID, git_commit=commit)
        released = require_disclosed_release(args.phase1_verdict, git_head=commit)
    except Phase1HoldError as held:
        print(f"the hold stays: {held}", file=sys.stderr)
        return ORDER_REFUSED
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as refused:
        print(f"refused: {type(refused).__name__}: {refused}", file=sys.stderr)
        return 1
    print(f"wrote {target}: the hold ends for real runs at {commit}")
    for arm, summary in sorted(result.archives.items()):
        print(
            f"{arm}: {summary['values_equal']} of {summary['values']} values found in the files, on "
            f"{summary['days_compared']} days; {summary['days_left_out']} left out by §4.1"
        )
    for sentence in released["failure_disclosed"]["says"]:
        print(sentence)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
