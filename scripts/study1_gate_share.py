"""§6.8.6's gate read by the share of the effect a subset carries, on fresh replicates.

**Why.** §6.8.6 triggers when an effect at or above the floor falls under the floor on the
removal of one admissible subset. At the claimed size an even effect sits 1.7 times the floor,
and the gate triggers on 0.22 to 0.33 of its rejections, and on 0.53 at ten eggs
(``docs/phase6_diagnostics.md`` 2026-11-18). That run also read the gate by share: it triggers
when the worst admissible subset's removal leaves less than half of the effect. At thirty and
sixty-five eggs that reading triggered on no even effect and on 687 of 689 carried ones. It had
two costs no line was drawn for: at ten eggs it triggered on 0.28 of even effects, and it
triggered on none of the chance rejections of a set with no effect, where the registered gate
triggers on nine of ten. On 2026-11-18 the owner asked for the share reading to be confirmed on
fresh replicates.

**The candidate, fixed here before any replicate.** ``third``: an effect at or above the floor
triggers the gate when the worst admissible subset's removal leaves less than a third of it.
Below the floor the gate is not applicable, as registered. The cut was read from the stress
run's rows after that run, which is why this run draws fresh ones
(``results/study1_tree_stress_2026-11-18/scripts/share_cuts.log``): at a third the reading
triggered on 6 of 326 even-effect rejections at ten eggs, on none of 1,659 at thirty and
sixty-five, and on 673 of 689 carried ones.

**Design.** Fourteen cells at three egg counts, 11,000 replicates. Each count has a cell with
no effect, an even effect, an effect carried by one egg and one carried by one year. Otherwise
the stress run's size, floors, 450 events and replicate, under this run's own seed.

- *Thirty eggs:* ``null`` (4,000), ``window`` (400, ρ_w in the analysed 900 s), ``egg_04`` and
  ``egg_05`` (200 each: no correlation, one egg's mean raised by 0.04 and 0.05 SD over the
  analysed window), ``year_12`` and ``year_15`` (200 each: 12 and 15 ρ_w in the 33 events of
  2009 and nothing elsewhere).
- *Ten eggs:* ``n10_null`` (2,000), ``n10_window`` (800), ``n10_egg`` and ``n10_year`` (200
  each). One egg of ten holds a tenth of the trials, the limit of what §6.8.6 admits.
- *Sixty-five eggs:* ``n65_null`` (2,000), ``n65_window`` (200), ``n65_egg`` and ``n65_year``
  (200 each).

At ten and sixty-five eggs every effect is a multiple of the count's own ρ_w(N), the year's 12
times it, and the carrier egg's shift is thirty eggs' 0.04 SD scaled by √(N/30), which holds the
shift of the network score. Test C is read against a null of the cell's own egg count: the tree
run's 400 null-cell AUCs at thirty eggs, which the plan carries, and at ten and sixty-five the
first 400 replicates of the count's own null cell, on which Test C runs whatever the other tests
read.

**Readings.** Test D is read as §6.4 reads it since amendment 2026-11-18, by production's
``window_robust``. The gate is read five ways:

- ``registered``: §6.8.6 as written when this ran, a removal that leaves the effect under the
  floor. It was production's verdict then and is ``tree.floor_reading`` since amendment
  2026-11-19, second entry, which made the candidate the rule.
- ``third``: the candidate, and production's verdict since that amendment.
- ``half`` and ``quarter``: the same reading at those cuts.
- ``scaled_half``: at a half, with a single egg's removal read against what an even pairwise
  effect would keep at that egg count, ((N − 2)/(N − 1))². It is the other rule for a small
  roster that was considered, and it takes the generator's model of the effect into the rule.

Three lines are drawn for the candidate, fourteen cells in all. None changes §6.8.6, held or
not: the gate moves only by a dated amendment, which is the owner's decision.

1. *An even effect survives.* In ``window``, ``n10_window`` and ``n65_window`` the candidate
   triggers on at most 0.05 of the rejections the gate applies to.
2. *A carried effect is caught.* In each of the eight carrier cells it triggers on at least 0.90
   of them.
3. *What the gate lets through with no effect stays under Test A's own bound.* The candidate
   gives up the registered gate's hold on chance rejections. A positive verdict needs Test A in
   or near its clean-rejection zone, p under 0.005, so in each null cell the count of replicates
   with a positive verdict the candidate does not trigger on must have an exact binomial upper
   tail of at least 0.01 against 0.005: 31 of 4,000 or fewer, and 18 of 2,000 or fewer.

Reported and held to no line: every reading's triggers in every cell, the registered gate's
triggers by family, the §7.4 outcomes under the registered gate and under the candidate, and the
same count as line 3 under the registered gate.

**The instrument.** Two checks refuse the records, as in the stress run. The thirty-egg
``null``'s count of rejections at 0.05 must not have an exact two-sided binomial p under 0.001
against 0.05. And the registered verdict recomputed from each row's stored effect sizes must be
the verdict production gave: every share reading is computed from those numbers.

**Modelling choices** beyond the stress run's, which its docstring states.

- *The floors* are those measured at thirty eggs, at every count.
- *The carrier egg at another count.* Its shift is set by the scaling above and not tuned. A
  sizing pilot (workstation, 2026-11-19, a scratch seed, four sets a cell, the unperturbed
  contrast only) read the median MMD² at 1.6 times the floor for the egg at 0.023 SD among ten
  and 2.9 times for 0.059 SD among sixty-five, against 2.3 for 0.04 SD among thirty on the
  same seed, where the stress run's 200 sets read 2.0.
- *One carrier a cell.* An effect carried by two or more eggs, or by a few years, is not drawn:
  §6.8.6's subsets are single ones.
- *The roster* is the same in every window of a set.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_gate_share.py plan --calendar calendar.json --tree-plan tree_plan.json \
        --tree-records tree_records/ --out plan.json
    python scripts/study1_gate_share.py count --plan plan.json
    python scripts/study1_gate_share.py task --plan plan.json --index 0 --out records/
    python scripts/study1_gate_share.py compose --plan plan.json --records records/ --out share.json

``plan --pilot N`` writes a plan of N replicates a cell, and ``count`` prints a plan's tasks.

References
----------
- ``docs/pre_registration.md`` §6.4, §6.8.6, §7.2, §7.4.
- ``docs/amendments.md`` 2026-11-18 (§6.4's criterion, by which Test D is read here) and
  2026-11-19, second entry (§6.8.6 reads the candidate since; "registered" here is the reading
  before it).
- ``docs/phase6_diagnostics.md`` 2026-11-18 (the stress run: the share reading at a half, its
  line and its two costs) and 2026-10-30 (the gate at the tree run's size).
- ``docs/phase6_diagnostics.md`` 2026-11-19 (this measurement's result: all 14 lines held).
- ``docs/simulation_assumptions_register.md`` (R05, R23).
- ``scripts/study1_tree_stress.py`` (the worlds, the pools, the registered verdict's check),
  ``scripts/study1_test_d_rule.py`` (the plan, the records, the steps) and
  ``scripts/study1_tree_power.py`` (the replicate).
"""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scipy.stats import binomtest

from gcpsig.supervised.test_d import window_robust

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_test_d_rule as rule
import study1_tree_power as tree
import study1_tree_stress as stress

Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111802
#: The carrier egg's mean shift at ten and at sixty-five eggs, in SD: thirty eggs' 0.04 scaled by
#: √(N/30), which holds the network score's shift.
N10_EGG: Final[float] = 0.023
N65_EGG: Final[float] = 0.059
#: Shape and multiple of each cell, as ``study1_tree_power.event_spans`` reads them. The order is
#: the order a part runs in, the thirty-egg null apart, which the task table puts last: the
#: longest blocks first, the null cells' short ones at the end.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("n65_window", "window", 1.0),
    ("n65_egg", "carrier", N65_EGG),
    ("n65_year", "window@year_2009", 12.0),
    ("window", "window", 1.0),
    ("egg_04", "carrier", 0.04),
    ("egg_05", "carrier", 0.05),
    ("year_12", "window@year_2009", 12.0),
    ("year_15", "window@year_2009", 15.0),
    ("n10_window", "window", 1.0),
    ("n10_egg", "carrier", N10_EGG),
    ("n10_year", "window@year_2009", 12.0),
    ("n65_null", "null", 0.0),
    ("n10_null", "null", 0.0),
)
REPLICATES: Final[Mapping[str, int]] = {
    "null": 4_000,
    "n65_window": 200,
    "n65_egg": 200,
    "n65_year": 200,
    "window": 400,
    "egg_04": 200,
    "egg_05": 200,
    "year_12": 200,
    "year_15": 200,
    "n10_window": 800,
    "n10_egg": 200,
    "n10_year": 200,
    "n65_null": 2_000,
    "n10_null": 2_000,
}
#: The parts the task table is ordered in. The job file runs two of them a pack.
PARTS: Final[int] = 10
#: The leading replicates of a count's own null cell on which Test C runs: that count's pool.
C_LEADING: Final[int] = stress.C_LEADING
#: What a cell's replicate is drawn under where that is not the plan's geometry.
WORLDS: Final[Mapping[str, Mapping[str, Any]]] = {
    "n65_window": {"n_eggs": 65},
    "n65_egg": {"n_eggs": 65},
    "n65_year": {"n_eggs": 65},
    "n65_null": {"n_eggs": 65, "c_leading": C_LEADING},
    "n10_window": {"n_eggs": 10},
    "n10_egg": {"n_eggs": 10},
    "n10_year": {"n_eggs": 10},
    "n10_null": {"n_eggs": 10, "c_leading": C_LEADING},
}
#: The null cell a cell's Test C is read against. A cell not named reads the tree run's AUCs.
POOLS: Final[Mapping[str, str]] = {name: f"{name.split('_')[0]}_null" for name in WORLDS}
#: Line 1's cells, line 2's and line 3's.
EVEN: Final[tuple[str, ...]] = ("window", "n10_window", "n65_window")
CARRIERS: Final[tuple[str, ...]] = (
    "egg_04",
    "egg_05",
    "year_12",
    "year_15",
    "n10_egg",
    "n10_year",
    "n65_egg",
    "n65_year",
)
NULLS: Final[tuple[str, ...]] = ("null", "n10_null", "n65_null")
#: The readings of the gate, and the one the lines are drawn for.
GATES: Final[tuple[str, ...]] = ("registered", "third", "half", "quarter", "scaled_half")
CANDIDATE: Final[str] = "third"
#: A share reading's cut: the share of the effect the worst admissible subset's removal must
#: leave for the gate not to trigger.
CUTS: Final[Mapping[str, float]] = {"third": 1.0 / 3.0, "half": 0.5, "quarter": 0.25}
#: Line 1: the most an even effect, and line 2: the least a carrier, may trigger.
EVEN_MAX: Final[float] = 0.05
CARRIER_MIN: Final[float] = 0.90
#: Line 3: Test A's clean-rejection cut, and the exact upper tail under which a null cell's count
#: of positive verdicts the gate lets through is over it.
NULL_BOUND: Final[float] = 0.005
NULL_TAIL: Final[float] = 0.01
#: The gate's family whose removal ``scaled_half`` reads against an even effect's own loss.
EGG_FAMILY: Final[str] = "single_egg"


def robust(row: Row) -> bool:
    """Return §6.4's criterion on a row, by production's ``window_robust``."""
    return window_robust({label: p for label, (p, _) in row["test_d"].items()})


def gate_verdict(gate: Mapping[str, Any], reading: str, *, n_eggs: int) -> str:
    """Return the gate's verdict on one row under one of :data:`GATES`.

    ``n_eggs`` is the egg count of the row's cell, which ``scaled_half`` reads.

    Raises
    ------
    ValueError
        If the reading is not one of the five, or the registered verdict recomputed from the
        row's effect sizes is not the one production gave (``study1_tree_stress.gate_verdict``).
    """
    if reading not in GATES:
        raise ValueError(f"unknown reading of the gate {reading!r}")
    registered = stress.gate_verdict(gate, "registered")
    if reading == "registered" or registered == "not_applicable":
        return registered
    lowest = {k: v for k, v in gate["lowest_admissible"].items() if v is not None}
    if reading in CUTS:
        carried = min(lowest.values()) < CUTS[reading] * gate["es_full"]
    else:
        kept = ((n_eggs - 2) / (n_eggs - 1)) ** 2
        carried = any(
            value < CUTS["half"] * (kept if family == EGG_FAMILY else 1.0) * gate["es_full"]
            for family, value in lowest.items()
        )
    return "triggered" if carried else "survived"


def regate(row: Row, reading: str, *, n_eggs: int) -> Row:
    """Return the row with its gate's verdict under ``reading``; a row with no gate as it is."""
    if row["gate"] is None:
        return row
    verdict = gate_verdict(row["gate"], reading, n_eggs=n_eggs)
    return {**row, "gate": {**row["gate"], "verdict": verdict}}


def gate_shares(rows: Sequence[Row], *, n_eggs: int) -> dict[str, dict[str, Any]]:
    """Return, under each reading of the gate, its triggers among the rejections it applies to."""
    shares = {}
    for reading in GATES:
        verdicts = [
            gate_verdict(row["gate"], reading, n_eggs=n_eggs)
            for row in rows
            if row["gate"] is not None
        ]
        applies = [verdict for verdict in verdicts if verdict != "not_applicable"]
        shares[reading] = tree._rate(sum(v == "triggered" for v in applies), len(applies))
    return shares


def let_through(
    rows: Sequence[Row], null_aucs: Sequence[float], *, null_cell: bool, n_eggs: int
) -> dict[str, dict[str, Any]]:
    """Return, under each reading of the gate, the positive verdicts it does not trigger on.

    The verdict is §7.2's, with Test D by :func:`robust` and Test C against ``null_aucs`` as
    ``study1_tree_power.cell_summary`` reads it. The share is of all the cell's replicates.
    """
    positive = [
        row
        for i, row in enumerate(rows)
        if tree.classify(row, null_aucs, leave_out=i if null_cell else None, robust=robust)[
            "verdict"
        ]
        in tree.POSITIVE
    ]
    return {
        reading: tree._rate(
            sum(
                gate_verdict(row["gate"], reading, n_eggs=n_eggs) != "triggered" for row in positive
            ),
            len(rows),
        )
        for reading in GATES
    }


def null_line(passed: Mapping[str, Any]) -> dict[str, Any]:
    """Return line 3 on a null cell's count of positive verdicts the candidate lets through."""
    tail = float(binomtest(passed["count"], passed["n"], NULL_BOUND, alternative="greater").pvalue)
    return {
        "let_through": dict(passed),
        "bound": NULL_BOUND,
        "upper_tail": tail,
        "met": tail >= NULL_TAIL,
    }


def lines(
    gates: Mapping[str, Mapping[str, Mapping[str, Any]]],
    passed: Mapping[str, Mapping[str, Mapping[str, Any]]],
) -> dict[str, Any]:
    """Return the docstring's three lines, each cell with its share, its target and whether it held.

    ``gates`` is each cell's :func:`gate_shares` and ``passed`` each null cell's
    :func:`let_through`. A cell the gate applies to on no rejection holds no line.
    """
    even = {
        name: {
            "triggered": gates[name][CANDIDATE],
            "target": EVEN_MAX,
            "met": gates[name][CANDIDATE]["rate"] is not None
            and gates[name][CANDIDATE]["rate"] <= EVEN_MAX,
        }
        for name in EVEN
    }
    carried = {
        name: {
            "triggered": gates[name][CANDIDATE],
            "target": CARRIER_MIN,
            "met": gates[name][CANDIDATE]["rate"] is not None
            and gates[name][CANDIDATE]["rate"] >= CARRIER_MIN,
        }
        for name in CARRIERS
    }
    null = {name: null_line(passed[name][CANDIDATE]) for name in NULLS}
    drawn = [cell["met"] for block in (even, carried, null) for cell in block.values()]
    return {"even": even, "carried": carried, "null": null, "held": sum(drawn), "drawn": len(drawn)}


def compose(records: Path, design: Mapping[str, Any], spec: rule.Spec) -> dict[str, Any]:
    """Compose the records into the result, with the instrument's two checks.

    Raises
    ------
    ValueError
        If the records are incomplete or foreign (``study1_tree_power.read_table``), a count's
        null cell holds no AUC on a leading replicate (``study1_tree_stress.pool``), a row's
        stored gate verdict is not its effect sizes', or the thirty-egg null's Test A is off its
        level: its count of rejections at 0.05 has an exact two-sided binomial p under
        ``rule.LEVEL_CHECK_P`` against 0.05.
    """
    _, geometry, replicates, tree_aucs = rule.read_design(design, spec=spec)
    table, commit, peak = tree.read_table(
        records, rule.tasks(replicates, spec=spec), tree.design_digest(design)
    )
    # The table is in the packs' order. A count's pool and its null cell's own readings go by
    # replicate.
    rows = {name: sorted(cell, key=lambda row: row["replicate"]) for name, cell in table.items()}
    names = [name for name, _, _ in spec.cells]
    eggs = {name: int(spec.worlds.get(name, {}).get("n_eggs", geometry.n_eggs)) for name in names}
    pools = {name: stress.pool(name, rows, tree_aucs, pools=POOLS) for name in names}
    own_null = {name: POOLS.get(name) == name for name in names}
    gates = {name: gate_shares(rows[name], n_eggs=eggs[name]) for name in names}

    def summary(name: str, gate: str) -> dict[str, Any]:
        return tree.cell_summary(
            [regate(row, gate, n_eggs=eggs[name]) for row in rows[name]],
            pools[name],
            null_cell=own_null[name],
            robust=robust,
        )

    cells = {
        gate: {name: summary(name, gate) for name in names} for gate in ("registered", CANDIDATE)
    }
    check = cells["registered"][names[0]]["test_a"]["rejects_at_alpha"]
    check_p = float(binomtest(check["count"], check["n"], rule.ALPHA).pvalue)
    if check_p < rule.LEVEL_CHECK_P:
        raise ValueError(
            f"the thirty-egg null's Test A rejects {check['count']} of {check['n']} at "
            f"{rule.ALPHA}: binomial p = {check_p:.2g}"
        )
    passed = {
        name: let_through(rows[name], pools[name], null_cell=own_null[name], n_eggs=eggs[name])
        for name in names
    }
    read = lines(gates, passed)
    return {
        "commit": commit,
        "design_sha256": tree.design_digest(design),
        "seed": design["seed"],
        "replicates": replicates,
        "eggs": eggs,
        "peak_rss_gb": peak,
        "null_auc_counts": {name: len(aucs) for name, aucs in pools.items()},
        "null_level_binomial_p": check_p,
        "headline": f"{read['held']} of the {read['drawn']} lines held",
        "criteria": {"confirmed": read["held"] == read["drawn"]},
        "lines": read,
        "gate": gates,
        "let_through": passed,
        "cells": cells,
    }


def _composed_here(cells: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Refuse the first run's reading: this run has three lines and composes them itself."""
    raise TypeError("this run is composed by study1_gate_share.compose")


#: This file's run, as the first confirmation run's steps read it.
SPEC: Final[rule.Spec] = rule.Spec(
    driver=Path(__file__).stem,
    seed=SEED,
    cells=CELLS,
    replicates=REPLICATES,
    parts=PARTS,
    primary="four_small",
    criteria=_composed_here,
    declared={
        "worlds": {name: dict(world) for name, world in WORLDS.items()},
        "pools": dict(POOLS),
        "gates": list(GATES),
        "candidate": CANDIDATE,
        "cuts": dict(CUTS),
        "lines": {
            "even": list(EVEN),
            "carriers": list(CARRIERS),
            "nulls": list(NULLS),
            "even_max": EVEN_MAX,
            "carrier_min": CARRIER_MIN,
            "null_bound": NULL_BOUND,
            "null_tail": NULL_TAIL,
        },
    },
    worlds=WORLDS,
    composer=compose,
)


def main() -> int:
    """Write the plan, count its tasks, run one, or compose the records."""
    return rule.main(
        SPEC,
        description=(__doc__ or "").split("\n")[0],
        files=(Path(__file__), Path(stress.__file__), Path(rule.__file__), Path(tree.__file__)),
    )


if __name__ == "__main__":
    raise SystemExit(main())
