r"""§6.8.6's rule of a third on the two arms it had not been read on.

**Why.** Since amendment 2026-11-19 (second entry) the gate triggers when the removal of an
admissible subset leaves less than a third of the effect. That amendment left two things
unmeasured, and the owner asked for both on 2026-11-19:

- **an effect carried by the worst-integrity windows.** ``docs/phase6_diagnostics.md`` 2026-10-30
  read it against the floor, the rule's line then, and its rows were not kept;
- **the gate-validation's two arms,** which have been run under neither reading at the registered
  size: a uniform effect at 2ρ_w, and a 0.1-SD shift on one egg.

**Part S, the sliver.** ``scripts/study1_genuineness_sliver.py`` is run again as it stands, on the
seeds it records: ``windows``, 200 replicates of ten arms, and ``eggs``, 20 replicates of six. Its
rows hold effect sizes, so both readings are taken from them here. :data:`RECORDED` holds the
2026-10-30 entry's counts against the floor. If the rows drawn again give those counts they are the
rows that entry read; if not, the simulator has moved since and they are a new draw of the same
design, and the entry says which.

**Part V, the validation's arms.** Production ``validation_replicate`` at the registered plan: 450
events against 4,500 baselines, thirty eggs, the whole roster left out, 200 replicates an arm. The
floor and c are the provisional ones of the 2026-08-24 §9 run, as the 2026-10-30 run read them.
The seed is this measurement's own, fixed here before any replicate. **This is not §10's
verdict.** That is written by ``scripts/study1_genuineness_validation.py`` from §9's event-set
verdict, on the control's own streams under the project's seed. No event-set verdict exists
before §9, and those streams are not drawn here.
Its §5.1 feature is pinned to iisignature, the form this measurement was made in (s1-measure-pins).

**Readings.** Each row is read two ways:

- ``third``: §6.8.6's rule. In part V it is production's verdict and production's
  ``carrier_triggered``. In part S it is the stored effect sizes: a removal that leaves under a
  third of the full effect.
- ``floor``: the rule's line until the amendment, a removal that leaves the effect under the floor
  (``study1_tree_power.floor_reading`` in part V). Reported beside the other and held to no line.

Both are read where the gate applies, on a replicate whose full effect is at or above the floor.

**Lines, fixed here before any replicate.** Eleven, each on the ``third`` reading.

1. *The validation's own rule* (§6.8.6, Appendix A), two lines. The uniform arm survives in at
   least 190 of 200 replicates, a replicate under the floor counting against it. The carrier arm
   holds in at least 190 of 200: the gate triggers on the carrier egg and no other egg's removal
   leaves under a third.
2. *An even effect is not read as carried,* four lines. In each of the sliver run's uniform arms
   (ρ\*, ρ_w, 1.5ρ_w, 2ρ_w) the removal of the sliver's fifteen windows or of the worst year
   leaves under a third in at most 0.05 of the replicates at or above the floor. An integrity
   sliver is independent of a uniform effect, so there it is fifteen windows drawn at random.
3. *An effect carried by the sliver is caught,* five lines. In each sliver arm, with every
   carrying window flagged, the sliver's removal leaves under a third in at least 0.90 of the
   replicates at or above the floor.

The bars of 0.05 and 0.90 are those of the run that confirmed the rule
(``scripts/study1_gate_share.py``). A line is read on the measured share. An arm with no replicate
at or above the floor cannot be read, and its line is not held.

Reported and held to no line: every count under the floor reading; the sliver arms where the
metrics catch eight of the fifteen carrying windows (what is left is about (7/15)², 0.22 of the
effect, inside the range the cut was read from); the leverage readings, which cannot trigger; the
null arm; and the egg rows, twenty replicates an arm.

**Limits.** Those of the two runners. The sliver either tags the carrying windows exactly, or
half of them, or is independent of the effect; a real metric sits between. Years in part S are
fifteen equal random groups, as recorded, and sixteen in part V. Baselines are not re-matched for
a leave-out. One egg count, thirty. The provisional floor.

Usage::

    python scripts/study1_genuineness_sliver.py windows --out W.jsonl --replicates 200 --workers 24
    python scripts/study1_genuineness_sliver.py eggs --out E.jsonl --replicates 20 --workers 10
    python scripts/study1_gate_third_arms.py validation --out V.jsonl --workers 36
    python scripts/study1_gate_third_arms.py read --windows W.jsonl --eggs E.jsonl \
        --validation V.jsonl --out arms.json

References
----------
- ``docs/pre_registration.md`` §6.8.6, §9.2, §10, Appendix A.
- ``docs/amendments.md`` 2026-11-19, second entry (the rule, and what it left unmeasured) and
  2026-10-30, seventh entry (the sliver, and the validation's pass rule).
- ``docs/phase6_diagnostics.md`` 2026-10-30 (the arms read against the floor) and 2026-11-19,
  first and third entries (the rule confirmed, and the range of cuts).
- ``docs/phase6_diagnostics.md`` 2026-11-19, fourth entry (this measurement's result).
- ``scripts/study1_genuineness_sliver.py`` (part S's rows), ``scripts/study1_tree_power.py`` (the
  floor reading) and ``gcpsig.controls.runners.genuineness_validation`` (part V's replicate).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

from gcpsig.controls.genuineness import ATTENUATION_CUT, GateVerdict, SubsetFamily
from gcpsig.controls.genuineness_control import CARRIER_EGG, carrier_triggered, egg_name
from gcpsig.controls.runners.genuineness_validation import (
    VALIDATION_STREAMS,
    ValidationPlan,
    validation_replicate,
)
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_genuineness_sliver as sliver
import study1_tree_power as tree

Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026111901
#: Part V's size and its line, the validation's registered read when this measurement fixed them on
#: 2026-11-19: 200 replicates an arm, each holding in at least 190. They are this record's own.
#: The validation counts in two stages since amendment 2026-11-30 (third entry), which reads the
#: same 200 at its first stage and passes at 197; they were imported from the runner until then.
VALIDATION_REPLICATES: Final[int] = 200
PASS_COUNT: Final[int] = 190
#: §9.2's provisional threshold and c, as the 2026-10-30 run read them.
FLOOR: Final[float] = sliver.FLOOR
C_PHI: Final[float] = sliver.C_PHI
#: The registered plan, at the provisional floor and c and under this measurement's seed, in the
#: feature form the 2026-11-19 run computed in: iisignature, which the plan's default no longer is
#: since amendment 2026-12-10 (sixth entry).
PLAN: Final[ValidationPlan] = ValidationPlan(
    es_floor=FLOOR, c_phi=C_PHI, seed=SEED, feature_form=FEATURE_FORM_IISIGNATURE
)

READINGS: Final[tuple[str, ...]] = ("third", "floor")
EVEN_MAX: Final[float] = 0.05
CARRIER_MIN: Final[float] = 0.90
#: The sliver run's arms the lines are drawn on, and its size as recorded.
UNIFORM_ARMS: Final[tuple[str, ...]] = tuple(
    name for name, uniform, rho in sliver.WINDOW_ARMS if uniform and rho > 0.0
)
SLIVER_ARMS: Final[tuple[str, ...]] = tuple(
    name for name, uniform, _ in sliver.WINDOW_ARMS if not uniform
)
WINDOW_REPLICATES: Final[int] = 200
EGG_REPLICATES: Final[int] = 20
EGG_ARMS: Final[tuple[str, ...]] = (
    "uniform_2_rho_w",
    *(f"carrier_{delta}" for delta in sliver.CARRIER_DELTAS),
)
#: The window subsets a row holds an effect size without.
WINDOW_KEYS: Final[tuple[str, ...]] = (
    "sliver",
    "half",
    "worst_year",
    "leverage_15",
    "leverage_45",
    "global_decile",
)

#: ``docs/phase6_diagnostics.md`` 2026-10-30, its three tables: per arm the replicates at or above
#: the floor, and among them the count each removal leaves under the floor.
RECORDED: Final[Mapping[str, Mapping[str, Mapping[str, int]]]] = {
    "windows": {
        "null": {"cleared": 1},
        "uniform_rho_star": {
            "cleared": 92,
            "sliver": 8,
            "worst_year": 38,
            "leverage_15": 78,
            "leverage_45": 92,
            "global_decile": 92,
        },
        "uniform_rho_w": {
            "cleared": 163,
            "sliver": 5,
            "worst_year": 28,
            "leverage_15": 83,
            "leverage_45": 153,
            "global_decile": 162,
        },
        "uniform_1.5_rho_w": {
            "cleared": 200,
            "sliver": 0,
            "worst_year": 0,
            "leverage_15": 0,
            "leverage_45": 37,
            "global_decile": 126,
        },
        "uniform_2_rho_w": {
            "cleared": 200,
            "sliver": 0,
            "worst_year": 0,
            "leverage_15": 0,
            "leverage_45": 0,
            "global_decile": 3,
        },
        "sliver_30_rho_w": {"cleared": 187, "sliver": 186, "half": 162},
        "sliver_60_rho_w": {"cleared": 200, "sliver": 198, "half": 17},
        "sliver_120_rho_w": {"cleared": 200, "sliver": 199, "half": 0},
        "sliver_0.2": {"cleared": 200, "sliver": 199, "half": 0},
        "sliver_0.6": {"cleared": 200, "sliver": 200, "half": 0},
    },
    "eggs": {
        "uniform_2_rho_w": {"cleared": 20, "min_other": 0},
        "carrier_0.02": {"cleared": 6, "carrier": 6, "min_other": 0},
        "carrier_0.05": {"cleared": 20, "carrier": 20, "min_other": 1},
        "carrier_0.1": {"cleared": 20, "carrier": 20, "min_other": 0},
        "carrier_0.2": {"cleared": 20, "carrier": 20, "min_other": 0},
        "carrier_0.5": {"cleared": 20, "carrier": 20, "min_other": 0},
    },
}


# --- part V: the validation's replicates -----------------------------------------------------


def validation_rows(replicate: int, *, plan: ValidationPlan | None = None) -> list[dict[str, Any]]:
    """Return one replicate of each arm, read by the rule and against the floor.

    The replicate is production's, drawn from the plan's seed and the arm's own stream;
    :data:`PLAN` unless another is given. A row holds production's verdict and
    ``carrier_triggered``, the floor reading of the same report, and the effect sizes both are
    read from.
    """
    plan = PLAN if plan is None else plan
    carrier = egg_name(CARRIER_EGG)
    rows = []
    for arm in VALIDATION_STREAMS:
        clock = time.process_time()
        report = validation_replicate(plan, arm, replicate)
        floor_verdict, floor_trigger = tree.floor_reading(report)
        eggs = {s.name: s.es_without for s in report.subsets if s.family is SubsetFamily.SINGLE_EGG}
        lowest: dict[str, float] = {}
        for subset in report.subsets:
            if subset.is_admissible(share_cap=report.share_cap):
                key = subset.family.value
                lowest[key] = min(lowest.get(key, float("inf")), subset.es_without)
        trigger = report.triggering_subset
        rows.append(
            {
                "arm": arm,
                "r": replicate,
                "es_full": report.es_full,
                "es_floor": report.es_floor,
                "verdict": report.verdict.value,
                "trigger": None if trigger is None else trigger.name,
                "carrier_held": carrier_triggered(report),
                "floor_verdict": floor_verdict.value,
                "floor_trigger": None if floor_trigger is None else floor_trigger.name,
                "carrier_es": eggs[carrier],
                "min_other_egg": min(v for name, v in eggs.items() if name != carrier),
                "lowest_admissible": lowest,
                "robustness": {str(share): v.value for share, v in report.robustness.items()},
                "cpu_s": time.process_time() - clock,
            }
        )
    return rows


# --- the reading ------------------------------------------------------------------------------


def under(reading: str, left: float, *, full: float, floor: float) -> bool:
    """Whether a removal that leaves ``left`` of an effect ``full`` triggers under ``reading``.

    Raises
    ------
    ValueError
        If the reading is not one of :data:`READINGS`.
    """
    if reading == "third":
        return left < ATTENUATION_CUT * full
    if reading == "floor":
        return left < floor
    raise ValueError(f"unknown reading {reading!r}")


def _complete(rows: Sequence[Row], arms: Sequence[str], replicates: int, what: str) -> None:
    """Refuse a set of rows that is not each arm's replicates 0 to n − 1, once each."""
    for arm in arms:
        have = sorted(row["r"] for row in rows if row["arm"] == arm)
        if have != list(range(replicates)):
            raise ValueError(
                f"{what}: {arm} holds {len(have)} rows, not replicates 0..{replicates - 1}"
            )
    stray = sorted({row["arm"] for row in rows} - set(arms))
    if stray:
        raise ValueError(f"{what}: rows of arms this run does not draw: {stray}")


def subset_counts(
    rows: Sequence[Row], keys: Sequence[str], *, floor: float = FLOOR
) -> dict[str, dict[str, Any]]:
    """Return, per arm, the replicates at or above the floor and each removal's counts.

    A count is of those replicates in which the removal is under a reading's line, one count a
    reading. A key a row holds no value for is left out of its arm. ``gate`` counts the
    replicates in which either removal that can trigger, the sliver or the worst year, is under
    the line.
    """
    out: dict[str, dict[str, Any]] = {}
    for arm in dict.fromkeys(row["arm"] for row in rows):
        mine = [row for row in rows if row["arm"] == arm]
        cleared = [row for row in mine if row["full"] >= floor]
        cell: dict[str, Any] = {
            "n": len(mine),
            "cleared": len(cleared),
            "negative": sum(row["full"] < 0.0 for row in mine),
        }
        for key in keys:
            if any(row.get(key) is None for row in mine):
                continue
            cell[key] = {
                reading: sum(
                    under(reading, row[key], full=row["full"], floor=floor) for row in cleared
                )
                for reading in READINGS
            }
        if "sliver" in cell and "worst_year" in cell:
            cell["gate"] = {
                reading: sum(
                    any(
                        under(reading, row[key], full=row["full"], floor=floor)
                        for key in ("sliver", "worst_year")
                    )
                    for row in cleared
                )
                for reading in READINGS
            }
        out[arm] = cell
    return out


def recorded_differences(
    counts: Mapping[str, Mapping[str, Any]], recorded: Mapping[str, Mapping[str, int]]
) -> list[str]:
    """Return where the counts against the floor differ from the recorded ones, if anywhere."""
    differences = []
    for arm, expected in recorded.items():
        cell = counts.get(arm, {})
        for key, value in expected.items():
            have = cell.get(key)
            have = have["floor"] if isinstance(have, dict) else have
            if have != value:
                differences.append(f"{arm} {key}: {have} against the recorded {value}")
    return differences


def validation_counts(rows: Sequence[Row]) -> dict[str, dict[str, Any]]:
    """Return each arm's verdicts and carrier holds under both readings.

    Raises
    ------
    ValueError
        If a row's stored verdict or carrier reading is not the one its effect sizes give.
    """
    carrier = egg_name(CARRIER_EGG)
    out: dict[str, dict[str, Any]] = {}
    for arm in VALIDATION_STREAMS:
        mine = [row for row in rows if row["arm"] == arm]
        cell: dict[str, Any] = {"n": len(mine)}
        for reading, verdict_key, trigger_key in (
            ("third", "verdict", "trigger"),
            ("floor", "floor_verdict", "floor_trigger"),
        ):
            held = 0
            for row in mine:
                admissible = list(row["lowest_admissible"].values())
                full, floor = row["es_full"], row["es_floor"]
                if full < floor or not admissible:
                    expected = GateVerdict.NOT_APPLICABLE
                elif under(reading, min(admissible), full=full, floor=floor):
                    expected = GateVerdict.TRIGGERED
                else:
                    expected = GateVerdict.SURVIVED
                if row[verdict_key] != expected.value:
                    raise ValueError(
                        f"{arm} {row['r']}: the stored {reading} verdict {row[verdict_key]!r} is "
                        f"not its effect sizes' {expected.value!r}"
                    )
                holds = row[trigger_key] == carrier and not under(
                    reading, row["min_other_egg"], full=full, floor=floor
                )
                if reading == "third" and holds is not row["carrier_held"]:
                    raise ValueError(
                        f"{arm} {row['r']}: carrier_held {row['carrier_held']!r} is not its "
                        f"effect sizes' {holds!r}"
                    )
                held += holds
            cell[reading] = {
                **{
                    verdict.value: sum(row[verdict_key] == verdict.value for row in mine)
                    for verdict in GateVerdict
                },
                "carrier_held": held,
            }
        out[arm] = cell
    return out


def lines(
    windows: Mapping[str, Mapping[str, Any]], validation: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Decide the eleven lines of the module docstring, each on the ``third`` reading."""
    survived = validation["uniform"]["third"][GateVerdict.SURVIVED.value]
    held = validation["carrier"]["third"]["carrier_held"]
    drawn: dict[str, Any] = {
        "validation": {
            "uniform": {
                "count": survived,
                "n": VALIDATION_REPLICATES,
                "met": survived >= PASS_COUNT,
            },
            "carrier": {"count": held, "n": VALIDATION_REPLICATES, "met": held >= PASS_COUNT},
        },
        "even": {},
        "carried": {},
    }
    for arm in UNIFORM_ARMS:
        count, n = windows[arm]["gate"]["third"], windows[arm]["cleared"]
        drawn["even"][arm] = {"count": count, "n": n, "met": n > 0 and count / n <= EVEN_MAX}
    for arm in SLIVER_ARMS:
        count, n = windows[arm]["sliver"]["third"], windows[arm]["cleared"]
        drawn["carried"][arm] = {"count": count, "n": n, "met": n > 0 and count / n >= CARRIER_MIN}
    met = [line["met"] for block in drawn.values() for line in block.values()]
    return {**drawn, "held": sum(met), "drawn": len(met)}


def compose(
    window_rows: Sequence[Row], egg_rows: Sequence[Row], validation: Sequence[Row]
) -> dict[str, Any]:
    """Read the three sets of rows and decide the lines.

    Raises
    ------
    ValueError
        If a set is not its arms' replicates, once each, or a validation row's stored reading is
        not its effect sizes'.
    """
    _complete(
        window_rows, [name for name, _, _ in sliver.WINDOW_ARMS], WINDOW_REPLICATES, "windows"
    )
    _complete(egg_rows, EGG_ARMS, EGG_REPLICATES, "eggs")
    _complete(validation, list(VALIDATION_STREAMS), VALIDATION_REPLICATES, "validation")
    windows = subset_counts(window_rows, WINDOW_KEYS)
    eggs = subset_counts(egg_rows, ("carrier", "min_other"))
    read = validation_counts(validation)
    differences = recorded_differences(windows, RECORDED["windows"]) + recorded_differences(
        eggs, RECORDED["eggs"]
    )
    return {
        "seed": SEED,
        "floor": FLOOR,
        "c_phi": C_PHI,
        "plan": {**asdict(PLAN), "streams": dict(VALIDATION_STREAMS)},
        "pass_count": PASS_COUNT,
        "cut": ATTENUATION_CUT,
        "windows": windows,
        "eggs": eggs,
        "validation": read,
        "lines": lines(windows, read),
        "recorded_2026_10_30": {"reproduced": not differences, "differences": differences},
    }


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def main() -> int:
    """Draw part V's rows, or read the three sets."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    run = steps.add_parser("validation")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--replicates", type=int, default=VALIDATION_REPLICATES)
    run.add_argument("--workers", type=int, default=1)
    read = steps.add_parser("read")
    read.add_argument("--windows", type=Path, required=True)
    read.add_argument("--eggs", type=Path, required=True)
    read.add_argument("--validation", type=Path, required=True)
    read.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.step == "validation":
        sliver._run(validation_rows, args.out, args.replicates, args.workers)
        return 0
    if args.out.exists():
        sys.exit(f"refused before reading: {args.out} already exists")
    try:
        doc = compose(_rows(args.windows), _rows(args.eggs), _rows(args.validation))
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    args.out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    drawn = doc["lines"]
    again = "the recorded rows" if doc["recorded_2026_10_30"]["reproduced"] else "a new draw"
    print(f"{drawn['held']} of the {drawn['drawn']} lines held; part S is {again} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
