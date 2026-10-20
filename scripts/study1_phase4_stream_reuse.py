r"""Measure whether the §6.8.5 gate's Type-I arms re-read the replicates the §6.6 design was chosen on.

Why this exists
---------------
The ``scripts/`` round's lens 1 (finding K1, 2026-10-20) found that the §6.6 design measurements
(M2 and M4: ``study1_phase4_combined_design.py`` and ``study1_phase4_maxt.py``) drew their null and
structured arms through the control's own stream helper. Replicate r of a design measurement and
replicate r of the gate's (a-i)/(a-ii) arms would then be one field. This measures it from the
records, and re-draws a few replicates to show the identity directly. It is a measurement: it
changes no part of the control and no cut.

What it runs
------------
- ``reuse``: for each of the eight arms, the 2026-10-16 gate record's p-values against M4's
  recorded ``minp53`` p-values (the adopted test; ``m2/<arm>.json`` under M4's directory). It
  reports the rejections at 0.01 in each, those shared, and the p-values' correlation. The two read
  different calendars (the gate the re-registered one, M4 the one before the 2026-10-08 repairs), so
  equal p-values are not expected and a correlation near 1 is what one field read twice gives;
  independent fields give about 0.
- ``draws``: replicates 0 to n-1 of one arm drawn from the design measurements' streams
  (``DESIGN_MEASUREMENT_STREAMS``, through ``combined_design._scores``), read by the production
  aggregate on each calendar, against the gate's record and M4's. Equality with both shows each
  record was drawn from those streams.

Usage::

    python scripts/study1_phase4_stream_reuse.py reuse --gate G --m4 M
    python scripts/study1_phase4_stream_reuse.py draws --gate G --m4 M --old-calendar C \
        --arm null_substrate --replicates 3

``G`` is the 2026-10-16 verdict's directory (``calendar.json`` and ``records/``), ``M`` M4's
(``results/phase4_maxt_2026-10-09``), ``C`` the pre-repair calendar the 2026-10-07 verdict read.

References
----------
- ``docs/phase4_diagnostics.md`` 2026-10-21 (this measurement); 2026-10-16 (the gate's records);
  2026-10-09 (M4's).
- ``docs/amendments.md`` 2026-10-21: the owner's decision on K1.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_combined_design as cd

from gcpsig.anomaly.enrichment import (
    aggregate_enrichment,
    build_aggregate_score_field,
)
from gcpsig.controls.phase4_control_run import load_calendar, production_plan
from gcpsig.controls.phase4_fields import StructureResponse, score_frame
from gcpsig.controls.runners.phase4_enrichment_control import (
    DESIGN_MEASUREMENT_STREAMS,
    _headline,
)

#: M4's record column for the adopted test: the min-p of `full` and §5.3's central window.
_ADOPTED = "minp53"


def _gate_record(gate: Path, arm: str) -> dict[str, Any]:
    found = sorted((gate / "records").glob(f"type_i_{arm}_*.json"))
    if len(found) != 1:
        raise SystemExit(f"{arm}: expected one gate record, found {len(found)}")
    record: dict[str, Any] = json.loads(found[0].read_text(encoding="utf-8"))
    return record


def _m4_p(m4: Path, arm: str) -> np.ndarray:
    doc = json.loads((m4 / "m2" / f"{arm}.json").read_text(encoding="utf-8"))
    if doc["first"] != 0:
        raise SystemExit(f"{arm}: M4's record does not start at replicate 0")
    return np.asarray(doc["p"], dtype=np.float64)[:, doc["configs"].index(_ADOPTED)]


def reuse(gate: Path, m4: Path) -> None:
    """Print, per arm, the gate's and M4's rejections at 0.01, those shared, and corr(p)."""
    totals = np.zeros(3, dtype=np.int64)
    for arm in DESIGN_MEASUREMENT_STREAMS:
        g = np.asarray(_gate_record(gate, arm)["values"], dtype=np.float64)
        s = _m4_p(m4, arm)
        n = min(g.size, s.size)
        rg, rs = g[:n] < 0.01, s[:n] < 0.01
        row = np.array([rg.sum(), rs.sum(), (rg & rs).sum()])
        totals += row
        corr = float(np.corrcoef(g[:n], s[:n])[0, 1])
        print(
            f"{arm:22s} n={n}  gate {row[0]:3d}  M4 {row[1]:3d}  shared {row[2]:3d}  "
            f"corr(p) {corr:.4f}  equal p {int(np.sum(g[:n] == s[:n]))}"
        )
    print(f"{'total':22s}         gate {totals[0]:3d}  M4 {totals[1]:3d}  shared {totals[2]:3d}")


def draws(gate: Path, m4: Path, old_calendar: Path, arm: str, replicates: int) -> None:
    """Re-draw replicates from the design streams and read them on both calendars."""
    plan = production_plan()
    grid = plan.grid
    record = _gate_record(gate, arm)
    response = record.get("response")
    new, _ = load_calendar(gate / "calendar.json")
    old, _ = load_calendar(old_calendar)
    cd._CTX.update(
        plan=plan,
        response=None if response is None else StructureResponse(**response),
        weekday_cov=None,
    )
    m4p = _m4_p(m4, arm)
    for r in range(replicates):
        scores, keep = cd._scores(arm, r)
        field = build_aggregate_score_field(
            score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
        )
        p_new = float(aggregate_enrichment(field, _headline(new)).p_value)
        p_old = float(aggregate_enrichment(field, _headline(old)).p_value)
        print(
            f"{arm} r={r}: re-calendar {p_new!r} gate {record['values'][r]!r} "
            f"({'equal' if p_new == record['values'][r] else 'DIFFER'}) | "
            f"old calendar {p_old!r} M4 {float(m4p[r])!r} "
            f"({'equal' if p_old == float(m4p[r]) else 'DIFFER'})"
        )


def main() -> None:
    """Read the command line and run one reading."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("reuse", "draws"):
        p = sub.add_parser(name)
        p.add_argument("--gate", type=Path, required=True)
        p.add_argument("--m4", type=Path, required=True)
        if name == "draws":
            p.add_argument("--old-calendar", type=Path, required=True)
            p.add_argument(
                "--arm", default="null_substrate", choices=list(DESIGN_MEASUREMENT_STREAMS)
            )
            p.add_argument("--replicates", type=int, default=3)
    args = parser.parse_args()
    if args.command == "reuse":
        reuse(args.gate, args.m4)
    else:
        draws(args.gate, args.m4, args.old_calendar, args.arm, args.replicates)


if __name__ == "__main__":
    main()
