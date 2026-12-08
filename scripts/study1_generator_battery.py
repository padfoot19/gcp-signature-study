r"""Run §6.8 item 3's generators (i), (iii) and (iv) through the set-level battery; write their verdicts.

Why this exists
---------------
The K4 build (``docs/preregistration_design_notes.md`` 2026-09-24; amendment 2026-09-27, third
entry). §6.8 item 3 requires power monotone in each generator's magnitude, and that the sweep
confirm Phase 5 separates (ii) from (iii). For (iii) variance inflation and (iv) shared volatility,
the owner's reading is verdict-level power through the full battery at the §6.8.7 set geometry: the
instrument of the §6.8(v) set-scale control. Generator (i), the network mean shift, runs through
the same battery since 2026-12-05, on a grid that is built and not registered
(:func:`~gcpsig.controls.runners.event_set_calibration.generator_i_grid`; design notes 2026-12-05,
third entry): until then (i)'s monotone requirement had no set-level curve to read.

What it runs
------------
:func:`gcpsig.controls.runners.event_set_calibration.run_generator_battery` at its registered
defaults, once per generator, and :func:`write_generator_battery_verdict` for each. The defaults are
M = 467 events (the main set Test A reads, since 2026-12-08, item 20 (a); 465 from 2026-11-30, and
450 before), 10:1 baselines, N = 30, T = 900 s, τ_s = 3, depth 5 and B = 10,000, on each
generator's grid at its replicate floor
(900 for (iii), 800 for (i) and (iv)). (iii) also runs its generator-(ii) Phase-5 positive control
at ρ_w (amendment 2026-09-28, fourth entry).
``--c-phi`` is the §9.1-selected c; the lock-in gate refuses any other. Nothing here reads real
GCP data.

Provenance
----------
The commit each verdict records is the imported code's, taken when the process starts, and the
run is refused if that tree is dirty or unknown, if this script sits in another repository, or if
the commit or tree moves before a verdict is written. It resolved the commit at write time, after
a multi-hour run, so a commit landing mid-run was stamped on results the old code computed, with
no dirty check at all (review, chunk 4, I7).

Timing (the lead, 2026-09-24): the runs go to Atlas after ``controls/runners/`` chunk 4's fixes,
batched with any §9 re-runs that chunk requires. The lock-in runs, one generator per job, are
``scripts/hpc/lockin/study1_generator_battery.pbs``, pinned at the registration commit R.

Usage::

    python scripts/study1_generator_battery.py --out DIR --c-phi 0.5 --workers 12 [--only i]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    driver_repository_mismatch,
    source_state,
)
from gcpsig.controls.runners.event_set_calibration import (
    run_generator_battery,
    write_generator_battery_verdict,
)

_REPO = Path(__file__).resolve().parents[1]
#: This driver stamps what it writes, so an edit to it is dirt too (review, chunk 4, S6).
_DRIVER = (Path(__file__),)
#: The generators the driver runs, in order, when ``--only`` is not given.
GENERATORS: tuple[str, ...] = ("i", "iii", "iv")


def verdict_path(out: Path, generator: str) -> Path:
    """Return the file a generator's verdict is written to, which the refusal before a run reads.

    The path was spelled at both sites, so renaming the written one left the refusal looking for a
    file never written (the ``scripts/`` round, chunk 3, lens 5, R2).
    """
    return out / f"generator_{generator}.json"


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


def main() -> int:
    """Run the requested generators and write one verdict file each."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--c-phi", type=float, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--only", choices=GENERATORS, default=None)
    args = parser.parse_args()
    start = _start_state()
    args.out.mkdir(parents=True, exist_ok=True)
    generators = GENERATORS if args.only is None else (args.only,)
    # Checked before any battery runs: the writer refused an existing verdict only after its
    # battery had run, so a resubmission after a walltime kill during (iv) re-ran (iii) in full,
    # raised, and never reached (iv) (review, chunk 4, linear LB6).
    existing = [
        str(verdict_path(args.out, g)) for g in generators if verdict_path(args.out, g).exists()
    ]
    if existing:
        sys.exit(
            f"refused before any run: {existing} already written; move them aside, or pass "
            "--only for the generators still to run"
        )
    for generator in generators:
        t0 = time.perf_counter()
        result = run_generator_battery(
            generator=generator,  # type: ignore[arg-type]
            c_phi=args.c_phi,
            n_workers=args.workers,
        )
        now = source_state(also=_DRIVER)
        if now != start:
            sys.exit(
                f"refused: HEAD or src/ moved while generator ({generator}) ran ({start} -> {now}); "
                "the verdict would not name the code that ran"
            )
        path = verdict_path(args.out, generator)
        write_generator_battery_verdict(result, path, git_commit=start[0])
        print(
            f"generator ({generator}): {time.perf_counter() - t0:.0f} s -> {path} at {start[0]}; "
            f"informative={result.harness_informative} test_a_monotonic={result.test_a_monotonic} "
            f"phase5_monotonic={result.phase5_monotonic} phase5_max={result.phase5_max_power:.4f} "
            f"separation={result.separation_passed} phase5_live={result.phase5_live}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
