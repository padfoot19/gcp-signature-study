"""Write §6.9.3's two coding sheets, one per rater, and the key that is not given to them.

Each rater gets the same sheet: every event the plan places, in either set, with the registry
fields ``configs/event_category_rubric.md`` lets a rater read (description, windows, recipe,
statistic), and blank columns for the category, the rule that fired and a one-line
justification. The sheet does not say which events are the tuning set's, on which §9.4 reads κ,
nor carry GCP's Include column. The key, which does, stays with the owner.

The raters are the owner and a second person the owner names (the owner, 2026-11-20). Each codes
alone. A returned sheet is read by :func:`gcpsig.alternatives.event_category.read_coding_sheet`,
and the two are reconciled and κ taken there.

Usage::

    python scripts/study1_category_sheets.py --registry data/registry/pred_formal_2026-09-26.html \
        --out data/auxiliary/event_category_coding_2026-11-20

References
----------
- ``docs/pre_registration.md`` §6.9.3 (the double coding), §9.4 (κ on the tuning set), §4.3.
- ``configs/event_category_rubric.md`` (the rubric, and the owner's decisions of 2026-11-20).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives.event_category import coding_sheet_rows, write_coding_sheet
from gcpsig.eventset.plan import SampleSet, plan_event_windows

#: The T at which an event's set is read; every T gives the same sets (§4.3, amendment 2026-11-14).
SET_T = 900


def sheets(registry_path: Path) -> tuple[list[dict[str, str]], dict[int, str]]:
    """Return the sheet's rows and the key: each planned event to its set.

    Every event the plan places, an event whose window an earlier one reads included
    (:meth:`gcpsig.eventset.plan.EventWindowPlan.event_ids`): the sheets code events, not
    windows. §9.4's κ reads a window two events register identically once, by the first in
    registry order (the owner's decision of 2026-12-09, item 3 (a)), so the copy's codes are on
    the sheet and read in no κ (:func:`gcpsig.alternatives.battery_run.tuning_event_ids`).
    """
    registry = load_event_registry(registry_path)
    plan = plan_event_windows(registry)
    sets: tuple[SampleSet, ...] = ("tuning", "main")
    key = {e: s for s in sets for e in plan.event_ids(s, SET_T)}
    rows = coding_sheet_rows(e for e in registry.events if e.id in key)
    return rows, dict(sorted(key.items()))


def main() -> None:
    """Write ``rater_a.csv``, ``rater_b.csv``, ``key.csv`` and ``manifest.json``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rows, key = sheets(args.registry)
    for rater in ("a", "b"):
        write_coding_sheet(rows, args.out / f"rater_{rater}.csv")
    with (args.out / "key.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("event_id", "sample_set"))
        writer.writerows(key.items())
    rubric = Path(__file__).resolve().parents[1] / "configs" / "event_category_rubric.md"
    manifest = {
        "registry": str(args.registry),
        "registry_sha256": hashlib.sha256(args.registry.read_bytes()).hexdigest(),
        "rubric_sha256": hashlib.sha256(rubric.read_bytes()).hexdigest(),
        "events": len(rows),
        "by_set": {s: sum(v == s for v in key.values()) for s in sorted(set(key.values()))},
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
