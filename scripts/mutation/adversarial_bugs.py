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
# Runner
# ---------------------------------------------------------------------------


@dataclass
class Result:
    """One bug's outcome: whether the suite caught it, and whether that was predicted."""

    bug_id: str
    caught: bool
    prediction: str
    agreed: bool
    first_failure: str
    n_failed: int
    seconds: float
    stdout_tail: str = field(default="", repr=False)


def _apply(bug: Bug) -> dict[str, str]:
    """Apply every edit, returning the original text of each touched file."""
    originals: dict[str, str] = {}
    for relpath, old, new in bug.edits:
        path = REPO / relpath
        text = path.read_text(encoding="utf-8")
        if relpath not in originals:
            originals[relpath] = text
        if text.count(old) != 1:
            for done, original in originals.items():
                (REPO / done).write_text(original, encoding="utf-8")
            raise SystemExit(
                f"{bug.bug_id}: anchor for {relpath} matched {text.count(old)} times, "
                "expected exactly 1 — the catalogue is stale against this tree."
            )
        path.write_text(text.replace(old, new), encoding="utf-8")
    return originals


def _restore(originals: dict[str, str]) -> None:
    for relpath, text in originals.items():
        (REPO / relpath).write_text(text, encoding="utf-8")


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
    )
    return proc.returncode, proc.stdout + proc.stderr


def _first_failure(output: str) -> tuple[str, int]:
    failures = [ln for ln in output.splitlines() if ln.startswith("FAILED ")]
    if not failures:
        failures = [ln for ln in output.splitlines() if ln.startswith("ERROR ")]
    name = failures[0].split(" ", 1)[1].split(" - ")[0] if failures else ""
    return name, len(failures)


def run(workers: int, timeout: int, out_path: Path, only: set[str] | None) -> None:
    """Apply each bug in turn, run the suite, record the verdict, restore the tree."""
    results: list[Result] = []
    for bug in BUGS:
        if only and bug.bug_id not in only:
            continue
        print(f"[{bug.bug_id}] {bug.target} — {bug.summary}", flush=True)
        originals = _apply(bug)
        started = time.monotonic()
        try:
            code, output = _run_suite(workers, timeout)
        except subprocess.TimeoutExpired:
            code, output = -1, "TIMEOUT"
        finally:
            _restore(originals)
        elapsed = time.monotonic() - started
        caught = code != 0
        name, n_failed = _first_failure(output)
        res = Result(
            bug_id=bug.bug_id,
            caught=caught,
            prediction=bug.prediction,
            agreed=(bug.prediction == ("caught" if caught else "missed")),
            first_failure=name,
            n_failed=n_failed,
            seconds=round(elapsed, 1),
            stdout_tail="\n".join(output.splitlines()[-25:]),
        )
        results.append(res)
        verdict = "CAUGHT" if caught else "*** MISSED ***"
        flag = "" if res.agreed else "   (prediction wrong)"
        print(f"    {verdict} in {elapsed:.0f}s — {name or 'no failure'}{flag}", flush=True)
        out_path.write_text(
            json.dumps(
                {
                    "catalogue": [asdict(b) for b in BUGS],
                    "results": [asdict(r) for r in results],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    missed = [r for r in results if not r.caught]
    print(f"\n{len(results) - len(missed)}/{len(results)} caught; {len(missed)} missed.")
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
    ap.add_argument(
        "--out",
        type=Path,
        default=Path.home() / "gcpsig-review" / "adversarial_results.json",
        help="results land outside the repo — this is audit evidence, not a build artifact",
    )
    args = ap.parse_args()

    if args.list or not args.run:
        for bug in BUGS:
            print(f"{bug.bug_id}  [{bug.bug_class}]  {bug.target}")
            print(f"    {bug.summary}")
            print(f"    predicted: {bug.prediction}")
        return
    only = {s.strip() for s in args.only.split(",") if s.strip()} or None
    run(args.workers, args.timeout, args.out, only)


if __name__ == "__main__":
    main()
