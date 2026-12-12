r"""Build §6.9.3's locked coding and the two raters' returned sheets from their frozen codes.

Why this exists
---------------
§11 freezes ``data/auxiliary/event_category_locked.csv`` and the two raters' returned sheets by
SHA-256 (``configs/auxiliary_manifest.yaml``: ``event_category``, ``event_category_first``,
``event_category_second``), and the battery reads all three. The raters' codes are frozen as JSON
outside the repository, each by a SHA-256 committed in ``docs/auxiliary/event_category_model_rater.md``,
but nothing built the three files from them (registry ``s1-event-category-model-rater``). This is
that step, for the owner to run once before R. It reads no archive file.

What it does is :func:`gcpsig.alternatives.event_category_lock.build_lock`'s: it reads the
procedure file and the rubric as committed at ``--repo``'s ``HEAD``, checks the four frozen files the
procedure file's tables name (the tuning set's round 2 and the main set's round 1, for each rater)
against those tables, the rubric, the plan and each other, and only then writes, each once and
read-only, into ``--out-dir``:

- ``event_category_locked.csv``, the two raters reconciled (§6.9.3's default: a disagreement is
  ``unclassifiable``);
- ``event_category_first.csv`` and ``event_category_second.csv``, rater A's and rater B's returned
  sheets;
- ``event_category_provenance.json``: each frozen file's path, SHA-256 and commit, the rubric's and
  the prompt's SHA-256, and the second rater's model and limit.

It prints the three SHA-256s under the manifest's key names, for the owner to commit before R. It
never writes the manifest, and ``--out-dir`` has no default: a lock into ``data/auxiliary`` is
asked for by name.

Usage::

    python scripts/study1_event_category_lock.py \
        --registry data/registry/pred_formal_2026-09-26.html --out-dir OUT [--repo REPO]

Exit status: 0, the files built and printed; 2, a check refused, and nothing it wrote is left.

References
----------
- ``docs/pre_registration.md`` §6.9.3 (the double coding and its default), §11 (the
  event-categories row).
- ``docs/amendments.md`` 2026-12-05 (third entry: the model rater and what is recorded of it).
- ``docs/auxiliary/event_category_model_rater.md`` (the procedure, its prompt and its tables).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from gcpsig.alternatives import event_category_lock as lock

_REPO = Path(__file__).resolve().parents[1]


def main(argv: Sequence[str] | None = None) -> int:
    """Build the three files and the provenance, or say which check refused."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=_REPO)
    args = parser.parse_args(argv)
    try:
        built = lock.build_lock(args.registry, args.out_dir, args.repo)
    except lock.LockRefusedError as refused:
        print(f"refused ({type(refused).__name__}): {refused}")
        return 2
    for path in built.paths.values():
        print(f"wrote {path}")
    print(f"wrote {built.provenance}")
    print(json.dumps(built.counts, indent=2))
    print("the manifest's lines, for the owner to commit before R:")
    for key, digest in built.sha256.items():
        print(f"{key}: {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
