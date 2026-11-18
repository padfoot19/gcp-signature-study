"""The four-smallest reading of Test D, confirmed or refused on replicates that did not suggest it.

**Why.** The first confirmation run (``docs/phase6_diagnostics.md`` 2026-11-17) met its criteria
for the candidate it had fixed, six of the eight overlapping perturbations. One of its named
comparisons did better on the same rows on all three counts: Test A's p under 0.05 under each of
the four smallest perturbations. That reading had trailed on the spread shapes in the tree run's
rows, and the first run drew no spread shape, no artefact at the window's trailing edge and none
wider than a minute. On 2026-11-17 the owner asked for the four-smallest reading to be confirmed
on a fresh run that includes spread shapes, and for those artefacts to be tested. The first run's
rows suggested this candidate, so they cannot confirm it.

**The candidate.** Test A's result is robust when its p stays under 0.05 under each of §6.4's four
smallest perturbations: the start shifts of ±1 minute and the durations ×0.75 and ×1.25. The other
eight would be reported and gate nothing.

Three other readings are made of the same rows. They are named here so that they are comparisons
and not later choices, and they decide nothing:

- p under 0.05 in at least 6 of the 8 perturbations whose window overlaps the analysed one, the
  first run's candidate;
- p under 0.05 in at least 7 of the 13 windows, the unperturbed one counted;
- §6.4's criterion as registered then: one p band under all 12 (until amendment 2026-11-18).

**Design.** Ten cells at the tree run's geometry, floors, 450 events and replicate
(``study1_tree_power.run_replicate``), under this run's own seed.

Effects the candidate must keep:

- ``window_1``, 800 replicates: ρ_w in the analysed 900 s and nowhere else, §6.8.7's anchor.
- ``span_1``, 800: ρ_w at every second of the 4,500 s Test D reads. The analysed window holds
  the anchor's effect, and so does every perturbed one.
- ``event_4``, 400: four times the claimed per-event total, spread over each event's registered
  seconds. At once and twice the claim Test A itself seldom rejects this shape (0.10 and 0.365 in
  the tree run), so those sizes say little about Test D.

Artefacts the candidate must refuse, each three times the window shape's total in 60 s:

- ``edge_3``, 200: in the first 60 s of the analysed window. A start one minute later removes it,
  and so does the window shortened to ×0.75.
- ``trail_3``, 200: in the last 60 s. A start one minute earlier removes it, and so does ×0.75.

Three times, because the first run found the share that gets through no smaller at the larger
size: every window that holds the burst then rejects, and chance supplies the rest.

Wider edge effects, reported with no criterion: the same total in the first W seconds.

- ``lead120_3``, ``lead180_3``, ``lead300_3``, 200 each: three times the total in the first 2, 3
  and 5 minutes.
- ``lead300_1``, 200: the claimed total in the first 5 minutes.

And ``null``, 2,000: no effect. About one in twenty rejects at 0.05, and Test D runs on those.

Test C runs only where it decides §7.2's class. Its p is read against the 400 null-cell AUCs of the
tree run, which the plan carries: one shared null at the same geometry (amendment 2026-11-14,
third entry).

**Reading, fixed here before any replicate.** Under the candidate:

1. *Power at the anchor's size.* In ``window_1`` and in ``span_1`` the share of positive verdicts,
   strong rejection or suggestive confirmation, is at least 0.80, the protocol's target.
2. *A spread effect is kept.* In ``event_4`` at least 0.85 of Test A's rejections read robust.
   The protocol sets no power target for this shape, and its share of positive verdicts with Test
   D not read was 0.865 in the tree run, so 0.80 there would test Test A and not this reading.
   0.85 is the share the candidate held on the anchor in the first run, 0.89, less two standard
   errors of a 400-replicate cell, rounded down.
3. *The artefact.* In ``edge_3`` and in ``trail_3`` at least 0.90 of Test A's rejections read
   fragile.
4. *Reported and not criteria:* for ``null`` and each wider edge, the share of Test A's rejections
   that read robust and the share of positive verdicts. Test A's level bounds a false positive
   whatever Test D reads. §6.4 does not say how wide an effect at the boundary Test D must refuse;
   the shifts it names are 1, 5, 15 and 30 minutes.

The candidate is confirmed when 1, 2 and 3 hold, on the shares themselves. Each is given with its
Wilson interval. Confirmed or not, this run changes no rule: §6.4 moves only by a dated amendment,
which is the owner's decision.

**The instrument.** As in the first run: the records are refused if the null cell's count of
rejections at 0.05 has an exact two-sided binomial p under 0.001 against 0.05.

**Modelling choices** beyond the two runs', which their docstrings state.

- *What the construction implies for the wider edges.* A perturbed window keeps about the square
  of the share of the effect's seconds it holds, rescaled by its length (the tree run's entry:
  measured 0.88, 0.44, 0.99 and 0.42 against 0.87, 0.44, 1.00 and 0.44). The start one minute
  later keeps 0.25, 0.44 and 0.64 of a 2, 3 and 5 minute edge's MMD², and the window at ×0.75
  keeps 0.007, 0.25 and 0.69. At three times the total the unperturbed MMD² is about nine times
  what it is at the claimed total. So the candidate should refuse most of ``lead120_3``, where
  ×0.75 holds 7.5 of the 120 s, and keep most of ``lead180_3`` and ``lead300_3``. These are
  expectations, written down so that the result can be read against them, and not criteria.
- *The shapes, checked before the run.* A workstation check of one replicate of each new shape
  (2026-11-17, three baselines an event, a scratch seed) found the trailing edge in the four
  windows that hold its minute, +1 and +5 minutes, ×1.25 and ×1.5. For the edges of 2, 3 and 5
  minutes at three times the total, the start one minute later kept 0.21, 0.55 and 0.66 of the
  unperturbed MMD² and the window at ×0.75 kept 0.004, 0.29 and 0.63. At 36 events and a burst
  whose MMD² is a thousand times the noise, the window that ends where a trailing edge starts
  kept under 0.002 of it in four replicates, as the window that starts where a leading edge ends
  did.
- *Sizes of the cells.* 800 replicates in the two cells of criterion 1, so that a true share of
  0.82 passes about 0.93 of the time. At 400 it would pass 0.87 of the time.
- *The tasks' order.* Eight parts, each holding an eighth of every cell's blocks with the long
  ones first, so that a pack of one part fills its cores twice over (the job file).

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_test_d_small.py plan --calendar calendar.json --tree-plan tree_plan.json \
        --tree-records tree_records/ --out plan.json
    python scripts/study1_test_d_small.py count --plan plan.json
    python scripts/study1_test_d_small.py task --plan plan.json --index 0 --out records/
    python scripts/study1_test_d_small.py compose --plan plan.json --records records/ --out small.json

``plan --pilot N`` writes a plan of N replicates a cell, and ``count`` prints a plan's tasks.

References
----------
- ``docs/pre_registration.md`` §6.4, §7.1, §7.2.
- ``docs/phase6_diagnostics.md`` 2026-11-17 (the run that suggested the candidate) and 2026-11-16,
  second entry (the tree run: the shapes, and what a perturbed window keeps).
- ``docs/phase6_diagnostics.md`` 2026-11-17, second entry (this measurement's result: the criteria
  were met).
- ``scripts/study1_test_d_rule.py`` (the readings, the plan, the records and the steps).
- ``scripts/study1_tree_power.py`` (the replicate, the 450 events, the reading of a row).
- May, E. C. & Spottiswoode, S. J. P. (2002), as ``docs/proposal_v2.tex`` cites them for the
  event-window criticism.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_test_d_rule as rule
import study1_tree_power as tree

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111701
#: Shape and multiple of each cell, as ``study1_tree_power.rho_profile`` reads them.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("window_1", "window", 1.0),
    ("span_1", "span", 1.0),
    ("event_4", "event", 4.0),
    ("edge_3", "edge", 3.0),
    ("trail_3", "trail", 3.0),
    ("lead120_3", "lead_120", 3.0),
    ("lead180_3", "lead_180", 3.0),
    ("lead300_3", "lead_300", 3.0),
    ("lead300_1", "lead_300", 1.0),
)
REPLICATES: Final[Mapping[str, int]] = {
    "null": 2_000,
    "window_1": 800,
    "span_1": 800,
    "event_4": 400,
    "edge_3": 200,
    "trail_3": 200,
    "lead120_3": 200,
    "lead180_3": 200,
    "lead300_3": 200,
    "lead300_1": 200,
}
#: The parts the task table is ordered in: one pack of the job file each.
PARTS: Final[int] = 8
#: The candidate, by its name among ``study1_test_d_rule.rules``.
PRIMARY: Final[str] = "four_small"
#: Criterion 1's cells, held to ``study1_test_d_rule.POWER_TARGET`` on the positive verdict.
POWER: Final[tuple[str, ...]] = ("window_1", "span_1")
#: Criterion 2's cell and the share of its rejections the candidate must read robust.
KEPT: Final[tuple[str, ...]] = ("event_4",)
KEPT_TARGET: Final[float] = 0.85
#: Criterion 3's cells, held to ``study1_test_d_rule.FRAGILE_TARGET`` on the fragile share.
ARTEFACT: Final[tuple[str, ...]] = ("edge_3", "trail_3")
#: The cells that are reported and decide nothing, the null cell first.
REPORTED: Final[tuple[str, ...]] = ("null", "lead120_3", "lead180_3", "lead300_3", "lead300_1")


def _held(share: Mapping[str, Any], target: float) -> bool:
    """Return whether a share with a rate reaches its target; a cell with no rejection does not."""
    return share["rate"] is not None and share["rate"] >= target


def criteria(cells: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Return the docstring's reading of the candidate's summaries, cell by cell."""
    power = {
        name: {
            "positive": cells[name]["positive"],
            "target": rule.POWER_TARGET,
            "met": _held(cells[name]["positive"], rule.POWER_TARGET),
        }
        for name in POWER
    }
    kept = {}
    for name in KEPT:
        robust = cells[name]["test_d"]["robust_given_rejection"]
        kept[name] = {
            "robust_given_rejection": robust,
            "target": KEPT_TARGET,
            "met": _held(robust, KEPT_TARGET),
        }
    artefact = {}
    for name in ARTEFACT:
        fragile = rule._fragile(cells[name])
        artefact[name] = {
            "fragile_given_rejection": fragile,
            "target": rule.FRAGILE_TARGET,
            "met": _held(fragile, rule.FRAGILE_TARGET),
        }
    reported = {
        name: {
            "robust_given_rejection": cells[name]["test_d"]["robust_given_rejection"],
            "positive": cells[name]["positive"],
        }
        for name in REPORTED
    }
    return {
        "power": power,
        "kept": kept,
        "artefact": artefact,
        "reported": reported,
        "confirmed": all(cell["met"] for part in (power, kept, artefact) for cell in part.values()),
    }


#: This file's run, as the first run's steps read it.
SPEC: Final[rule.Spec] = rule.Spec(
    driver=Path(__file__).stem,
    seed=SEED,
    cells=CELLS,
    replicates=REPLICATES,
    parts=PARTS,
    primary=PRIMARY,
    criteria=criteria,
    declared={
        "power_cells": list(POWER),
        "kept_cells": list(KEPT),
        "kept_target": KEPT_TARGET,
        "artefact_cells": list(ARTEFACT),
        "reported_cells": list(REPORTED),
        "edges": {shape: list(tree.EDGES[shape]) for _, shape, _ in CELLS if shape in tree.EDGES},
    },
)


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    return rule.main(
        SPEC,
        description=(__doc__ or "").split("\n")[0],
        files=(Path(__file__), Path(rule.__file__), Path(tree.__file__)),
    )


if __name__ == "__main__":
    raise SystemExit(main())
