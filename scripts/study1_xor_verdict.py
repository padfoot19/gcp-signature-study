r"""Run the §6.8.4 XOR-ablation verdict at its registered values, and write it.

Why this exists
---------------
§6.8 item 4 registers §6.8.4's geometry, α and pass rule (amendment 2026-09-26, fifth and seventh
entries) and, since amendment 2026-10-01, its two substrate magnitudes. The lock-in gate reads one
§6.8.4 verdict at those values and at the project seed, and a failure demotes Outcomes 1, 4, 6 and
12 (§10). The runner had a verdict writer and no caller.

What it runs
------------
:func:`gcpsig.controls.runners.xor_ablation.run_xor_ablation` at its registered defaults — N = 30
eggs per window, 20 + 20 windows, T = 900 s, L = 5, τ_s = 3 s, B = 10,000, n = 400 per substrate,
α = 0.05 per level unadjusted, the 0.80 pass rule, the bias offset 2.323×10⁻⁴ and the AR coefficient
7.433×10⁻² — on ``RNG_SEED``, then :func:`write_xor_ablation_verdict`. ``--c-phi`` must be on the
§9.1 grid (``LOCKED_PHI_C_GRID``) and is passed through: §6.8.4 names no c, and at a power-of-two c
on that grid the verdict's rates and pass are bit-exact across c, though the c it echoes is not
(amendment 2026-09-27, second entry; lens 8, L5). Far from it a level under- or overflows: at
c = 2⁻³⁰⁰ levels ≥ 2 underflow to zero and the verdict fails, so a c off the grid is refused
before anything runs (amendment 2026-10-22, third entry). Nothing here reads real GCP data.

Provenance
----------
As ``scripts/study1_generator_battery.py``: the verdict records the imported code's commit, taken
when the process starts. The run is refused if that tree or this script is dirty or unknown, if this
script sits in another repository, or if the verdict file already exists, all before anything runs;
and the write is refused if the commit or tree moved while it ran.

Usage::

    python scripts/study1_xor_verdict.py --out DIR --c-phi 0.5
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
from gcpsig.controls.runners.xor_ablation import run_xor_ablation, write_xor_ablation_verdict
from gcpsig.paths.signature import LOCKED_PHI_C_GRID

_REPO = Path(__file__).resolve().parents[1]
#: This driver stamps what it writes, so an edit to it is dirt too (review, chunk 4, S6).
_DRIVER = (Path(__file__),)
#: The file the verdict is written to, under ``--out``. The lock-in gate keys verdicts by their
#: control id, not their name.
VERDICT_NAME = "xor_ablation.json"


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
    """Run the §6.8.4 verdict and write it."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--c-phi", type=float, required=True)
    args = parser.parse_args()
    if args.c_phi not in LOCKED_PHI_C_GRID:
        sys.exit(f"refused: --c-phi {args.c_phi} is not on the §9.1 grid {LOCKED_PHI_C_GRID}")
    start = _start_state()
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / VERDICT_NAME
    if path.exists():
        sys.exit(f"refused before running: {path} already exists; move it aside to re-run")
    t0 = time.perf_counter()
    result = run_xor_ablation(c_phi=args.c_phi)
    now = source_state(also=_DRIVER)
    if now != start:
        sys.exit(
            f"refused: HEAD or src/ moved while the verdict ran ({start} -> {now}); it would not "
            "name the code that ran"
        )
    write_xor_ablation_verdict(result, path, git_commit=start[0])
    print(
        f"§6.8.4: {time.perf_counter() - t0:.0f} s -> {path} at {start[0]}; passed={result.passed} "
        f"(i) level 1 {result.marginal_bias_level_1_rejection_rate:.4f} "
        f"(ii) levels 2..L {result.temporal_correlation_higher_levels_rejection_rate:.4f} "
        f"(ii) level 1, reported {result.temporal_correlation_level_1_rejection_rate:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
