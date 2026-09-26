"""Adversarial bug-injection challenge — the complement to mutation testing.

Mutation testing applies *mechanical, syntactically local* edits: flip a
comparison, bump a constant, swap an operator. That is a good instrument for
"can this test fail at all", and the campaign in ``docs/test_provenance_audit.md``
§10 used it that way. It is a poor instrument for a different question: **would
the suite catch a bug a competent person would actually write?**

Real defects are rarely one token. They are a wrong axis, a stale variable, a
plausible-but-wrong normalisation, a leaked future value, a pipeline stage
applied in the wrong order, a scope that should have been pooled. Several of
those span two lines or two functions, so no single-token operator produces
them, and a codebase can have a 90 % mutation kill rate while remaining blind to
every one.

This module holds a fixed catalogue of such bugs, each targeting a **reported or
pre-committed quantity** rather than an internal detail, and each written to be
the kind of mistake that survives code review — shape-preserving, type-correct,
and superficially reasonable.

Discipline
----------
The ``prediction`` field on every bug is recorded **before** the runner is
executed, and this file is committed before results are collected, so the
catalogue cannot be tuned after the fact to flatter the suite. A prediction that
turns out wrong is the interesting outcome and is reported as such — in either
direction. ``rationale`` states why the bug is plausible; ``harm`` states what it
would do to a result if it shipped.

Usage
-----
``python scripts/mutation/adversarial_bugs.py --run`` applies each bug in turn,
runs the suite, records whether it was caught and by which test, and restores the
tree. ``--list`` prints the catalogue without touching anything.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Bug:
    """One injected defect: a set of exact substitutions plus its provenance."""

    bug_id: str
    target: str
    summary: str
    bug_class: str
    rationale: str
    harm: str
    prediction: str  # "caught" | "missed" — committed before the run
    edits: tuple[tuple[str, str, str], ...]  # (relpath, old, new)
    notes: str = ""


# ---------------------------------------------------------------------------
# The catalogue. Ordered roughly by pipeline stage, not by expected difficulty.
# ---------------------------------------------------------------------------

BUGS: tuple[Bug, ...] = (
    Bug(
        bug_id="A01",
        target="paths/transforms.py::z_score",
        summary="normalise by the window's own empirical mean/std instead of the "
        "theoretical Binomial(200, 0.5) constants",
        bug_class="semantic-substitution",
        rationale="Reads as an improvement — 'standardise the data you have' — and is "
        "what most people write by reflex. Shape and dtype are unchanged.",
        harm="Destroys cross-egg and cross-day comparability, and removes exactly the "
        "signal the test looks for: a window whose mean is shifted is renormalised "
        "back to mean zero, so any mean-shift effect is subtracted out by "
        "construction.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/paths/transforms.py",
                "    z = (arr - TRIAL_THEORETICAL_MEAN) / _TRIAL_THEORETICAL_STD",
                "    z = (arr - np.nanmean(arr)) / np.nanstd(arr)",
            ),
        ),
    ),
    Bug(
        bug_id="A02",
        target="paths/transforms.py::time_augment",
        summary="normalise time onto the closed interval [0, 1] instead of half-open [0, 1)",
        bug_class="off-by-one",
        rationale="'The path should end at time 1' is a natural belief, and dividing by "
        "n-1 is the usual way to get it.",
        harm="Changes the time channel of every path, so every signature level that "
        "involves the time coordinate shifts — including the level-1 and level-2 "
        "terms the headline statistic reads.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/paths/transforms.py",
                "    tau = np.arange(n, dtype=np.float64) / float(T)",
                "    tau = np.arange(n, dtype=np.float64) / float(max(T - 1.0, 1.0))",
            ),
        ),
    ),
    Bug(
        bug_id="A03",
        target="paths/transforms.py::network_average",
        summary="divide the summed z by the egg count instead of its square root",
        bug_class="formula",
        rationale="A network *average* sounds like a mean. The sqrt is the Stouffer "
        "normalisation and is easy to drop in a rewrite.",
        harm="The network series is no longer unit-variance under the null, so the "
        "cumulative path's scale depends on how many eggs happened to be "
        "reporting — an artefact that tracks the archive's roster history.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/paths/transforms.py",
                "    out[nonzero] = sums[nonzero] / np.sqrt(counts[nonzero])",
                "    out[nonzero] = sums[nonzero] / counts[nonzero]",
            ),
        ),
    ),
    Bug(
        bug_id="A04",
        target="paths/window.py::network_path",
        summary="drop the cumulative sum, feeding z-scores straight to time-augmentation",
        bug_class="composition",
        rationale="A refactor that inlines steps is where a stage goes missing, and "
        "nothing about the result's shape or dtype changes.",
        harm="The path is no longer a path — signatures of an increment series and of "
        "its cumulative sum are entirely different objects, and every §5.1 feature "
        "would be computed on the wrong one.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/paths/window.py",
                "        net = self.network_z_series()\n        cumsum = cumulative_sum(net)\n"
                "        augmented = time_augment(cumsum, T=float(self.duration_seconds))",
                "        net = self.network_z_series()\n"
                "        augmented = time_augment(net, T=float(self.duration_seconds))",
            ),
        ),
    ),
    Bug(
        bug_id="A05",
        target="paths/signature.py::_level_offsets",
        summary="include the level-0 scalar in the flattened feature vector",
        bug_class="indexing",
        rationale="The signature's level 0 is the constant 1 and several libraries "
        "include it; someone reconciling conventions could add it.",
        harm="Shifts every level block by one position, so φ-scaling weights the wrong "
        "levels and Test B's decomposition reports level n's contribution under "
        "level n+1's name.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/paths/signature.py",
                "    for n in range(1, depth + 1):\n        size = d**n",
                "    for n in range(0, depth + 1):\n        size = d**n",
            ),
        ),
    ),
    Bug(
        bug_id="A06",
        target="mmd/permutation.py::permutation_test",
        summary="permute within each sample instead of pooling them",
        bug_class="statistical-invalidity",
        rationale="'Shuffle the data' is the intuition; pooling first is the part that "
        "makes it a valid null and the part that gets lost.",
        harm="The null becomes 'reorder rows within each group', which leaves any "
        "row-order-invariant statistic — including MMD² — exactly unchanged. Every "
        "permutation returns the observed value, so p = 1 always and the test can "
        "never reject.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/mmd/permutation.py",
                "        rng.shuffle(indices)\n        Xp = Z[indices[:n]]\n"
                "        Yp = Z[indices[n:]]",
                "        first, second = indices[:n].copy(), indices[n:].copy()\n"
                "        rng.shuffle(first)\n        rng.shuffle(second)\n"
                "        Xp = Z[first]\n        Yp = Z[second]",
            ),
        ),
    ),
    Bug(
        bug_id="A07",
        target="mmd/statistic.py::unbiased_mmd_squared_from_grams",
        summary="use the biased V-statistic (keep the diagonal, divide by n²)",
        bug_class="estimator-substitution",
        rationale="The biased estimator is non-negative, which looks like a bug fix to "
        "anyone who has just seen MMD² come out negative under the null.",
        harm="Introduces a positive bias of order 1/n that does not vanish under the "
        "null, so the observed statistic and the permutation null shift together — "
        "the p-value survives, but every reported MMD² and every level share is "
        "inflated.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/mmd/statistic.py",
                "    sum_xx = _off_diagonal_sum(K_xx)\n    sum_yy = _off_diagonal_sum(K_yy)\n"
                "    sum_xy = float(K_xy.sum())\n"
                "    term_xx = sum_xx / (n * (n - 1))\n    term_yy = sum_yy / (m * (m - 1))",
                "    sum_xx = float(K_xx.sum())\n    sum_yy = float(K_yy.sum())\n"
                "    sum_xy = float(K_xy.sum())\n"
                "    term_xx = sum_xx / (n * n)\n    term_yy = sum_yy / (m * m)",
            ),
        ),
    ),
    Bug(
        bug_id="A08",
        target="mmd/kernels.py::median_heuristic_sigma",
        summary="take the median over X only rather than the pooled sample",
        bug_class="scope",
        rationale="The function receives X and Y separately; using only the first is a "
        "one-word slip that still returns a plausible length scale.",
        harm="The bandwidth stops being permutation-invariant, so the RBF statistic is computed "
        "against a different kernel on each permutation and the null is no longer "
        "the null of the observed statistic.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/mmd/kernels.py",
                "    Z = np.vstack([Xa, Ya])",
                "    Z = Xa",
            ),
        ),
    ),
    Bug(
        bug_id="A09",
        target="acquisition/validate.py (Recipe 1)",
        summary="divide the per-second summed z by the egg count instead of its square root",
        bug_class="formula",
        rationale="Same reflex as A03, in the module that reproduces GCP's published "
        "figure — and here the constant is the one the Phase-1 gate turns on.",
        harm="The reproduced Stouffer Z would be wrong by a factor of √n per second, so "
        "the Phase-1 gate (Z = 7.31) would be met or missed for the wrong reason.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/acquisition/validate.py",
                "            sum_z / np.sqrt(n_per_sec.astype(np.float64)),",
                "            sum_z / n_per_sec.astype(np.float64),",
            ),
        ),
    ),
    Bug(
        bug_id="A10",
        target="anomaly/enrichment.py (block bootstrap top-k)",
        summary="select the k *lowest*-scoring windows instead of the k highest",
        bug_class="selection-inversion",
        rationale="The negation in ``argpartition(-x, ...)`` is the kind of detail a "
        "reader 'tidies away' without realising it carries the direction.",
        harm="The bootstrap null would be built from the least anomalous windows while "
        "the observed count comes from the most anomalous, so the comparison is "
        "between two different quantities and the enrichment p-value is meaningless.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/anomaly/enrichment.py",
                "            top_k_idx = np.argpartition(-resampled, actual_top_k - 1)[:actual_top_k]",
                "            top_k_idx = np.argpartition(resampled, actual_top_k - 1)[:actual_top_k]",
            ),
        ),
    ),
    Bug(
        bug_id="A11",
        target="study2/gdelt/families/base.py::trailing_robust_z",
        summary="include the current bin in its own trailing baseline",
        bug_class="lookahead-leakage",
        rationale="``gv[lo:k]`` versus ``gv[lo:k + 1]`` is the single most common "
        "slice slip in rolling-window code, and the inclusive form is what someone "
        "writes when they think of the window as 'up to and including now'.",
        harm="Every salience z is computed against a baseline containing the point "
        "being scored, which shrinks large deviations toward the baseline and "
        "systematically deflates exactly the extreme bins the sweep selects on.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/study2/gdelt/families/base.py",
                "            base = gv[lo:k]",
                "            base = gv[lo : k + 1]",
            ),
        ),
    ),
    Bug(
        bug_id="A12",
        target="study2/gdelt/anomaly/scan.py::run_anomaly_scan",
        summary="score every bin, including the held-out ones used to fit the corpus",
        bug_class="contract-violation",
        rationale="'We have scores for the holdout too, why throw them away' is a "
        "reasonable-sounding thought, and the return shape stays coherent.",
        harm="Breaks the holdout-is-fit-only discipline the module's docstring "
        "promises: a bin compared against a norm it helped set scores as less "
        "anomalous than it is, biasing the enrichment.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/study2/gdelt/anomaly/scan.py",
                "    scored_bins = blind.bins[scoring_idx]\n"
                "    scored_stratum = blind.stratum[scoring_idx]\n"
                "    scores = corpus.score(signatures[scoring_idx], scored_stratum)",
                "    all_idx = np.arange(blind.n)\n"
                "    scored_bins = blind.bins[all_idx]\n"
                "    scored_stratum = blind.stratum[all_idx]\n"
                "    scores = corpus.score(signatures[all_idx], scored_stratum)",
            ),
        ),
    ),
    Bug(
        bug_id="A13",
        target="study2/gdelt/binning/grid.py::bin_index_of",
        summary="round an instant up to the next bin boundary instead of down",
        bug_class="inclusivity",
        rationale="'Align to the grid' does not say which way, and ceil is as natural "
        "a reading as floor to someone adding the call.",
        harm="Every mention on an exact boundary, and every mention generally, shifts "
        "one bin later — so the whole L2 series is misaligned against the RNG "
        "signatures it is swept against.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/study2/gdelt/binning/grid.py",
                '    floored = align_to_grid(dt, mode="floor")',
                '    floored = align_to_grid(dt, mode="ceil")',
            ),
        ),
    ),
    Bug(
        bug_id="A14",
        target="mmd/statistic.py::linear_mmd_squared",
        summary="compare X against itself in the cross term (stale-variable slip)",
        bug_class="stale-variable",
        rationale="``linear_gram(Xa, Ya)`` sitting under two lines that both read "
        "``linear_gram(Xa, Xa)`` and ``linear_gram(Ya, Ya)`` is precisely where a "
        "copy-paste leaves the wrong argument.",
        harm="MMD² collapses toward the within-X variance and no longer measures a "
        "difference between the samples at all.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/mmd/statistic.py",
                "    K_xy = linear_gram(Xa, Ya)\n    return unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)",
                "    K_xy = linear_gram(Xa, Xa)[:, : Ya.shape[0]]\n"
                "    return unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)",
            ),
        ),
        notes="Needs n >= m to keep shapes legal; the slice is what makes the bug "
        "survive validation rather than raising, which is the realistic case.",
    ),
)


# ---------------------------------------------------------------------------
# Round 2. Round 1 caught 14/14 and every prediction was "caught", so it
# confirmed a prior instead of testing one — an experiment whose outcome you
# correctly predict in full has no discriminating power. This round aims at the
# places the audit itself recorded as thin: coverage the Tier-2 chunks
# *declined* to add, reported summary fields nothing distinguishes, and numeric
# changes small enough to sit inside a fixture's tolerance. Most predictions
# here are "missed", which is what makes the round informative either way.
#
# A miss here is not automatically a suite failure. Some of these are genuinely
# inconsequential, and the `harm` field says which; each miss is adjudicated
# afterwards on whether it is worth closing, the same standard Tier 2 used.
# ---------------------------------------------------------------------------

ROUND2: tuple[Bug, ...] = (
    Bug(
        bug_id="B01",
        target="study2/gdelt/streaming/reduce_staged.py (heartbeat)",
        summary="log the progress heartbeat one item off its cadence",
        bug_class="known-uncovered",
        rationale="Chunk L found ~30 heartbeat-arithmetic survivors and deliberately "
        "left them alive on the ground that a progress log is not a result. This "
        "checks that the gap is where the report says it is.",
        harm="None to any result — a progress line logs at the wrong moment. Included "
        "to calibrate a *known* gap, not to find an unknown one.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/study2/gdelt/streaming/reduce_staged.py",
                "            if config.delete_raw and res.status in TERMINAL_STATUSES:\n"
                "                staged_raw_path(config.staging_root, row.stream, row.slice_dt).unlink(\n"
                "                    missing_ok=True\n                )\n            n_done += 1\n"
                "            if config.heartbeat_every and n_done % config.heartbeat_every == 0:",
                "            if config.delete_raw and res.status in TERMINAL_STATUSES:\n"
                "                staged_raw_path(config.staging_root, row.stream, row.slice_dt).unlink(\n"
                "                    missing_ok=True\n                )\n            n_done += 1\n"
                "            if config.heartbeat_every and n_done % config.heartbeat_every == 1:",
            ),
        ),
    ),
    Bug(
        bug_id="B02",
        target="alternatives/spectral_band.py::_bootstrap_difference_ci",
        summary="report a 90% bootstrap interval while still calling it 95%",
        bug_class="reported-quantity",
        rationale="Percentile levels are the easiest pair of numbers to mistype, and "
        "the result is still a plausible-looking interval.",
        harm="Every reported spectral-band difference CI is narrower than its label, so "
        "an interval excluding zero would over-state the evidence.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/alternatives/spectral_band.py",
                "    return float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))",
                "    return float(np.percentile(diffs, 5.0)), float(np.percentile(diffs, 95.0))",
            ),
        ),
    ),
    Bug(
        bug_id="B03",
        target="controls/runners/uniformity.py (summary)",
        summary="count p-values *at* the threshold as below it",
        bug_class="boundary",
        rationale="`<` versus `<=` on a reported fraction is invisible on continuous "
        "data — but permutation p-values live on the k/(B+1) lattice, so exact "
        "equality with 0.05 is reachable rather than hypothetical.",
        harm="Inflates the reported false-positive fraction of the uniformity control, "
        "which is one of the numbers a reader judges the calibration by.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/controls/runners/uniformity.py",
                '"fraction_below_0.05": float(np.mean(p_values < 0.05)),\n'
                '        "fraction_below_0.01": float(np.mean(p_values < 0.01)),',
                '"fraction_below_0.05": float(np.mean(p_values <= 0.05)),\n'
                '        "fraction_below_0.01": float(np.mean(p_values <= 0.01)),',
            ),
        ),
    ),
    Bug(
        bug_id="B04",
        target="controls/runners/uniformity.py (summary)",
        summary="swap the reported mean and median",
        bug_class="reported-quantity",
        rationale="The audit already recorded these four summary fields as mutually "
        "indistinguishable under the only test that read them, because a uniform "
        "grid puts mean and median both at ~0.5.",
        harm="Two reported statistics carry each other's labels. Under a skewed null — "
        "exactly the case the control exists to detect — they diverge, so the "
        "swap hides the asymmetry it should reveal.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/controls/runners/uniformity.py",
                '"mean": float(p_values.mean()),\n        "median": float(np.median(p_values)),',
                '"mean": float(np.median(p_values)),\n        "median": float(p_values.mean()),',
            ),
        ),
    ),
    Bug(
        bug_id="B05",
        target="controls/runners/event_set_calibration.py::wilson_ci",
        summary="drop the continuity term from the Wilson interval's centre",
        bug_class="formula",
        rationale="The `z^2/(2n)` shift is the part of the Wilson score interval people "
        "forget, leaving what looks like a slightly odd Wald interval.",
        harm="The reported power CI stops being a Wilson interval: its centre reverts "
        "toward p-hat, so coverage degrades exactly where Wilson is chosen for — "
        "small n and p near 0 or 1.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/controls/runners/event_set_calibration.py",
                "    centre = (p_hat + z * z / (2 * n)) / denom",
                "    centre = p_hat / denom",
            ),
        ),
    ),
    Bug(
        bug_id="B06",
        target="study2/gdelt/l2/geid_map.py::_reduce_last_row_wins",
        summary="use an unstable sort where the docstring promises last-row-wins",
        bug_class="tie-break",
        rationale='`kind="stable"` reads as a performance hint, so it is the kind of '
        "argument that gets dropped. The docstring states the contract it "
        "delivers — 'the last-occurring row for that key, exactly what "
        "dict.update would have kept' — and nothing else enforces it.",
        harm="For duplicate GEIDs the surviving row becomes arbitrary, so the "
        "event->cluster map silently depends on sort internals rather than on "
        "input order.",
        prediction="missed",
        # RE-ANCHORED 2026-09-12 (the l2/ chunk-2 reuse lens, R1). The edit below used to
        # anchor inside `GeidMap.from_pairs`, whose three-line body occurred exactly once —
        # and which NO production caller reaches: raising from it left all 13 CLI mirror tests
        # green on both producers. So this bug was injected into, and caught in, code the
        # 389,856-row artifact never executes, while its own `harm` field describes the
        # production map. The reduction now has one declaration, on the path production runs.
        edits=(
            (
                "src/gcpsig/study2/gdelt/l2/geid_map.py",
                '    order = np.argsort(keys, kind="stable")\n'
                "    sorted_keys = keys[order]\n"
                "    run_ends = np.append(np.flatnonzero(np.diff(sorted_keys)), sorted_keys.size - 1)",
                '    order = np.argsort(keys, kind="quicksort")\n'
                "    sorted_keys = keys[order]\n"
                "    run_ends = np.append(np.flatnonzero(np.diff(sorted_keys)), sorted_keys.size - 1)",
            ),
        ),
    ),
    Bug(
        bug_id="B07",
        target="study2/gdelt/families/base.py::trailing_robust_z",
        summary="shorten the trailing baseline window by one bin",
        bug_class="off-by-one",
        rationale="`window_days * BINS_PER_DAY` versus that minus one is the classic "
        "inclusive/exclusive confusion on a rolling span, and one bin in "
        "~2,880 is invisible to inspection.",
        harm="Every salience z is computed against a marginally different baseline. "
        "Small, but it is a silent change to a pre-committed operator, and the "
        "kind of drift that accumulates unnoticed across edits.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/study2/gdelt/families/base.py",
                "    window = window_days * BINS_PER_DAY",
                "    window = window_days * BINS_PER_DAY - 1",
            ),
        ),
    ),
    Bug(
        bug_id="B08",
        target="study2/gdelt/families/base.py::trailing_robust_z",
        summary="drop the 1.4826 MAD-to-sigma scale factor",
        bug_class="constant-omission",
        rationale="The factor looks like a magic number and its purpose (making the MAD "
        "a consistent estimator of sigma for Gaussian data) is not obvious at "
        "the call site.",
        harm="Depends on the consumer, which is the point of including it: every z is "
        "rescaled by a constant, so anything reading *ranks* is unaffected while "
        "anything reading a z *threshold* is not. A miss here would say the "
        "suite pins the ranking but not the scale.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/study2/gdelt/families/base.py",
                "                z[idx[k]] = (gv[k] - median) / (mad * MAD_SCALE)",
                "                z[idx[k]] = (gv[k] - median) / mad",
            ),
        ),
    ),
    Bug(
        bug_id="B09",
        target="study2/gdelt/families/base.py::trailing_robust_z",
        summary="accept a baseline one point shorter than the calibrated floor",
        bug_class="boundary",
        rationale="`< min_periods` versus `<= min_periods` on a guard is a coin-flip "
        "when writing, and the diagnostics call MIN_PERIODS = 12 a calibrated "
        "knee rather than a hard boundary.",
        harm="Admits the degenerate-MAD regime the floor exists to exclude, which is "
        "where spurious extreme |z| comes from — and extreme |z| is what the "
        "sweep selects on.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/study2/gdelt/families/base.py",
                "            if base.size < min_periods:",
                "            if base.size < min_periods - 1:",
            ),
        ),
    ),
    Bug(
        bug_id="B10",
        target="study2/gdelt/families/base.py::percentile_rank",
        summary="break rank ties downward instead of averaging them",
        bug_class="tie-break",
        rationale='`method="average"` versus `"min"` is a defensible-looking choice '
        "either way, and the docstring's '(ties averaged)' is the only thing "
        "that says which.",
        harm="Tied salience values get the lowest rank in their group rather than the "
        "mean, shifting the percentile of every tied bin — and ties are common "
        "in count-derived families where many bins share a small integer value.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/study2/gdelt/families/base.py",
                'out[valid] = rankdata(finite, method="average") / finite.size',
                'out[valid] = rankdata(finite, method="min") / finite.size',
            ),
        ),
    ),
    Bug(
        bug_id="B11",
        target="controls/runners/uniformity.py (per-simulation seeding)",
        summary="give every simulation in a cell the same event draw",
        bug_class="seeding",
        rationale="Reusing a spawned child rather than taking a fresh one is what "
        "happens when a loop is refactored and the derivation moves. Re-anchored "
        "2026-09-26 when the arm moved onto the §5.1 feature (chunk-3 K1). There the "
        "end-to-end K-S still kills this edit (ks_p 0.0005) but not every frozen draw "
        "(6 of 8), so a structural test pins independence too.",
        harm="The uniformity control's n simulations stop being independent, so the "
        "K-S test it reports is computed on n copies of a handful of draws — the "
        "control that gates Phases 3-5 would pass or fail for the wrong reason.",
        prediction="caught",
        edits=(
            (
                "src/gcpsig/controls/runners/uniformity.py",
                "        cell_sim_seq = _seed_for_cell_sim(\n"
                "            master_seed=master_seed,\n"
                "            c=float(control_salt),\n"
                "            magnitude=0.0,\n"
                "            sim_index=sim_index,\n"
                "        )\n"
                "        event_seq, baseline_seq, test_a_seq = cell_sim_seq.spawn(3)\n"
                "        features = [",
                "        cell_sim_seq = _seed_for_cell_sim(\n"
                "            master_seed=master_seed,\n"
                "            c=float(control_salt),\n"
                "            magnitude=0.0,\n"
                "            sim_index=sim_index,\n"
                "        )\n"
                "        event_seq, baseline_seq, test_a_seq = cell_sim_seq.spawn(3)\n"
                "        event_seq = _seed_for_cell_sim(\n"
                "            master_seed=master_seed,\n"
                "            c=float(control_salt),\n"
                "            magnitude=0.0,\n"
                "            sim_index=0,\n"
                "        ).spawn(3)[0]\n"
                "        features = [",
            ),
        ),
    ),
    Bug(
        bug_id="B12",
        target="study2/gdelt/anomaly/scan.py (result ordering)",
        summary="return scored bins in descending order",
        bug_class="contract",
        rationale="A sort direction is a one-word change and the dataclass only "
        "documents the order in prose ('int64, ascending').",
        harm="Scores stay correctly paired with their bins, so nothing is numerically "
        "wrong — but any consumer relying on the documented ascending order "
        "(a merge, a searchsorted, a positional join) silently misaligns.",
        prediction="missed",
        edits=(
            (
                "src/gcpsig/study2/gdelt/anomaly/scan.py",
                '    order = np.argsort(scored_bins, kind="stable")',
                '    order = np.argsort(scored_bins, kind="stable")[::-1]',
            ),
        ),
    ),
)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


@dataclass
class Result:
    """One bug's outcome: whether the suite caught it, and whether that was predicted."""

    bug_id: str
    caught: bool
    prediction: str
    agreed: bool | None  # None when the suite ran to no verdict: no prediction was tested
    first_failure: str
    n_failed: int
    seconds: float
    stdout_tail: str = field(default="", repr=False)
    #: False when the suite did not run to a verdict — a pytest usage or collection exit, or
    #: the timeout. Such a run is neither caught nor missed (added 2026-09-23, seams lens S8).
    ran: bool = True


class StaleAnchorError(Exception):
    """A bug's anchor does not occur exactly once in this tree; nothing was left applied."""


def _apply(bug: Bug) -> dict[str, str]:
    """Apply every edit, returning the original text of each touched file.

    Raises
    ------
    StaleAnchorError
        If an anchor matches other than exactly once, after restoring the bug's earlier edits.
        It used to be ``SystemExit``, so one stale bug ended the whole run: A04's anchor has
        been dead since ``7330123``, and ``--run`` (round 1 by default) stopped there, leaving
        A05–A14 unrun and no results file (linear lens L6, 2026-09-24).
    """
    originals: dict[str, str] = {}
    for relpath, old, new in bug.edits:
        path = REPO / relpath
        text = path.read_text(encoding="utf-8")
        if relpath not in originals:
            originals[relpath] = text
        if text.count(old) != 1:
            for done, original in originals.items():
                (REPO / done).write_text(original, encoding="utf-8")
            raise StaleAnchorError(
                f"{bug.bug_id}: anchor for {relpath} matched {text.count(old)} times, "
                "expected exactly 1 — the catalogue is stale against this tree."
            )
        path.write_text(text.replace(old, new), encoding="utf-8")
    return originals


def _restore(originals: dict[str, str]) -> None:
    for relpath, text in originals.items():
        (REPO / relpath).write_text(text, encoding="utf-8")


def _suite_env() -> dict[str, str]:
    """Return an environment whose imports resolve in THIS tree, not the editable install's.

    ``gcpsig`` is installed editable, and its ``.pth`` names the main checkout's ``src``. Run
    from any other copy — which is how these bugs are measured — the suite imported the
    unmutated package and an applied bug was invisible (seams lens S8, 2026-09-23: A01 applied
    in an archive copy passed 8 of 8 until ``PYTHONPATH`` named the copy). ``run_slice``
    learned this on its first run; this script had not.

    ``PY_COLORS=0``, as in ``run_slice``: failures are counted from lines starting ``FAILED``, and
    under a caller's ``FORCE_COLOR`` those lines start with an escape code, so a caught bug
    scored missed (2026-09-24).
    """
    return dict(
        os.environ,
        PY_COLORS="0",
        PYTHONPATH=str(REPO / "src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
    )


def _assert_import_provenance() -> None:
    """Abort unless the suite would import ``gcpsig`` from this tree."""
    proc = subprocess.run(
        [sys.executable, "-c", "import gcpsig; print(gcpsig.__file__)"],
        cwd=REPO,
        capture_output=True,
        text=True,
        env=_suite_env(),
        check=False,
    )
    resolved = proc.stdout.strip()
    if not resolved.startswith(str(REPO / "src")):
        raise SystemExit(f"ABORT: gcpsig resolves to {resolved!r}, not {REPO / 'src'}")


def _run_suite(workers: int, timeout: int) -> tuple[int, str]:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-x",
            "-p",
            "no:cacheprovider",
            "-n",
            str(workers),
            "--dist",
            "worksteal",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_suite_env(),
    )
    return proc.returncode, proc.stdout + proc.stderr


def score_run(code: int, n_failed: int) -> tuple[bool, bool]:
    """Return ``(ran, caught)`` for one suite run.

    Caught means a test failed: exit 1 with a failure line. Missed means every test passed:
    exit 0. Anything else — a usage or collection exit, the timeout, or exit 1 with no failure
    line (an interpreter that never started pytest) — ran to no verdict. Any non-zero exit
    used to count as caught (seams lens S8, 2026-09-23).
    """
    caught = code == 1 and n_failed >= 1
    return caught or code == 0, caught


def _first_failure(output: str) -> tuple[str, int]:
    """Return the first failing test and how many failed; an error counts only at a TEST.

    ``ERROR <module>.py`` is a collection error — no test ran — and counting it made a bug
    that broke an import "caught" under ``-n 0`` (linear lens L7, 2026-09-24).
    """
    failures = [ln for ln in output.splitlines() if ln.startswith("FAILED ")]
    if not failures:
        failures = [
            ln
            for ln in output.splitlines()
            if ln.startswith("ERROR ") and "::" in ln.split(" - ")[0]
        ]
    name = failures[0].split(" ", 1)[1].split(" - ")[0] if failures else ""
    return name, len(failures)


def run(
    workers: int,
    timeout: int,
    out_path: Path,
    only: set[str] | None,
    catalogue: tuple[Bug, ...],
) -> None:
    """Apply each bug in turn, run the suite, record the verdict, restore the tree."""
    _assert_import_provenance()
    results: list[Result] = []
    for bug in catalogue:
        if only and bug.bug_id not in only:
            continue
        print(f"[{bug.bug_id}] {bug.target} — {bug.summary}", flush=True)
        try:
            originals = _apply(bug)
        except StaleAnchorError as exc:
            print(f"    NOT RUN — {exc}", flush=True)
            results.append(
                Result(
                    bug_id=bug.bug_id,
                    caught=False,
                    prediction=bug.prediction,
                    agreed=None,
                    first_failure=f"stale anchor: {exc}",
                    n_failed=0,
                    seconds=0.0,
                    ran=False,
                )
            )
            continue
        started = time.monotonic()
        try:
            code, output = _run_suite(workers, timeout)
        except subprocess.TimeoutExpired:
            code, output = -1, "TIMEOUT"
        finally:
            _restore(originals)
        elapsed = time.monotonic() - started
        name, n_failed = _first_failure(output)
        ran, caught = score_run(code, n_failed)
        res = Result(
            bug_id=bug.bug_id,
            caught=caught,
            prediction=bug.prediction,
            agreed=(bug.prediction == ("caught" if caught else "missed")) if ran else None,
            first_failure=name,
            n_failed=n_failed,
            seconds=round(elapsed, 1),
            stdout_tail="\n".join(output.splitlines()[-25:]),
            ran=ran,
        )
        results.append(res)
        verdict = "CAUGHT" if caught else ("*** MISSED ***" if ran else f"NOT RUN (exit {code})")
        flag = "   (prediction wrong)" if res.agreed is False else ""
        print(f"    {verdict} in {elapsed:.0f}s — {name or 'no failure'}{flag}", flush=True)
        out_path.write_text(
            json.dumps(
                {
                    "catalogue": [asdict(b) for b in catalogue],
                    "results": [asdict(r) for r in results],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    # Once more after the loop: a bug skipped on a stale anchor writes nothing inside it.
    out_path.write_text(
        json.dumps(
            {"catalogue": [asdict(b) for b in catalogue], "results": [asdict(r) for r in results]},
            indent=2,
        ),
        encoding="utf-8",
    )
    missed = [r for r in results if r.ran and not r.caught]
    not_run = [r for r in results if not r.ran]
    print(
        f"\n{sum(r.caught for r in results)}/{len(results)} caught; {len(missed)} missed; "
        f"{len(not_run)} did not run to a verdict."
    )
    for r in missed:
        print(f"  MISSED {r.bug_id}")


def main() -> None:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", help="apply each bug and run the suite")
    ap.add_argument("--list", action="store_true", help="print the catalogue")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--only", default="", help="comma-separated bug ids")
    ap.add_argument("--round", choices=["1", "2", "all"], default="1")
    ap.add_argument(
        "--out",
        type=Path,
        default=Path.home() / "gcpsig-review" / "adversarial_results.json",
        help="results land outside the repo — this is audit evidence, not a build artifact",
    )
    args = ap.parse_args()

    catalogue = {"1": BUGS, "2": ROUND2, "all": BUGS + ROUND2}[args.round]
    if args.list or not args.run:
        for bug in catalogue:
            print(f"{bug.bug_id}  [{bug.bug_class}]  {bug.target}")
            print(f"    {bug.summary}")
            print(f"    predicted: {bug.prediction}")
        return
    only = {s.strip() for s in args.only.split(",") if s.strip()} or None
    run(args.workers, args.timeout, args.out, only, catalogue)


if __name__ == "__main__":
    main()
