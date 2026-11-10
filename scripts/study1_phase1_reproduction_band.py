"""§11's reproduction band, modelled: what "reproduced" can mean when some events cannot be computed.

Reproduces ``docs/phase1_diagnostics.md`` 2026-11-10. Synthetic only: it reads no GCP data and
imports nothing from the project. Runs in about a minute.

Why this exists
---------------
§11 said the published Stouffer Z = 7.31 "must be reproduced from the cleaned archive within
rounding tolerance" and fixed no number; the code compared the composite over the events it could
compute with 7.31, at a band of 0.05. GCP's total covers 500 events. The pipeline routes 21 of
them to recipes it does not implement, and two more fall in permanent gaps of the archive. The
owner asked what tolerance counts as "reproduced". This models the candidates before any archive
file is read.

The model
---------
A set of per-event Z-scores is drawn as independent unit-variance normals and shifted so that its
composite is the published total. That is the published table's own constraint, and the only fact
about the real per-event values the model uses.

0. **Rounding.** GCP prints each event's Z to three decimals and the total to three. How far can
   the composite of the rounded values sit from the printed total, under each composition? This
   sizes the band of §11's first check.
1. **The two compositions.** Stouffer's, the sum of Z over the root of the count, against the
   recipe's: each Z as the χ² on 600 df of equal p, summed, and the sum's normal score. How far
   apart are they on the same events?
2. **Events that cannot be computed.** If k of the 500 are a random subset and are left out, where
   does the composite of the rest land against the published total?
3. **What a band on the composite sees.** On 475 events compared like for like, a number of them
   are given an unrelated Z (a wrong window or recipe). How often does the composite leave a band
   of 0.05?

What it does not establish: the real per-event values are not normal draws, the events the
pipeline cannot compute are not a random subset, and a wrong event's Z need not be independent of
the right one. Nothing here models data that reached the archive after GCP computed an event.

Seeds
-----
Parts 1 to 3 draw from ``numpy.random.default_rng(20261110)`` in the order below; part 0 from
``default_rng([20261110, 1])``. Both were fixed before any replicate. Parts 1 to 3 first ran on
2026-11-10 as an uncommitted scratch file with the same seed and draw order, and the figures shown
to the owner that day are the ones this script prints; part 0 was added when the script was
committed.

Usage::

    uv run python scripts/study1_phase1_reproduction_band.py

References
----------
- ``docs/pre_registration.md`` §11, as amended 2026-11-10 (seventh entry).
- ``docs/phase1_diagnostics.md`` 2026-11-10, the record of this run.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from scipy import stats

SEED = 20261110
N_EVENTS = 500
PUBLISHED_TOTAL = 7.31
REPLICATES = 4000
#: Events left out in part 2: the archive's two gap events, a Recipe-#3 count near the pipeline's,
#: and the 21 unsupported recipes with and without the gap events and two more.
MISSING_COUNTS = (2, 6, 23, 25)
#: Part 3's event count: the 500 less the 25 the pipeline cannot compute.
N_COMPARED = 475
WRONG_FRACTIONS = (0.002, 0.01, 0.05, 0.10, 1.0)
PIPELINE_BAND = 0.05
ROUNDING_BANDS = (0.001, 0.002)
COMPOSITE_DF_PER_EVENT = 600

FloatArray = npt.NDArray[np.float64]


def stouffer(z: FloatArray) -> float:
    """Return the Stouffer composite of per-event Z-scores."""
    return float(z.sum() / np.sqrt(z.size))


def chi2_additive(z: FloatArray) -> float:
    """Return the recipe's composite: each Z as a χ² on 600 df of equal p, summed."""
    chi = stats.chi2.isf(stats.norm.sf(z), COMPOSITE_DF_PER_EVENT)
    return float(stats.norm.isf(stats.chi2.sf(chi.sum(), COMPOSITE_DF_PER_EVENT * z.size)))


def _event_set(rng: np.random.Generator, total: float) -> FloatArray:
    """Draw per-event Z-scores whose Stouffer composite is exactly ``total``."""
    z: FloatArray = rng.normal(0.0, 1.0, N_EVENTS)
    z += total / np.sqrt(N_EVENTS) - z.mean()
    return z


def compositions_and_missing_events(rng: np.random.Generator) -> None:
    """Parts 1 and 2: the two compositions apart, and the composite with k events left out."""
    diff: list[float] = []
    sub: dict[int, list[float]] = {k: [] for k in MISSING_COUNTS}
    sub_chi: dict[int, list[float]] = {k: [] for k in MISSING_COUNTS}
    for _ in range(REPLICATES):
        z = _event_set(rng, PUBLISHED_TOTAL)
        diff.append(chi2_additive(z) - stouffer(z))
        perm = rng.permutation(N_EVENTS)
        for k in MISSING_COUNTS:
            keep = z[perm[k:]]
            sub[k].append(stouffer(keep))
            sub_chi[k].append(chi2_additive(keep))
    d = np.array(diff)
    print(
        f"1. chi2-additive minus Stouffer, n={N_EVENTS}: mean {d.mean():+.4f}  sd {d.std():.4f}  "
        f"|d|>0.005: {np.mean(abs(d) > 0.005):.3f}  |d|>0.05: {np.mean(abs(d) > 0.05):.3f}  "
        f"range [{d.min():+.3f}, {d.max():+.3f}]"
    )
    for k in MISSING_COUNTS:
        s, c = np.array(sub[k]), np.array(sub_chi[k])
        print(
            f"2. k={k:2d} missing: Stouffer on the rest mean {s.mean():.3f} sd {s.std():.3f}  "
            f"P(within 0.05 of {PUBLISHED_TOTAL}) "
            f"{np.mean(abs(s - PUBLISHED_TOTAL) < PIPELINE_BAND):.3f}  "
            f"P(within 0.005) {np.mean(abs(s - PUBLISHED_TOTAL) < 0.005):.3f}   "
            f"[chi2-additive: {np.mean(abs(c - PUBLISHED_TOTAL) < PIPELINE_BAND):.3f} / "
            f"{np.mean(abs(c - PUBLISHED_TOTAL) < 0.005):.3f}]"
        )


def band_against_wrong_events(rng: np.random.Generator) -> None:
    """Part 3: how often a like-for-like composite leaves the band when m events are wrong."""
    for fraction in WRONG_FRACTIONS:
        m = max(1, round(fraction * N_COMPARED))
        hits = 0
        for _ in range(REPLICATES):
            # The difference of two independent unit-variance Z-scores, for each wrong event.
            dz = rng.normal(0, np.sqrt(2.0), m)
            hits += abs(dz.sum() / np.sqrt(N_COMPARED)) >= PIPELINE_BAND
        print(
            f"3. {m:3d} of {N_COMPARED} events wrong: composite misses the {PIPELINE_BAND} band "
            f"{hits / REPLICATES:.3f}"
        )


def rounding(rng: np.random.Generator) -> None:
    """Part 0: the composite of three-decimal Z-scores against the three-decimal total."""
    moved: dict[str, list[float]] = {"Stouffer": [], "chi2-additive": []}
    off_total: dict[str, list[float]] = {"Stouffer": [], "chi2-additive": []}
    for _ in range(REPLICATES):
        # The true total is anywhere in the interval that prints as the published one.
        true_total = PUBLISHED_TOTAL + rng.uniform(-0.0005, 0.0005)
        z = _event_set(rng, true_total)
        printed = np.round(z, 3)
        moved["Stouffer"].append(stouffer(printed) - stouffer(z))
        off_total["Stouffer"].append(stouffer(printed) - PUBLISHED_TOTAL)
        # Under the recipe's composition the printed total would be that composition's value.
        exact = chi2_additive(z)
        moved["chi2-additive"].append(chi2_additive(printed) - exact)
        off_total["chi2-additive"].append(chi2_additive(printed) - round(exact, 3))
    for name in moved:
        m, off = np.array(moved[name]), np.abs(np.array(off_total[name]))
        beyond = "  ".join(f"beyond {band}: {np.mean(off > band):.4f}" for band in ROUNDING_BANDS)
        print(
            f"0. {name}: rounding the inputs moves the composite by sd {m.std():.5f} "
            f"(max {np.abs(m).max():.5f}); against the printed total, max {off.max():.5f}  {beyond}"
        )


def main() -> None:
    """Print the four parts."""
    rng = np.random.default_rng(SEED)
    compositions_and_missing_events(rng)
    band_against_wrong_events(rng)
    rounding(np.random.default_rng([SEED, 1]))


if __name__ == "__main__":
    main()
