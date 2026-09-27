r"""Run §6.8 item 3's generators (iii) and (iv) through the set-level battery, and write their verdicts.

Why this exists
---------------
The K4 build (``docs/preregistration_design_notes.md`` 2026-09-24; amendment 2026-09-27, third
entry). §6.8 item 3 requires power monotone in each generator's magnitude, and that the sweep
confirm Phase 5 separates (ii) from (iii). For (iii) variance inflation and (iv) shared volatility,
the owner's reading is verdict-level power through the full battery at the §6.8.7 set geometry: the
instrument of the §6.8(v) set-scale control.

What it runs
------------
:func:`gcpsig.controls.runners.event_set_calibration.run_generator_battery` at its registered
defaults, once per generator, and :func:`write_generator_battery_verdict` for each. The defaults are
M = 450 events, 10:1 baselines, N = 30, T = 900 s, τ_s = 3, depth 5 and B = 10,000, on each
generator's registered grid at its replicate floor (900 for (iii), 800 for (iv)).
``--c-phi`` is the §9.1-selected c; the lock-in gate refuses any other. Nothing here reads real
GCP data.

Timing (the lead, 2026-09-24): the runs go to Atlas after ``controls/runners/`` chunk 4's fixes,
batched with any §9 re-runs that chunk requires.

Usage::

    python scripts/study1_generator_battery.py --out DIR --c-phi 0.5 --workers 12 [--only iii]
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from gcpsig.controls.runners.event_set_calibration import (
    run_generator_battery,
    write_generator_battery_verdict,
)


def main() -> int:
    """Run the requested generators and write one verdict file each."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--c-phi", type=float, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--only", choices=("iii", "iv"), default=None)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    generators = ("iii", "iv") if args.only is None else (args.only,)
    for generator in generators:
        t0 = time.perf_counter()
        result = run_generator_battery(
            generator=generator,  # type: ignore[arg-type]
            c_phi=args.c_phi,
            n_workers=args.workers,
        )
        path = args.out / f"generator_{generator}.json"
        write_generator_battery_verdict(result, path)
        print(
            f"generator ({generator}): {time.perf_counter() - t0:.0f} s -> {path}; "
            f"informative={result.harness_informative} test_a_monotonic={result.test_a_monotonic} "
            f"phase5_monotonic={result.phase5_monotonic} phase5_max={result.phase5_max_power:.4f} "
            f"separation={result.separation_passed}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
