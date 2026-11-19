"""Test D's two candidate readings and the genuineness gate, in worlds no earlier run drew.

**Why.** Every run of Test D, the gate and the outcome tree so far drew one world: thirty eggs,
complete data, every event alike, and an effect spread evenly over the eggs
(``docs/simulation_assumptions_register.md``, section 6). Two rules wait on those runs: §6.4's
criterion, with two candidate readings confirmed on fresh replicates
(``docs/phase6_diagnostics.md`` 2026-11-17, both entries), and §6.8.6's gate, which at the claimed
size triggers on a quarter of evenly spread rejections. On 2026-11-18 the owner asked for a run
that moves the assumptions those runs held fixed, before either rule is amended.

**Design.** Seventeen cells in six blocks. Each block moves one assumption and leaves the others
as the earlier runs had them; a benchmark block moves none. Otherwise the tree run's size, floors,
450 events and replicate (``study1_tree_power.run_replicate``), under this run's own seed.

- *Benchmark*: thirty eggs, complete data, every event alike. ``null`` (2,000 replicates) and
  ``window`` (400), ρ_w in the analysed 900 s.
- *Ten eggs* and *sixty-five eggs*: every window at that count, each effect a multiple of the
  count's own ρ_w(N), so the per-event Z is the claim's. ``n10_null`` and ``n65_null`` (400 each),
  ``n10_window`` and ``n65_window`` (400 each), ``n10_edge`` and ``n65_edge`` (100 each): three
  times the window shape's total in the window's first 60 s.
- *Uneven events*: the set's total in some events only. ``half`` (400): every second event of
  the calendar, at 2 ρ_w. ``quarter`` (400): every fourth, at about 4 ρ_w.
- *Missing data*: 8% of each event's seconds reported by no egg, the baselines complete. The two
  sides' coverage differs by 0.08, inside §4.5's tolerance of 0.10. ``missing_null`` (2,000),
  ``missing_window`` (400), ``missing_edge`` (100).
- *Carriers*: an effect that is in one egg or one year and nowhere else. ``egg_04`` and
  ``egg_05`` (200 each): no correlation, and one egg's mean raised by 0.04 and 0.05 SD over the
  analysed window of every event. ``year_12`` and ``year_15`` (200 each): generator (ii) at 12
  and 15 ρ_w in the analysed window of the 33 events of 2009, and no effect in any other event.

Test C runs where it decides §7.2's class, and is read against a null of the cell's own world.
For the benchmark, the uneven events and the carriers that is the tree run's 400 null-cell AUCs,
which the plan carries. For the ten-egg, sixty-five-egg and missing-data blocks it is the first
400 replicates of the block's own null cell, on which Test C runs whatever the other tests read;
a replicate among them is read against the others.

**Readings, fixed here before any replicate.** Test D is read four ways, as in the second
confirmation run: under the four smallest perturbations, six of the eight that overlap, seven of
the thirteen windows, and as registered. The gate is read three ways:

- ``registered``: §6.8.6 as written when this ran, a removal that leaves the effect under the
  floor. It was production's verdict then and is ``tree.floor_reading`` since amendment
  2026-11-19, second entry, under which §6.8.6 reads the share a removal leaves, at a third.
- ``half``: an effect at or above the floor triggers when the worst admissible subset's removal
  leaves less than half of it. Below the floor it is not applicable, as registered.
- ``both``: it triggers when the registered reading and ``half`` both do.

Four lines are drawn. None changes a rule, held or not: §6.4 and §6.8.6 move only by dated
amendments, which are the owner's decisions.

1. *A real effect is kept.* In ``n10_window``, ``n65_window``, ``half``, ``quarter`` and
   ``missing_window``, at least 0.85 of Test A's rejections read robust, under the four smallest
   and under six of eight each. 0.85 is the second confirmation run's bar. Six of eight read 0.86
   on the anchor there, so its line is to be read beside the benchmark ``window``.
2. *An artefact is refused.* In ``n10_edge``, ``n65_edge`` and ``missing_edge``, at least 0.90
   of Test A's rejections read fragile, under each of the two.
3. *Test A holds its level with no effect.* In each of the four null cells the count of p under
   0.05 has an exact binomial upper tail of at least 0.01 against 0.05: 123 of 2,000 or fewer,
   and 31 of 400 or fewer. The share of p above 0.95 is reported beside it.
4. *The share reading tells a carrier from an even effect.* Under ``half`` the gate triggers on
   at most 0.05 of the rejections it applies to in ``window``, and on at least 0.90 of them in
   each carrier cell.

Reported and held to no line: every cell's share of positive verdicts, the §7.4 outcomes under
each reading of the gate, and the registered gate's triggers by block.

**The instrument.** Two checks refuse the records. The benchmark ``null``'s count of rejections
at 0.05 must not have an exact two-sided binomial p under 0.001 against 0.05, as in the two
confirmation runs. And the registered verdict recomputed from each row's stored effect sizes must
be the verdict production gave: the two share readings are computed from those numbers.

**Modelling choices** beyond the three runs', which their docstrings state.

- *One assumption a block.* No two are moved together, and a roster that changes within a set is
  not drawn.
- *Another egg count.* The floors are those measured at thirty eggs. A sizing pilot (workstation,
  2026-11-18, a scratch seed, three or four sets a cell, the unperturbed contrast only) read the
  median MMD² at ρ_w(N) at 1.7, 1.3 and 1.7 times the floor at 10, 30 and 65 eggs. Phase 5's
  floor is thirty eggs' too, and its reading at another count is reported and not interpreted.
- *Uneven events.* The events that carry are every second, or every fourth, in the calendar's
  order, so they are spread over the years. The pilot's four sets each rejected, in both cells.
- *Missing seconds* are single seconds over the whole span Test D reads, so each perturbed
  window holds a share of its own. A scratch check at 90 against 900 windows (2026-11-18, 400
  sets) read Test A's p above 0.95 in 0.160 of sets with the events' seconds missing and in 0.055
  with them complete, on the same draws, and under 0.05 in 0.083 against 0.068.
- *The carriers' sizes.* The pilot read the median MMD² at 1.8 and 4.0 times the floor for the
  egg at 0.04 and 0.05 SD, and at 3.0 times for the year at 15 ρ_w; 12 ρ_w was not piloted. The
  smaller of each pair sits where the registered gate triggers on an even effect, and the larger
  above it. Removing the carrier left about none of the effect in every pilot set.
- *The carrier egg* is drawn in integer counts, generator (i) on that egg alone. Its events hold
  no correlation.
- *The tasks' order.* Ten parts, each holding every tenth block of every cell, the
  sixty-five-egg blocks first and the null cells last. The job file runs two parts a pack, on a
  whole node. The records are read back in replicate order.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    python scripts/study1_tree_stress.py plan --calendar calendar.json --tree-plan tree_plan.json \
        --tree-records tree_records/ --out plan.json
    python scripts/study1_tree_stress.py count --plan plan.json
    python scripts/study1_tree_stress.py task --plan plan.json --index 0 --out records/
    python scripts/study1_tree_stress.py compose --plan plan.json --records records/ --out stress.json

``plan --pilot N`` writes a plan of N replicates a cell, and ``count`` prints a plan's tasks.

References
----------
- ``docs/pre_registration.md`` §4.5, §6.4, §6.8.6, §7.2, §7.4.
- ``docs/simulation_assumptions_register.md`` (sections 3 and 6: the assumptions moved here).
- ``docs/phase6_diagnostics.md`` 2026-11-17, both entries (the two candidate readings), and
  2026-10-30 (the gate at the tree run's size).
- ``docs/phase6_diagnostics.md`` 2026-11-18 (this measurement's result: 21 of the 25 lines held;
  the four that did not are three of the missing-data block's and six of eight's in ``half``).
- ``scripts/study1_test_d_rule.py`` (the readings of Test D, the plan, the records, the steps).
- ``scripts/study1_tree_power.py`` (the replicate and every world it draws).
"""

from __future__ import annotations

import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_test_d_rule as rule
import study1_tree_power as tree

Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111801
#: Shape and multiple of each cell, as ``study1_tree_power.event_spans`` reads them. The order is
#: the order a part runs in, the benchmark null apart, which the task table puts last: the
#: longest blocks first, the null cells' short ones at the end.
CELLS: Final[tuple[tuple[str, str, float], ...]] = (
    ("null", "null", 0.0),
    ("n65_window", "window", 1.0),
    ("n65_edge", "edge", 3.0),
    ("window", "window", 1.0),
    ("half", "window@every_2", 1.0),
    ("quarter", "window@every_4", 1.0),
    ("missing_window", "window", 1.0),
    ("missing_edge", "edge", 3.0),
    ("egg_04", "carrier", 0.04),
    ("egg_05", "carrier", 0.05),
    ("year_12", "window@year_2009", 12.0),
    ("year_15", "window@year_2009", 15.0),
    ("n10_window", "window", 1.0),
    ("n10_edge", "edge", 3.0),
    ("n65_null", "null", 0.0),
    ("n10_null", "null", 0.0),
    ("missing_null", "null", 0.0),
)
REPLICATES: Final[Mapping[str, int]] = {
    "null": 2_000,
    "n65_window": 400,
    "n65_edge": 100,
    "window": 400,
    "half": 400,
    "quarter": 400,
    "missing_window": 400,
    "missing_edge": 100,
    "egg_04": 200,
    "egg_05": 200,
    "year_12": 200,
    "year_15": 200,
    "n10_window": 400,
    "n10_edge": 100,
    "n65_null": 400,
    "n10_null": 400,
    "missing_null": 2_000,
}
#: The parts the task table is ordered in. The job file runs two of them a pack.
PARTS: Final[int] = 10
#: The share of each event's seconds no egg reports in the missing-data block.
MISSING: Final[float] = 0.08
#: The leading replicates of a block's own null cell on which Test C runs: that block's pool.
C_LEADING: Final[int] = 400
#: What a cell's replicate is drawn under where that is not the plan's geometry.
WORLDS: Final[Mapping[str, Mapping[str, Any]]] = {
    "n65_window": {"n_eggs": 65},
    "n65_edge": {"n_eggs": 65},
    "n65_null": {"n_eggs": 65, "c_leading": C_LEADING},
    "n10_window": {"n_eggs": 10},
    "n10_edge": {"n_eggs": 10},
    "n10_null": {"n_eggs": 10, "c_leading": C_LEADING},
    "missing_window": {"missing": MISSING},
    "missing_edge": {"missing": MISSING},
    "missing_null": {"missing": MISSING, "c_leading": C_LEADING},
}
#: The null cell a cell's Test C is read against. A cell not named reads the tree run's AUCs.
POOLS: Final[Mapping[str, str]] = {
    "n65_window": "n65_null",
    "n65_edge": "n65_null",
    "n65_null": "n65_null",
    "n10_window": "n10_null",
    "n10_edge": "n10_null",
    "n10_null": "n10_null",
    "missing_window": "missing_null",
    "missing_edge": "missing_null",
    "missing_null": "missing_null",
}
#: Line 1's cells, line 2's, line 3's and line 4's, and the benchmark's even effect.
KEPT: Final[tuple[str, ...]] = ("n10_window", "n65_window", "half", "quarter", "missing_window")
REFUSED: Final[tuple[str, ...]] = ("n10_edge", "n65_edge", "missing_edge")
NULLS: Final[tuple[str, ...]] = ("null", "n10_null", "n65_null", "missing_null")
CARRIERS: Final[tuple[str, ...]] = ("egg_04", "egg_05", "year_12", "year_15")
EVEN: Final[str] = "window"
#: The two readings of Test D that lines 1 and 2 are drawn for, among ``rule.rules``.
CANDIDATES: Final[tuple[str, ...]] = ("four_small", "six_of_eight")
#: The three readings of the gate.
GATES: Final[tuple[str, ...]] = ("registered", "half", "both")
#: ``half``'s cut: the share of the effect the worst admissible subset's removal must leave.
SHARE_CUT: Final[float] = 0.5
KEPT_TARGET: Final[float] = 0.85
FRAGILE_TARGET: Final[float] = rule.FRAGILE_TARGET
#: Line 3: the exact binomial upper tail under which a null cell is off Test A's level.
LEVEL_TAIL: Final[float] = 0.01
#: Line 4: the most an even effect, and the least a carrier, may trigger under ``half``.
EVEN_MAX: Final[float] = 0.05
CARRIER_MIN: Final[float] = 0.90
_VERDICTS: Final[tuple[str, ...]] = ("not_applicable", "triggered", "survived")


def _registered(gate: Mapping[str, Any]) -> str:
    """Return §6.8.6's verdict from a row's stored effect sizes."""
    lowest = [value for value in gate["lowest_admissible"].values() if value is not None]
    if gate["es_full"] < gate["es_floor"] or not lowest:
        return "not_applicable"
    return "triggered" if min(lowest) < gate["es_floor"] else "survived"


def gate_verdict(gate: Mapping[str, Any], reading: str) -> str:
    """Return the gate's verdict on one row under one of :data:`GATES`.

    Raises
    ------
    ValueError
        If the reading is not one of the three, or the registered verdict recomputed from the
        row's effect sizes is not the one production gave.
    """
    if reading not in GATES:
        raise ValueError(f"unknown reading of the gate {reading!r}")
    registered = _registered(gate)
    if registered != gate["verdict"] or registered not in _VERDICTS:
        raise ValueError(
            f"the gate's stored verdict {gate['verdict']!r} is not its effect sizes' {registered!r}"
        )
    if reading == "registered" or registered == "not_applicable":
        return registered
    lowest = min(value for value in gate["lowest_admissible"].values() if value is not None)
    carried = lowest < SHARE_CUT * gate["es_full"]
    if reading == "half":
        return "triggered" if carried else "survived"
    return "triggered" if carried and registered == "triggered" else "survived"


def regate(row: Row, reading: str) -> Row:
    """Return the row with its gate's verdict under ``reading``; a row with no gate as it is."""
    if row["gate"] is None:
        return row
    return {**row, "gate": {**row["gate"], "verdict": gate_verdict(row["gate"], reading)}}


def pool(
    name: str,
    rows: Mapping[str, Sequence[Row]],
    tree_aucs: Sequence[float],
    *,
    pools: Mapping[str, str] = POOLS,
) -> list[float]:
    """Return the null AUCs a cell's Test C is read against.

    A block's pool is the leading replicates of its own null cell. They must open the cell's rows
    in replicate order: a null-cell replicate is read against the others by its place among them.
    ``pools`` names each cell's null cell; the default is this run's, and a run that draws other
    cells in the same way gives its own.

    Raises
    ------
    ValueError
        If a block's own null cell does not open with its leading replicates in order, or holds
        no AUC on one of them.
    """
    if name not in pools:
        return list(tree_aucs)
    leading = rows[pools[name]][:C_LEADING]
    if [row["replicate"] for row in leading] != list(range(len(leading))):
        raise ValueError(f"{pools[name]} does not open with its leading replicates in order")
    aucs = [row["test_c_auc"] for row in leading]
    if not aucs or any(auc is None for auc in aucs):
        raise ValueError(f"{pools[name]} holds no AUC on one of its leading replicates")
    return [float(auc) for auc in aucs]


def _held(share: Mapping[str, Any], target: float) -> bool:
    """Return whether a share with a rate reaches its target; a cell with no rejection does not."""
    return share["rate"] is not None and share["rate"] >= target


def gate_shares(rows: Sequence[Row]) -> dict[str, dict[str, Any]]:
    """Return, under each reading of the gate, its triggers among the rejections it applies to."""
    shares = {}
    for reading in GATES:
        verdicts = [gate_verdict(row["gate"], reading) for row in rows if row["gate"] is not None]
        applies = [verdict for verdict in verdicts if verdict != "not_applicable"]
        shares[reading] = tree._rate(sum(v == "triggered" for v in applies), len(applies))
    return shares


def level(rows: Sequence[Row]) -> dict[str, Any]:
    """Return a null cell's rejections at 0.05, their exact upper tail, and its p above 0.95."""
    rejects = sum(row["test_a_p"] < rule.ALPHA for row in rows)
    tail = float(binomtest(rejects, len(rows), rule.ALPHA, alternative="greater").pvalue)
    return {
        "rejects_at_alpha": tree._rate(rejects, len(rows)),
        "upper_tail": tail,
        "p_above_0.95": tree._rate(sum(row["test_a_p"] > 0.95 for row in rows), len(rows)),
        "met": tail >= LEVEL_TAIL,
    }


def lines(
    test_d: Mapping[str, Mapping[str, Mapping[str, Any]]],
    gates: Mapping[str, Mapping[str, Mapping[str, Any]]],
    levels: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the docstring's four lines, each cell with its share, its target and whether it held.

    ``test_d`` is the cells' summaries by reading of Test D, ``gates`` each cell's
    :func:`gate_shares`, and ``levels`` each null cell's :func:`level`.
    """
    kept: dict[str, Any] = {}
    refused: dict[str, Any] = {}
    for reading in CANDIDATES:
        cells = test_d[reading]
        kept[reading] = {
            name: {
                "robust_given_rejection": cells[name]["test_d"]["robust_given_rejection"],
                "target": KEPT_TARGET,
                "met": _held(cells[name]["test_d"]["robust_given_rejection"], KEPT_TARGET),
            }
            for name in (EVEN, *KEPT)
        }
        refused[reading] = {
            name: {
                "fragile_given_rejection": rule._fragile(cells[name]),
                "target": FRAGILE_TARGET,
                "met": _held(rule._fragile(cells[name]), FRAGILE_TARGET),
            }
            for name in REFUSED
        }
    even = gates[EVEN]["half"]
    share = {
        EVEN: {
            "triggered": even,
            "target": EVEN_MAX,
            "met": even["rate"] is not None and even["rate"] <= EVEN_MAX,
        },
        **{
            name: {
                "triggered": gates[name]["half"],
                "target": CARRIER_MIN,
                "met": _held(gates[name]["half"], CARRIER_MIN),
            }
            for name in CARRIERS
        },
    }
    # The benchmark's even effect is read beside line 1 and is not one of its cells.
    drawn = [
        *(kept[reading][name]["met"] for reading in CANDIDATES for name in KEPT),
        *(cell["met"] for reading in CANDIDATES for cell in refused[reading].values()),
        *(levels[name]["met"] for name in NULLS),
        *(cell["met"] for cell in share.values()),
    ]
    return {
        "kept": kept,
        "refused": refused,
        "level": {name: levels[name] for name in NULLS},
        "share": share,
        "held": sum(drawn),
        "drawn": len(drawn),
    }


def compose(records: Path, design: Mapping[str, Any], spec: rule.Spec) -> dict[str, Any]:
    """Compose the records into the result, with the instrument's two checks.

    Raises
    ------
    ValueError
        If the records are incomplete or foreign (``study1_tree_power.read_table``), a block's
        null cell holds no AUC on a leading replicate (:func:`pool`), a row's stored gate verdict is not its
        effect sizes', or the benchmark null's Test A is off its level: its count of rejections
        at 0.05 has an exact two-sided binomial p under ``rule.LEVEL_CHECK_P`` against 0.05.
    """
    _, geometry, replicates, tree_aucs = rule.read_design(design, spec=spec)
    table, commit, peak = tree.read_table(
        records, rule.tasks(replicates, spec=spec), tree.design_digest(design)
    )
    # The table is in the packs' order, every tenth block of a cell in turn. A block's pool and
    # its null cell's own readings go by replicate.
    rows = {name: sorted(cell, key=lambda row: row["replicate"]) for name, cell in table.items()}
    readers = rule.rules(geometry)
    names = [name for name, _, _ in spec.cells]
    pools = {name: pool(name, rows, tree_aucs) for name in names}
    gates = {name: gate_shares(rows[name]) for name in names}

    def summary(name: str, reading: str, gate: str) -> dict[str, Any]:
        return tree.cell_summary(
            [regate(row, gate) for row in rows[name]],
            pools[name],
            null_cell=POOLS.get(name) == name,
            robust=readers[reading],
        )

    test_d = {
        reading: {name: summary(name, reading, "registered") for name in names}
        for reading in readers
    }
    check = test_d[spec.primary][names[0]]["test_a"]["rejects_at_alpha"]
    check_p = float(binomtest(check["count"], check["n"], rule.ALPHA).pvalue)
    if check_p < rule.LEVEL_CHECK_P:
        raise ValueError(
            f"the benchmark null's Test A rejects {check['count']} of {check['n']} at "
            f"{rule.ALPHA}: binomial p = {check_p:.2g}"
        )
    levels = {name: level(rows[name]) for name in NULLS}
    read = lines(test_d, gates, levels)
    return {
        "commit": commit,
        "design_sha256": tree.design_digest(design),
        "seed": design["seed"],
        "replicates": replicates,
        "peak_rss_gb": peak,
        "null_auc_counts": {name: len(aucs) for name, aucs in pools.items()},
        "null_level_binomial_p": check_p,
        "headline": f"{read['held']} of the {read['drawn']} lines held",
        "criteria": {"confirmed": read["held"] == read["drawn"]},
        "lines": read,
        "test_d": test_d,
        "gate": gates,
        "outcomes": {
            gate: {
                reading: {
                    name: {
                        key: cell[key]
                        for key in (
                            "positive",
                            "verdicts",
                            "outcomes_enriched",
                            "outcomes_not_enriched",
                        )
                    }
                    for name in names
                    for cell in (summary(name, reading, gate),)
                }
                for reading in CANDIDATES
            }
            for gate in GATES
            if gate != "registered"
        },
    }


def _composed_here(cells: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Refuse the first run's reading: this run has four lines and composes them itself."""
    raise TypeError("this run is composed by study1_tree_stress.compose")


#: This file's run, as the first confirmation run's steps read it.
SPEC: Final[rule.Spec] = rule.Spec(
    driver=Path(__file__).stem,
    seed=SEED,
    cells=CELLS,
    replicates=REPLICATES,
    parts=PARTS,
    primary=CANDIDATES[0],
    criteria=_composed_here,
    declared={
        "worlds": {name: dict(world) for name, world in WORLDS.items()},
        "pools": dict(POOLS),
        "candidates": list(CANDIDATES),
        "gates": list(GATES),
        "lines": {
            "kept": list(KEPT),
            "refused": list(REFUSED),
            "nulls": list(NULLS),
            "carriers": list(CARRIERS),
            "even": EVEN,
            "kept_target": KEPT_TARGET,
            "fragile_target": FRAGILE_TARGET,
            "level_tail": LEVEL_TAIL,
            "share_cut": SHARE_CUT,
            "even_max": EVEN_MAX,
            "carrier_min": CARRIER_MIN,
        },
        "edges": {shape: list(tree.EDGES[shape]) for _, shape, _ in CELLS if shape in tree.EDGES},
    },
    worlds=WORLDS,
    composer=compose,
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
