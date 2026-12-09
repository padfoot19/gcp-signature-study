"""§11's check-2 band at the compared count round 11 leaves: the 2026-11-10 model, re-run.

A dated pre-R measurement for the draft ``docs/drafts/amendments_r11_phase1.md`` (its entry for
``docs/phase1_diagnostics.md``). Synthetic only: it reads no GCP data, no registry and no archive
file, and imports nothing from the project. Runs in well under a minute.

Why this exists
---------------
The 2026-11-10 band model (``scripts/study1_phase1_reproduction_band.py``, part 3) sized check 2's
band of 0.05 on a like-for-like composite of about 475 events. Round 11 leaves out 29 more events
before registration (the 22 "Sig Avg" epoch events, the six whose Resolution is not their routed
block, and #250), so the compared count falls. On the pinned snapshots, counted from records
alone, the expected count is 445, and the floor the draft proposes is 95% of it, 423. This asks
whether the band still means what §11 says it means at those counts:

1. **A correct pipeline.** One that computes every compared event as GCP did differs from the
   published composite only by the published values' three-decimal rounding. How far can that
   move a like-for-like composite, and does it ever reach 0.05?
2. **What the band sees.** On n compared events, m of them given an unrelated Z (a wrong window,
   recipe or statistic), how often does the composite leave the band? The 2026-11-10 entry's
   part 3 at n = 475, re-run at 475, 445 and 423 on this script's own seed.
   Part 2 has a closed form under the model, ``erfc(0.05·√n / (2·√m))``, printed beside each
   simulated rate: the simulation checks the arithmetic, the closed form removes its noise.
3. **One event's unit move.** 1/√n, which the 2026-11-10 note says the band is "about".

The model, as in 2026-11-10: a wrong event's difference from its published value is the
difference of two independent unit-variance normals, N(0, 2). Under ΣZ/√n, the composition
check 1 identified on the published table, the composite moves by the sum of the differences over
√n, so the composite of the other events cancels and the count enters only through √n.

What it does not establish: the real per-event values are not normal draws; a wrong event's Z
need not be independent of the right one (round 11's epoch events have correlations 0.03 to 0.55
with it, which is why they were left out, not modelled); and nothing here models data that
reached the archive after GCP computed an event.

Seed
----
``numpy.random.default_rng(SEED)``, ``SEED = 2026120711``, fixed in this file before any
replicate. Parts 1 and 2 draw from one generator in the order below.

Usage::

    python docs/drafts/study1_phase1_band_r11.py

References
----------
- ``docs/phase1_diagnostics.md`` 2026-11-10, and its script
  ``scripts/study1_phase1_reproduction_band.py`` (part 3 is this script's part 2).
- ``docs/pre_registration.md`` §11, check 2.
"""

from __future__ import annotations

import math

import numpy as np

SEED = 2026120711
REPLICATES = 4000
PIPELINE_BAND = 0.05
#: The 2026-11-10 count, round 11's expected count on the pinned snapshots, and the floor.
COUNTS = (475, 445, 423)
#: Part 2's wrong-event counts, as 2026-11-10's part 3 (its 0.2%, 1%, 5% and 10% of 475), and
#: every event.
WRONG = (1, 5, 24, 48)
PUBLISHED_DECIMALS = 3


def correct_pipeline(rng: np.random.Generator, n: int) -> tuple[float, float, float]:
    """Part 1: a correct pipeline's composite against the published one, by rounding alone.

    Returns the standard deviation and the largest absolute difference over the replicates, and
    the share at or beyond the band.
    """
    diffs = np.empty(REPLICATES)
    for i in range(REPLICATES):
        exact = rng.normal(0.0, 1.0, n) + 7.31 / math.sqrt(500)
        printed = np.round(exact, PUBLISHED_DECIMALS)
        diffs[i] = (exact.sum() - printed.sum()) / math.sqrt(n)
    return float(diffs.std()), float(np.abs(diffs).max()), float(np.mean(np.abs(diffs) >= 0.05))


def wrong_events(rng: np.random.Generator, n: int, m: int) -> float:
    """Part 2: the share of replicates whose composite leaves the band with ``m`` wrong events."""
    dz = rng.normal(0.0, math.sqrt(2.0), (REPLICATES, m))
    return float(np.mean(np.abs(dz.sum(axis=1)) / math.sqrt(n) >= PIPELINE_BAND))


def exact_rate(n: int, m: int) -> float:
    """Part 2 in closed form: P(|N(0, 2m)| / √n ≥ band) = erfc(band·√n / (2·√m))."""
    return math.erfc(PIPELINE_BAND * math.sqrt(n) / (2.0 * math.sqrt(m)))


def main() -> None:
    """Print the three parts."""
    rng = np.random.default_rng(SEED)
    for n in COUNTS:
        sd, worst, beyond = correct_pipeline(rng, n)
        print(
            f"1. n={n}: a correct pipeline's composite against the published one moves by "
            f"sd {sd:.5f}, at most {worst:.5f}; at or beyond {PIPELINE_BAND}: {beyond:.4f}"
        )
    for n in COUNTS:
        rates = "  ".join(
            f"m={m}: {wrong_events(rng, n, m):.3f} (exact {exact_rate(n, m):.3f})"
            for m in (*WRONG, n)
        )
        print(f"2. n={n}: the composite leaves the {PIPELINE_BAND} band  {rates}")
    for n in COUNTS:
        print(
            f"3. n={n}: one event's Z moving by one unit moves the composite by {1 / math.sqrt(n):.4f}"
        )


if __name__ == "__main__":
    main()
