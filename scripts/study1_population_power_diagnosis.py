r"""§6.9.2's power on the period rule's windows, diagnosed: its slope's mean and spread, per reading.

The period battery's stage one read §6.9.2 consistent in 0.768 of replicates at its sizing on the
sign-keeping half's floor, against 0.886 on the central window (``docs/alternatives_diagnostics.md``
2026-11-28). The owner's decision of 2026-11-28: diagnose it before reading it, with a small run
charged to the personal allocation.

**The hypothesis.** The period injection, sized to the network floor, is 7.2 times smaller than
the central one (2.67e-4 against 1.92e-3). §6.9.2's slope tracks the injection, so its signal falls
7.2 times, while its noise, each unit's Δ over many tiles, falls by less. The test's signal-to-noise
therefore falls.

**What is run.** The period battery's population cell for replicates 0 to 39, rebuilt as its main
run built them: the same seeds, tiles, shadows and reader
(``scripts/study1_period_battery_calibration.py``'s ``run_shared`` for that cell). For each,
§6.9.2's production test (``run_population_density_test``) is read, and its slope, interval,
verdict and units recorded. Each replicate's verdict must equal its stage-one record, so the
rebuild is checked against the run it reproduces. The central reading is read from the central
calibration's 500 records at ``main_thinned``, which kept the slope
(``results/study1_battery_calibration_2026-11-20/vanda/full/``).

**The reading, fixed before any replicate.** For each reading, the slope's mean E and SD across
replicates, with their standard errors, and z = E / SD. Then:
- the signal ratio E_central / E_period, against the magnitude ratio of 7.2;
- the noise ratio SD_central / SD_period.

The hypothesis holds if the signal ratio is the magnitude ratio within its error, and the noise
ratio is smaller than it by enough that z_period / z_central accounts for the two powers. Reported,
with no line.

Usage::

    plan     --battery-plan plan.json --sized sized.json --out diagnosis.json
    count    --plan diagnosis.json
    task     --plan diagnosis.json --index k --out records/
    compose  --plan diagnosis.json --records records/ --stage-one stage_one_records/
             --central central_records/ --out diagnosis_result.json

References
----------
- ``docs/alternatives_diagnostics.md`` 2026-11-27 (the sizing) and 2026-11-28 (stage one).
- ``docs/pre_registration.md`` §6.9.2, §9.4.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_period_battery_calibration as pbat

import gcpsig.alternatives.population_density as pd_
from gcpsig.alternatives import period_battery as pb
from gcpsig.controls.phase4_control_run import run_provenance, start_state
from gcpsig.controls.phase4_scan_run import write_exclusive

REPLICATES: Final[int] = 40
CELL: Final[str] = "population"
#: The central calibration's sizing of the population cell at ``main_thinned`` (2026-11-20).
CENTRAL_MAGNITUDE: Final[float] = 1.92e-3


def population_cell() -> Any:
    """Return the period battery's population power cell."""
    return next(c for c in pbat.POWER_CELLS if c.name == CELL)


def population_replicate(
    geometry: Any, magnitudes: Mapping[str, float], replicate: int
) -> dict[str, Any]:
    """Rebuild the main run's population cell for ``replicate`` and read §6.9.2 on it."""
    read = pbat._reader(geometry, battery=True)
    cell, null = population_cell(), cal.Cell("null")
    magnitude = pbat.magnitude_of(cell, magnitudes)
    acc = pb.PeriodAccumulator(site_of=geometry.geometry.site_of())
    for k, (spec, n) in enumerate(zip(geometry.events, geometry.tiles, strict=True)):
        x100 = pbat._x100(geometry, spec)
        shadows = [
            [
                read(
                    pbat.tile_window(
                        spec,
                        null,
                        0.0,
                        x100,
                        pbat._seed(pbat.SHADOW_SLOT, replicate, k, i, j),
                    )
                )
                for j in range(1, 6)
            ]
            for i in range(n)
        ]
        events = [
            read(
                pbat.tile_window(
                    spec,
                    cell,
                    magnitude,
                    x100,
                    pbat._seed(pbat.slot(cell), replicate, k, i, 0),
                )
            )
            for i in range(n)
        ]
        acc.add_block(spec.event_id, [[events[i], *shadows[i]] for i in range(n)])
    effects, unsited = acc.site_effects()
    result = pd_.run_population_density_test(effects, geometry.geometry.log_population)
    slope = result.slope
    return {
        "replicate": replicate,
        "verdict": result.verdict,
        "beta": None if slope is None else slope.beta,
        "interval": None if slope is None else list(slope.interval),
        "units": len(result.contributing_eggs),
        "unsited": sum(unsited.values()),
        "magnitude": magnitude,
    }


def design_record(battery_plan: Mapping[str, Any], sized: Mapping[str, Any]) -> dict[str, Any]:
    """Return what every record is computed under."""
    return {
        "replicates": REPLICATES,
        "cell": CELL,
        "battery_plan_sha256": hashlib.sha256(
            json.dumps(battery_plan, sort_keys=True).encode()
        ).hexdigest(),
        "sized_sha256": hashlib.sha256(json.dumps(sized, sort_keys=True).encode()).hexdigest(),
        "battery_plan": battery_plan,
        "sized": sized,
    }


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def summary(betas: Sequence[float]) -> dict[str, float]:
    """Return the slope's mean and SD with their standard errors, and z = mean / SD."""
    n = len(betas)
    mean, sd = statistics.mean(betas), statistics.stdev(betas)
    return {
        "n": n,
        "mean": mean,
        "mean_se": sd / n**0.5,
        "sd": sd,
        "sd_se": sd / (2 * (n - 1)) ** 0.5,
        "z": mean / sd,
    }


def compose(
    period: Sequence[Mapping[str, Any]],
    stage_one: Mapping[int, str],
    central: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compose the period records, their stage-one check and the central records into the reading.

    Raises
    ------
    ValueError
        If a period replicate's verdict is not its stage-one record's: the rebuild is not the run.
    """
    mismatched = [r["replicate"] for r in period if stage_one.get(r["replicate"]) != r["verdict"]]
    if mismatched:
        raise ValueError(f"replicates {mismatched} do not reproduce their stage-one verdicts")
    p = summary([r["beta"] for r in period if r["beta"] is not None])
    c = summary([r["population_slope"] for r in central if r.get("population_slope") is not None])
    magnitude = float(period[0]["magnitude"])
    return {
        "period": p | {"power": sum(r["verdict"] == "consistent" for r in period) / len(period)},
        "central": c
        | {"power": sum(r["population_density"] == "consistent" for r in central) / len(central)},
        "magnitude_ratio": CENTRAL_MAGNITUDE / magnitude,
        "signal_ratio": c["mean"] / p["mean"],
        "noise_ratio": c["sd"] / p["sd"],
        "z_ratio": p["z"] / c["z"],
        "reproduced": len(period),
    }


def main() -> int:
    """Write the plan, count its tasks, run one, or compose."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--battery-plan", type=Path, required=True)
    plan.add_argument("--sized", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    comp = steps.add_parser("compose")
    comp.add_argument("--plan", type=Path, required=True)
    comp.add_argument("--records", type=Path, required=True)
    comp.add_argument("--stage-one", type=Path, required=True)
    comp.add_argument("--central", type=Path, required=True)
    comp.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        design = design_record(
            json.loads(args.battery_plan.read_text(encoding="utf-8")),
            json.loads(args.sized.read_text(encoding="utf-8")),
        )
        pbat.read_design(design["battery_plan"])
        write_exclusive(args.out, json.dumps(design).encode("utf-8"))
        print(f"{REPLICATES} replicates of the {CELL} cell -> {args.out}")
        return 0
    design = json.loads(args.plan.read_text(encoding="utf-8"))
    if args.step == "count":
        print(int(design["replicates"]))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        digest = design_digest(design)
        period = []
        for r in range(int(design["replicates"])):
            path = args.records / f"replicate_{r:03d}.json"
            if not path.exists():
                sys.exit(f"refused: replicate {r} has no record")
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc["design_sha256"] != digest:
                sys.exit(f"refused: replicate {r} ran under another design")
            period.append(doc["row"])
        stage_one = {}
        for path in sorted(args.stage_one.glob("shared_*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            stage_one[int(doc["task"]["replicate"])] = doc["cells"][CELL]["population_density"]
        central = []
        for path in sorted(args.central.glob("main_thinned__population__*.json")):
            central.extend(json.loads(path.read_text(encoding="utf-8")))
        try:
            out = compose(period, stage_one, central)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(out, indent=2).encode("utf-8"))
        print(json.dumps(out, indent=1))
        return 0
    if not 0 <= args.index < int(design["replicates"]):
        sys.exit(f"refused: --index {args.index} is outside the plan")
    path = args.out / f"replicate_{args.index:03d}.json"
    if path.exists():
        print(f"replicate {args.index} is already recorded; skipped")
        return 0
    try:
        heads = {start_state(Path(__file__)), start_state(Path(pbat.__file__))}
        if len(heads) != 1:
            raise RuntimeError(f"the drivers name commits {sorted(heads)}")
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    geometry = pbat.read_design(design["battery_plan"])
    magnitudes = pbat.sized_magnitudes(design["sized"])
    started, clock = datetime.now(UTC), time.perf_counter()
    row = population_replicate(geometry, magnitudes, args.index)
    doc = {
        "design_sha256": design_digest(design),
        "row": row,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=heads.pop()
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"replicate {args.index}: {row['verdict']} beta {row['beta']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
