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
tree. ``--list`` prints the catalogue without touching anything. A bug whose target
code no longer exists is **retired** (``Bug.retired``, a dated note): it keeps its id
and its text, is never applied, and is reported as retired rather than as not run.
Every bug that is not retired must anchor exactly once in the tree
(``tests/audit/test_adversarial_anchors.py``).

The catalogue here is Study 1's and the shared code's: sixteen bugs. The ten that target
the second study's code moved on 2026-12-06 to a private catalogue beside this file (the
repository split, step 1), which calls :func:`main` with both, so that in the repository
holding both studies its ``--run`` runs all twenty-six, as this file's did. Their ids are
unchanged, so round 1 and round 2 here skip A11-A13 and B01, B06-B10 and B12.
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
    #: Why and since when the bug is retired, its target code gone; empty while it is live. A
    #: retired bug keeps its id and text and is never applied (added 2026-12-07).
    retired: str = ""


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
                "        return lift_to_path(self.network_z_series(), T=float(self.duration_seconds))",
                "        from gcpsig.paths.transforms import lead_lag, time_augment\n\n"
                "        net = self.network_z_series()\n"
                "        return lead_lag(\n"
                "            time_augment(np.concatenate(([0.0], net)), T=float(self.duration_seconds))\n"
                "        )",
            ),
        ),
        notes="Re-anchored 2026-12-07: since 7330123 (2026-08-24) network_path returns "
        "transforms.lift_to_path, so the inline cumulative_sum this edit removed no longer "
        "existed and the bug ran as a stale anchor. The edit is now lift_to_path's steps 3-5 "
        "written out with the cumulative sum dropped and the origin restart kept, so the "
        "increments themselves are time-augmented and lead-lagged and the path's shape, "
        "(2T + 1, 4), is unchanged, as the rationale requires.",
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
        retired="2026-12-07: its target is gone. The block-bootstrap top-k enrichment test, "
        "§9.3's, was retired on 2026-09-25 with the top-500 test it served, and its code was "
        "removed from anomaly/enrichment.py on 2026-10-08 (46f1be29; amendment 2026-10-08, "
        "fifth entry), so this anchor has matched nothing since and the bug ran as a stale "
        "anchor. Kept, id and text unchanged, as the record of what round 1 measured; never "
        "applied.",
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
    #: True for a retired bug (``Bug.retired``), which is never applied: not run, and not a stale
    #: anchor either (added 2026-12-07).
    retired: bool = False


class StaleAnchorError(Exception):
    """A bug's anchor does not occur exactly once in this tree; nothing was left applied."""


def _planned(bug: Bug, root: Path | None = None) -> dict[str, tuple[str, str]]:
    """Return each file a bug touches, its text now and with every edit made, in memory.

    The edits are made in order, as :func:`_apply` makes them, so a second edit to a file anchors
    in the text the first left. Nothing is written. ``root`` is :data:`REPO` unless given.

    Raises
    ------
    StaleAnchorError
        If an anchor matches other than exactly once, or its file cannot be read.
    """
    root = REPO if root is None else root
    texts: dict[str, tuple[str, str]] = {}
    for relpath, old, new in bug.edits:
        if relpath in texts:
            original, text = texts[relpath]
        else:
            try:
                original = text = (root / relpath).read_text(encoding="utf-8")
            except OSError as unreadable:
                raise StaleAnchorError(
                    f"{bug.bug_id}: {relpath} cannot be read: {unreadable}"
                ) from None
        count = text.count(old)
        if count != 1:
            raise StaleAnchorError(
                f"{bug.bug_id}: anchor for {relpath} matched {count} times, "
                "expected exactly 1 — the catalogue is stale against this tree."
            )
        texts[relpath] = (original, text.replace(old, new))
    return texts


def anchor_failures(bug: Bug, root: Path | None = None) -> list[str]:
    """Return why a bug cannot be applied to the tree at ``root``; empty where it can.

    :func:`_apply`'s rule, read-only: every anchor matches exactly once, in order (:func:`_planned`).
    """
    try:
        _planned(bug, root)
    except StaleAnchorError as stale:
        return [str(stale)]
    return []


def _apply(bug: Bug) -> dict[str, str]:
    """Apply every edit, returning the original text of each touched file.

    Every anchor is checked before any file is written (:func:`_planned`), so a stale bug leaves
    the tree as it was.

    Raises
    ------
    StaleAnchorError
        If an anchor matches other than exactly once, with nothing written. It used to be
        ``SystemExit``, so one stale bug ended the whole run: A04's anchor has been dead since
        ``7330123``, and ``--run`` (round 1 by default) stopped there, leaving A05–A14 unrun and
        no results file (linear lens L6, 2026-09-24).
    """
    planned = _planned(bug)
    for relpath, (_, edited) in planned.items():
        (REPO / relpath).write_text(edited, encoding="utf-8")
    return {relpath: original for relpath, (original, _) in planned.items()}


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

    Caught means a test failed: a failure line under exit 1, or under exit 2, which is how
    pytest-xdist ends a ``-x`` run at its first failure (``Interrupted: stopping after 1
    failures``), so every catch at ``--workers`` 1 or more. Missed means every test passed:
    exit 0. Anything else — a usage exit, a collection error (exit 2 under xdist, whose
    ``ERROR <module>`` line :func:`_first_failure` does not count), the timeout, or exit 1 with
    no failure line (an interpreter that never started pytest) — ran to no verdict. Any
    non-zero exit used to count as caught (seams lens S8, 2026-09-23); from then until
    2026-12-07 only exit 1 did, so a run at the default ``--workers 6`` could record no catch:
    A04, re-anchored, failed two tests in the whole suite at ``--workers 3`` and was recorded
    "NOT RUN (exit 2)".
    """
    caught = code in (1, 2) and n_failed >= 1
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
        if bug.retired:
            print(f"    RETIRED — {bug.retired}", flush=True)
            results.append(
                Result(
                    bug_id=bug.bug_id,
                    caught=False,
                    prediction=bug.prediction,
                    agreed=None,
                    first_failure=f"retired: {bug.retired}",
                    n_failed=0,
                    seconds=0.0,
                    ran=False,
                    retired=True,
                )
            )
            continue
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
    retired = [r for r in results if r.retired]
    not_run = [r for r in results if not r.ran and not r.retired]
    print(
        f"\n{sum(r.caught for r in results)}/{len(results) - len(retired)} caught; "
        f"{len(missed)} missed; {len(not_run)} did not run to a verdict; {len(retired)} retired."
    )
    for r in missed:
        print(f"  MISSED {r.bug_id}")


def main(rounds: dict[str, tuple[Bug, ...]] | None = None) -> None:
    """CLI entry point.

    ``rounds`` maps ``--round``'s ``1`` and ``2`` to their catalogues, by default this file's
    :data:`BUGS` and :data:`ROUND2`; ``all`` is the two in order. A catalogue kept beside this file
    passes its own (since 2026-12-06).
    """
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

    rounds = rounds or {"1": BUGS, "2": ROUND2}
    catalogue = {**rounds, "all": rounds["1"] + rounds["2"]}[args.round]
    if args.list or not args.run:
        for bug in catalogue:
            print(f"{bug.bug_id}  [{bug.bug_class}]  {bug.target}")
            print(f"    {bug.summary}")
            print(f"    predicted: {bug.prediction}")
            if bug.retired:
                print(f"    RETIRED: {bug.retired}")
        return
    only = {s.strip() for s in args.only.split(",") if s.strip()} or None
    run(args.workers, args.timeout, args.out, only, catalogue)


if __name__ == "__main__":
    main()
