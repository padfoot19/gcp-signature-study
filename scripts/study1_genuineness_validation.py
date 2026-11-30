"""§6.8.6's gate-validation: the verdict the lock-in gate requires (§10).

Reads the §9.2 floor and the locked c from the event-set verdict, runs both arms at §9.2's geometry
by the two-stage count and writes the verdict: 200 replicates an arm, passing at 197 or more and
failing at 181 or fewer, and otherwise run on to 1,900 and passing at 1,805 or more (amendment
2026-11-30, third entry). This is the central arm; the period arm is
``scripts/study1_genuineness_validation_period.py``. Nothing here reads real GCP data.

Provenance
----------
As ``scripts/study1_generator_battery.py``: the verdict records the imported code's commit, taken
when the process starts. The run is refused if that tree or this script is dirty or unknown, if the
script sits in another repository, or if the verdict file already exists, all before anything runs,
and the write is refused if the commit or tree moved while it ran.

Usage::

    python scripts/study1_genuineness_validation.py --out DIR --event-set VERDICT --workers 12
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    driver_repository_mismatch,
    source_state,
)
from gcpsig.controls.runners.genuineness_validation import (
    ValidationPlan,
    run_genuineness_validation,
    write_genuineness_validation_verdict,
)

_REPO = Path(__file__).resolve().parents[1]
#: This driver stamps what it writes, so an edit to it is dirt too (review, chunk 4, S6).
_DRIVER = (Path(__file__),)
#: The file the verdict is written to, under ``--out``. The lock-in gate keys verdicts by their
#: control id, not their name.
VERDICT_NAME = "genuineness_validation.json"


def _start_state() -> tuple[str, bool | None]:
    """Return the imported code's commit and dirty flag, or exit if they cannot vouch for a run."""
    mismatch = driver_repository_mismatch(_REPO)
    if mismatch is not None:
        sys.exit(f"refused: {mismatch}")
    commit, dirty = source_state(also=_DRIVER)
    if commit == GIT_COMMIT_UNAVAILABLE or dirty is not False:
        sys.exit(
            f"refused: the code to run is at {commit} with src/ or this driver dirty={dirty}; a "
            "verdict must name a clean commit"
        )
    return commit, dirty


def _floor_and_c(path: Path) -> tuple[float, float]:
    """Return §9.2's threshold and its c from the event-set verdict, or exit if it holds none."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    result = doc.get("result") if isinstance(doc, dict) else None
    threshold = result.get("threshold") if isinstance(result, dict) else None
    if not isinstance(threshold, dict):
        sys.exit(f"refused: {path} records no §9.2 threshold")
    try:
        return float(threshold["median_mmd"]), float(threshold["c_phi"])
    except (KeyError, TypeError, ValueError):
        sys.exit(f"refused: {path}'s §9.2 threshold names no floor or c: {threshold!r}")


def main() -> int:
    """Run the §6.8.6 gate-validation and write its verdict."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--event-set", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    es_floor, c_phi = _floor_and_c(args.event_set)
    start = _start_state()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / VERDICT_NAME
    if path.exists():
        sys.exit(f"refused before running: {path} already exists; move it aside to re-run")
    t0 = time.perf_counter()
    result = run_genuineness_validation(
        ValidationPlan(es_floor=es_floor, c_phi=c_phi), workers=args.workers
    )
    now = source_state(also=_DRIVER)
    if now != start:
        sys.exit(
            f"refused: HEAD or src/ moved while the verdict ran ({start} -> {now}); it would not "
            "name the code that ran"
        )
    write_genuineness_validation_verdict(result, path, git_commit=start[0])
    print(
        f"§6.8.6: {time.perf_counter() - t0:.0f} s -> {path} at {start[0]}; passed={result.passed} "
        f"uniform survived {result.uniform_survived} of {result.uniform_replicates} (triggered "
        f"{result.uniform_triggered}, not applicable {result.uniform_not_applicable}), "
        f"{result.uniform_reading}; carrier held {result.carrier_held} of "
        f"{result.carrier_replicates}, {result.carrier_reading}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
