r"""Run Study 1's Phase 5 on the cleaned archive under both window rules, and write its record.

Why this exists
---------------
Phase 5's job entry, beside Phase 3's (``scripts/study1_phase3_run.py``). It runs after K, from a
clone pinned at the registration commit R, reading K's ``configs/registered.yaml`` (``--registered``,
the repository's own by default) through
:meth:`gcpsig.network.phase5_run.Phase5Config.from_registered`: §6.7's floor, the period reading's
floor (§9.2), B, the bootstrap's resamples, the null draws and the seed. A dry run before K reads a
file of the same form under a scratch path, holding the pre-registration's provisional values; the
loader validates it as it validates K's (:func:`gcpsig.registered.load_registered`). One step: plan and match Phase 5's contrast (exact active-egg sets preferred, its own
stream), build the period rule's blocks through the one helper Phase 3's driver calls
(:func:`gcpsig.supervised.phase3.period.headline_period_blocks`), read both rules on the primary and
§8's arms, zone the carrying reading (§7.4), and write the record under its provenance.

Reading a day of the archive before lock-in is RNG contact (``CLAUDE.md``): this is run on the
main set only after K.

Usage::

    python scripts/study1_phase5_run.py --processed DIR --registry FILE --out OUT [--registered FILE]
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.config import MAIN_SET
from gcpsig.eventset.index import build_archive_index
from gcpsig.network import phase5_run as run
from gcpsig.registered import DEFAULT_REGISTERED_PATH, RegisteredValuesError, load_registered
from gcpsig.supervised.phase3.period import headline_period_blocks


def main() -> int:
    """Run Phase 5 and write its record."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--first", default=MAIN_SET[0].isoformat())
    parser.add_argument("--last", default=MAIN_SET[1].isoformat())
    parser.add_argument("--error-list", type=Path, default=None)
    parser.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = run.Phase5Config.from_registered(load_registered(args.registered))
    except (OSError, RegisteredValuesError) as refused:
        sys.exit(f"refused: the registered values: {refused}")
    path = args.out / "phase5_record.json"
    if path.exists():
        sys.exit(f"refused before reading: {path} already exists")
    registry = load_event_registry(args.registry)
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    index = build_archive_index(args.processed, first, last)
    blocks = headline_period_blocks(
        args.processed, registry, index=index, first_day=first, last_day=last
    )
    prepared = run.prepare_phase5(
        registry, blocks, index=index, first_day=first, last_day=last, config=config
    )
    result = run.run_phase5_on_archive(
        prepared, config, args.processed, error_list_dir=args.error_list
    )
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        run.write_phase5_record(run.phase5_record(result, prepared), path, config=config)
    except (RuntimeError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    zone = result.primary.zone
    print(f"wrote {path}: {result.primary.reading.carrier} carries, zone {zone.zone}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
