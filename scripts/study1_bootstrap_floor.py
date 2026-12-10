r"""Re-measure the event bootstrap interval's n ≥ 8 floor under the constant tie correction.

Why this exists
---------------
``MIN_N_FOR_CI = 8`` (:mod:`gcpsig.mmd.bootstrap`) was set by amendment 2026-09-07, Decision 1,
on null coverage from above at n = 4 / 8 / 20: 27.7 / 16.0 / 7.0% uncorrected and 10.0 / 2.0 /
2.0% corrected, against a nominal 2.5%. Those corrected rates were read under the per-replicate
correction, each replicate less its own rows' trace at divisor n. The owner's decision of
2026-12-08, item 6(a), replaced it by one constant from the sample (Efron's bias correction,
amendment 2026-12-08, thirteenth entry), and [A-6]'s item 3 owes the floor a re-measurement under
it. The 2026-09-07 harness, its replicate count and its seed were never recorded. This one is, here
and in the dated entry its run is read into. It measures; it moves no cut. Whether the floor moves
is the owner's decision, as an amendment of its own.

What it measures
----------------
On null data, where every replicate's true MMD² is zero, for each n of :data:`N_GRID` against
m = 10n baselines: the share of replicates whose 95% percentile interval lies wholly above 0
(**from above**, the direction that asserts an effect) and wholly below 0 (**from below**). Three
intervals are read from the **same** 10,000 resamples of each replicate:

- ``constant``: production's, :func:`gcpsig.mmd.bootstrap.event_bootstrap_statistics`, each
  replicate less the sample's ``tr(Σ̂)/n`` at divisor n − 1. Called, not re-typed.
- ``per_replicate``: the form until 2026-12-09, each replicate less its own rows' trace at divisor
  n. :func:`per_replicate_form` is a **local reimplementation** of the pre-merge code at
  ``f2ffaa8b``, kept here only to read it beside the new one; its test holds it byte-identical to
  that commit's ``event_bootstrap_statistics``.
- ``uncorrected``: the unbiased MMD² of the resampled rows with no correction, which the same loop
  forms before it subtracts anything.

Production's replicates must be the local loop's uncorrected ones less a single constant; a run
whose two disagree by more than rounding is refused (:class:`ResampleMismatchError`), so the three forms
are read on one set of resamples or not at all. Each interval is read as
:func:`~gcpsig.mmd.bootstrap.event_bootstrap_interval` reads production's, the 2.5th and 97.5th
percentiles, at every n, the floor's own n < 8 included, where that function withholds it.

Two feature models, both synthetic; **no archive file is read**:

- ``gaussian``: independent standard normal rows at d = 1,364, the dimension of the depth-5
  signature of a 4-channel path.
- ``production``: §5.1's feature on §9's binomial null windows at the main set's geometry, the
  windows ``event_set_calibration._simulate_group`` draws at ρ = 0 (N = 30 eggs, T = 900 s,
  τ_s = 3, L = 5, every second reported), φ-weighted at each c of the registered grid
  (:data:`~gcpsig.paths.signature.LOCKED_PHI_C_GRID`), since §9 has not selected c. The windows
  are drawn once a replicate and read at every c, on the same resamples.

The numbers
-----------
:data:`N_REPLICATES` replicates a cell: 3,900, the replicate-count rule's floor for a rate read
against p₀ = 0.025 (``docs/pre_registration.md`` §6.8, "Replicate counts";
:func:`~gcpsig.controls.calibration_utils.replicates_for_cut`). B = 10,000 resamples
(``BOOTSTRAP_RESAMPLES``). The seed is :data:`SEED`, fixed here before any replicate (CLAUDE.md's
one exception for a dated measurement); every replicate's streams are spawned from it by model, n
and replicate, so a resumed run draws what an unbroken one draws.

The floor under the 2026-09-07 criterion is read off the ``constant`` column's from-above rates
(:func:`floor_under_2026_09_07`): the smallest n of the grid from which every larger n's rate is
at most the nominal 2.5%. On 2026-09-07's own three points that is 8.

Steps
-----
- ``price [--replicates K]``: times K replicates of every (model, n) cell and prints the full run's
  extrapolated core-hours.
- ``run --out DIR --workers W [--replicates N]``: every (model, n, replicate) unit not yet in
  ``DIR/rows_<model>.jsonl``, one line a unit, appended as it finishes, so a run cut short is
  resumed as it is. It refuses a tree that cannot vouch for a run and a directory holding rows of
  another commit, and checks nothing moved before it writes its provenance.
- ``summarise --out DIR [--partial]``: the tables, written once to ``DIR/summary.json`` and
  printed. It refuses a cell short of :data:`N_REPLICATES` unless ``--partial``.

Usage::

    python scripts/study1_bootstrap_floor.py price --replicates 2
    python scripts/study1_bootstrap_floor.py run --out DIR --workers 16
    python scripts/study1_bootstrap_floor.py summarise --out DIR

References
----------
- ``docs/phase3_diagnostics.md`` 2026-12-09 (this run, read).
- ``docs/amendments.md`` 2026-09-07, Decision 1 (the floor and its basis);
  ``docs/roster_power_test_2026-09-07.md`` P1; ``docs/pre_registration.md`` §6.9.5, §7.1, §6.8
  ("Replicate counts"); the amendment draft [A-6] of 2026-12-08, item 3
  (``docs/drafts/amendments_2026-12-08_A.md`` on branch ``s1-amend-drafts-a``).
- Efron, B. and Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*, ch. 10 (the
  bootstrap estimate of bias) and ch. 13 (the percentile interval).
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
  *JASA* 22, 209–212.
"""

from __future__ import annotations

import os

# One BLAS thread a worker; the job exports these too.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import multiprocessing
import sys
import time
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.controls.calibration_utils import replicates_for_cut
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import run_provenance, start_state, unmoved
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    _simulate_group,
    wilson_ci,
)
from gcpsig.mmd.bootstrap import MIN_N_FOR_CI, event_bootstrap_statistics
from gcpsig.mmd.kernels import linear_gram
from gcpsig.mmd.statistic import _off_diagonal_sum
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH, LOCKED_PHI_C_GRID
from gcpsig.supervised.phase3.run import BOOTSTRAP_RESAMPLES

#: The measurement's own seed, fixed before any replicate (CLAUDE.md: a dated measurement carries
#: its own). Every replicate's streams are spawned from it (:func:`replicate_seeds`).
SEED: Final[int] = 2026120901

#: The event counts read: the 2026-09-07 points 4, 8 and 20, and the n between them where a floor
#: could fall.
N_GRID: Final[tuple[int, ...]] = (4, 5, 6, 7, 8, 10, 12, 20)

#: Baselines an event, §4.5's ten: m = 10n.
BASELINES_PER_EVENT: Final[int] = DEFAULT_N_BASELINE_PER_EVENT

#: The nominal rate of each tail of a 95% interval, and the cut each from-above rate is read against.
NOMINAL_TAIL: Final[float] = 0.025

#: Replicates a cell: the replicate-count rule's floor at the nominal tail, 3,900.
N_REPLICATES: Final[int] = replicates_for_cut(NOMINAL_TAIL)

#: Resamples a replicate: Phase 3's interval's (§7.1, amendment 2026-11-14, second entry).
N_BOOT: Final[int] = BOOTSTRAP_RESAMPLES

#: The Gaussian model's dimension: the depth-5 signature of a 4-channel path, Σ 4ᵏ for k = 1…5.
GAUSSIAN_DIM: Final[int] = sum(4**k for k in range(1, HEADLINE_DEPTH + 1))

#: The two feature models, each with its key in the seed's spawn key.
MODELS: Final[tuple[str, ...]] = ("gaussian", "production")
_MODEL_KEY: Final[dict[str, int]] = {"gaussian": 0, "production": 1}

#: The c each model's features are read at. The Gaussian rows are read as drawn (``None``); the
#: production-shaped ones at every c §9 may select.
C_BY_MODEL: Final[dict[str, tuple[float | None, ...]]] = {
    "gaussian": (None,),
    "production": tuple(LOCKED_PHI_C_GRID),
}

#: The three corrections read from one set of resamples, in the order the tables print them.
FORMS: Final[tuple[str, ...]] = ("uncorrected", "per_replicate", "constant")

#: Amendment 2026-09-07, Decision 1: n -> (uncorrected, per-replicate corrected), from above.
RECORDED_2026_09_07: Final[dict[int, tuple[float, float]]] = {
    4: (0.277, 0.100),
    8: (0.160, 0.020),
    20: (0.070, 0.020),
}

#: Production's replicates may differ from the local loop's uncorrected ones less one constant by
#: at most this fraction of the statistics' scale: rounding, not a different resample.
_SAME_RESAMPLES_RTOL: Final[float] = 1e-9

_SUMMARY: Final[str] = "summary.json"


class ResampleMismatchError(RuntimeError):
    """Production's replicates are not the local loop's uncorrected ones less one constant."""


# ------------------------------------------------------------------------------------- the draws


def replicate_seeds(
    model: str, n: int, replicate: int
) -> tuple[np.random.SeedSequence, np.random.SeedSequence, int]:
    """Return a replicate's event stream, baseline stream and bootstrap seed.

    Spawned from ``SeedSequence(SEED, spawn_key=(model key, n, replicate))``: one replicate's
    draws depend on nothing but its own key, so the order units run in, and a resumed run, change
    nothing.
    """
    root = np.random.SeedSequence(SEED, spawn_key=(_MODEL_KEY[model], n, replicate))
    events, baselines, boot = root.spawn(3)
    return events, baselines, int(boot.generate_state(1, dtype=np.uint64)[0])


def draw_features(
    model: str,
    n: int,
    events: np.random.SeedSequence,
    baselines: np.random.SeedSequence,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return a replicate's n event rows and m = 10n baseline rows, both from the null.

    ``production``'s rows are raw (c = 1); :func:`replicate_record` weights them at each c.
    """
    m = BASELINES_PER_EVENT * n
    if model == "gaussian":
        x = np.random.default_rng(events).standard_normal((n, GAUSSIAN_DIM))
        y = np.random.default_rng(baselines).standard_normal((m, GAUSSIAN_DIM))
        return x, y
    if model == "production":
        return null_windows(n, events), null_windows(m, baselines)
    raise ValueError(f"unknown model {model!r}; expected one of {MODELS}")


def null_windows(count: int, seed_seq: np.random.SeedSequence) -> npt.NDArray[np.float64]:
    """Return ``count`` raw §5.1 features of §9's binomial null windows at the main set's geometry."""
    features, _, _ = _simulate_group(
        rho=0.0,
        n_windows=count,
        T_seconds=DEFAULT_T_SECONDS,
        n_eggs=DEFAULT_N_CAL,
        depth=HEADLINE_DEPTH,
        seed_seq=seed_seq,
        chunk_size=DEFAULT_CHUNK_SIZE,
        with_triples=False,
        sub_window_tau=SUBPATH_TAU_HEADLINE,
    )
    return np.asarray(features, dtype=np.float64)


# --------------------------------------------------------------------------- the three corrections


def per_replicate_form(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    *,
    n_boot: int,
    seed: int,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return each resample's uncorrected linear MMD², and the same less its own rows' trace.

    **A local reimplementation, not production's code**: the pre-merge
    ``event_bootstrap_statistics`` and ``_resampled_statistics`` at ``f2ffaa8b``, kept to read the
    retired correction beside the constant one. The same sums, in the same order, on the same
    ``default_rng(seed)`` draws, so the second array is that commit's output to the bit (pinned by
    its test against the commit's own module); the first is the same loop's value before its
    correction, ``term_xx + term_yy − term_xy``. Replicate ``b``'s correction is the trace of its
    resampled rows' covariance at divisor n, over n: ``(cᵀdiag(G)/n − cᵀGc/n²)/n``.
    """
    x = np.asarray(event_features, dtype=np.float64)
    y = np.asarray(baseline_features, dtype=np.float64)
    m, n = y.shape[0], x.shape[0]
    gram = x @ x.T
    diagonal = np.diag(gram).copy()
    cross = x @ y.sum(axis=0)
    term_yy = _off_diagonal_sum(linear_gram(y, y)) / (m * (m - 1))
    rng = np.random.default_rng(seed)
    uncorrected = np.empty(n_boot, dtype=np.float64)
    corrected = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        counts = np.bincount(rng.integers(0, n, size=n), minlength=n).astype(np.float64)
        quad = float(counts @ gram @ counts)
        diag_sum = float(counts @ diagonal)
        term_xx = (quad - diag_sum) / (n * (n - 1))
        term_xy = 2.0 * float(counts @ cross) / (n * m)
        bias = (diag_sum / n - quad / n**2) / n
        uncorrected[b] = term_xx + term_yy - term_xy
        corrected[b] = term_xx + term_yy - term_xy - bias
    return uncorrected, corrected


def same_resamples_shift(
    uncorrected: npt.NDArray[np.float64], constant: npt.NDArray[np.float64]
) -> float:
    """Return the one constant production took from every replicate, refusing any other relation.

    Production's replicates are the uncorrected ones less the sample's tie shift. On the same
    resamples their difference is that one number to rounding; on different resamples it varies
    by the bootstrap distribution's own spread.

    Raises
    ------
    ResampleMismatchError
        If the difference varies by more than :data:`_SAME_RESAMPLES_RTOL` of the statistics'
        scale, or the two arrays differ in length.
    """
    if uncorrected.shape != constant.shape:
        raise ResampleMismatchError(f"{uncorrected.shape} replicates against {constant.shape}")
    diff = uncorrected - constant
    scale = float(np.max(np.abs(uncorrected))) + float(np.max(np.abs(constant)))
    spread = float(diff.max() - diff.min())
    if not spread <= _SAME_RESAMPLES_RTOL * scale:
        raise ResampleMismatchError(
            f"production's replicates are not the local uncorrected ones less one constant: the "
            f"difference spreads {spread:.3e} on a scale of {scale:.3e}"
        )
    return float(diff.mean())


def percentile_interval(stats: npt.NDArray[np.float64]) -> tuple[float, float]:
    """Return the 95% percentile interval, read as ``event_bootstrap_interval`` reads it."""
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def read_intervals(
    event_features: npt.NDArray[np.float64],
    baseline_features: npt.NDArray[np.float64],
    *,
    n_boot: int,
    seed: int,
) -> dict[str, Any]:
    """Return the three forms' intervals on one set of resamples, and the constant between them."""
    constant = event_bootstrap_statistics(
        event_features, baseline_features, n_boot=n_boot, seed=seed
    )
    uncorrected, per_replicate = per_replicate_form(
        event_features, baseline_features, n_boot=n_boot, seed=seed
    )
    shift = same_resamples_shift(uncorrected, constant)
    stats = {"uncorrected": uncorrected, "per_replicate": per_replicate, "constant": constant}
    return {"shift": shift, **{form: list(percentile_interval(stats[form])) for form in FORMS}}


def replicate_record(model: str, n: int, replicate: int, *, n_boot: int = N_BOOT) -> dict[str, Any]:
    """Return one (model, n, replicate) unit's record: its intervals at each of its model's c."""
    started = time.process_time()
    events, baselines, boot_seed = replicate_seeds(model, n, replicate)
    x_raw, y_raw = draw_features(model, n, events, baselines)
    readings = []
    for c in C_BY_MODEL[model]:
        if c is None:
            x, y = x_raw, y_raw
        else:
            x = phi_weight(x_raw, c=c, depth=HEADLINE_DEPTH)
            y = phi_weight(y_raw, c=c, depth=HEADLINE_DEPTH)
        readings.append({"c": c, **read_intervals(x, y, n_boot=n_boot, seed=boot_seed)})
    return {
        "model": model,
        "n": n,
        "m": BASELINES_PER_EVENT * n,
        "replicate": replicate,
        "n_boot": n_boot,
        "boot_seed": boot_seed,
        "readings": readings,
        "cpu_s": time.process_time() - started,
    }


# ------------------------------------------------------------------------------------------ run


Unit = tuple[str, int, int]


def plan(replicates: int, models: Sequence[str] = MODELS) -> list[Unit]:
    """Every (model, n, replicate) unit, replicate-major so a run cut short covers every cell."""
    return [(model, n, r) for r in range(replicates) for model in models for n in N_GRID]


def rows_path(out: Path, model: str) -> Path:
    """Return the file a model's records are appended to."""
    return out / f"rows_{model}.jsonl"


def load_rows(path: Path, *, repair: bool = False) -> list[dict[str, Any]]:
    """Return a rows file's records, leaving out a last line a killed run left half-written.

    With ``repair`` the half-written line is also cut from the file, as ``run`` does before it
    appends; ``summarise`` reads without writing, so a run in progress is never cut under.

    Raises
    ------
    ValueError
        If a line other than the last does not parse.
    """
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    rows: list[dict[str, Any]] = []
    for i, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            if i != len(lines) - 1:
                raise ValueError(f"{path}: line {i + 1} of {len(lines)} does not parse") from None
            if repair:
                path.write_text("".join(f"{ln}\n" for ln in lines[:-1]), encoding="utf-8")
    return rows


def _unit(unit: Unit, n_boot: int = N_BOOT) -> dict[str, Any]:
    model, n, replicate = unit
    return replicate_record(model, n, replicate, n_boot=n_boot)


def run(
    out: Path,
    *,
    workers: int,
    replicates: int,
    commit: str,
    models: Sequence[str] = MODELS,
    n_boot: int = N_BOOT,
) -> int:
    """Run every unit of the plan not yet recorded under ``out``; return how many ran.

    ``models`` and ``n_boot`` other than the defaults are for tests; ``summarise`` refuses a
    record at any other ``n_boot`` unless read as partial.

    Raises
    ------
    RuntimeError
        If ``out`` holds rows of another commit.
    """
    out.mkdir(parents=True, exist_ok=True)
    done: set[Unit] = set()
    for model in MODELS:
        for row in load_rows(rows_path(out, model), repair=True):
            if row.get("commit") != commit:
                raise RuntimeError(
                    f"{rows_path(out, model)} holds rows of commit {row.get('commit')}, not "
                    f"{commit}: one directory, one commit"
                )
            done.add((row["model"], int(row["n"]), int(row["replicate"])))
    todo = [u for u in plan(replicates, models) if u not in done]
    print(f"{len(done)} units recorded, {len(todo)} to run on {workers} workers", flush=True)
    ran = 0
    # The pool first: its workers are forked before any rows file is open.
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        files = {model: rows_path(out, model).open("a", encoding="utf-8") for model in MODELS}
        try:
            for record in pool.imap_unordered(partial(_unit, n_boot=n_boot), todo, chunksize=1):
                record["commit"] = commit
                handle = files[record["model"]]
                handle.write(json.dumps(record) + "\n")
                handle.flush()
                ran += 1
                if ran % 500 == 0:
                    print(f"{ran} of {len(todo)} units", flush=True)
        finally:
            for handle in files.values():
                handle.close()
    return ran


# ------------------------------------------------------------------------------------ summarise


def floor_under_2026_09_07(
    rates: Mapping[int, float], *, nominal: float = NOMINAL_TAIL
) -> int | None:
    """Return the smallest n from which every larger n's from-above rate is at most ``nominal``.

    Amendment 2026-09-07's reading: n = 4's 10.0% left "no interval there honest", n = 8's and
    n = 20's 2.0% did, so the floor was 8. ``None`` when the largest n's rate is above the nominal.
    """
    floor: int | None = None
    for n in sorted(rates, reverse=True):
        if rates[n] > nominal:
            break
        floor = n
    return floor


def first_at_or_below(rates: Mapping[int, float], *, nominal: float = NOMINAL_TAIL) -> int | None:
    """Return the smallest n whose from-above rate is at most ``nominal``, larger n unread."""
    below = [n for n in sorted(rates) if rates[n] <= nominal]
    return below[0] if below else None


def _rate(k: int, total: int) -> dict[str, Any]:
    lo, hi = wilson_ci(k, total)
    return {"k": k, "rate": k / total, "wilson95": [lo, hi]}


def summarise(rows: Iterable[Mapping[str, Any]], *, partial: bool = False) -> dict[str, Any]:
    """Return every cell's from-above and from-below rates, each form's floor, and the cost.

    Raises
    ------
    ValueError
        If a (model, n) cell holds a replicate twice, or, unless ``partial``, holds other than
        replicates 0 to :data:`N_REPLICATES` − 1, or a record read at other than :data:`N_BOOT`
        resamples.
    """
    seen: dict[tuple[str, int], set[int]] = {}
    lows: dict[tuple[str, float | None, int], dict[str, list[tuple[float, float]]]] = {}
    cpu_s = 0.0
    commits: set[str] = set()
    for row in rows:
        model, n, r = str(row["model"]), int(row["n"]), int(row["replicate"])
        reps = seen.setdefault((model, n), set())
        if r in reps:
            raise ValueError(f"{model} n = {n}: replicate {r} recorded twice")
        reps.add(r)
        if not partial and int(row["n_boot"]) != N_BOOT:
            raise ValueError(f"{model} n = {n}: replicate {r} read {row['n_boot']} resamples")
        cpu_s += float(row["cpu_s"])
        commits.add(str(row.get("commit")))
        for reading in row["readings"]:
            cell = lows.setdefault((model, reading["c"], n), {f: [] for f in FORMS})
            for form in FORMS:
                lo, hi = reading[form]
                cell[form].append((float(lo), float(hi)))
    if not partial:
        for model in MODELS:
            for n in N_GRID:
                if seen.get((model, n)) != set(range(N_REPLICATES)):
                    have = len(seen.get((model, n), set()))
                    raise ValueError(
                        f"{model} n = {n}: {have} replicates, not 0 to {N_REPLICATES - 1}"
                    )
    cells: list[dict[str, Any]] = []
    for (model, c, n), forms in sorted(
        lows.items(), key=lambda kv: (kv[0][0], -1.0 if kv[0][1] is None else kv[0][1], kv[0][2])
    ):
        total = len(forms["constant"])
        cells.append(
            {
                "model": model,
                "c": c,
                "n": n,
                "m": BASELINES_PER_EVENT * n,
                "replicates": total,
                **{
                    form: {
                        "above": _rate(sum(lo > 0.0 for lo, _ in forms[form]), total),
                        "below": _rate(sum(hi < 0.0 for _, hi in forms[form]), total),
                    }
                    for form in FORMS
                },
            }
        )
    floors: list[dict[str, Any]] = []
    for model in MODELS:
        for c in C_BY_MODEL[model]:
            mine = [x for x in cells if x["model"] == model and x["c"] == c]
            if not mine:
                continue
            for form in FORMS:
                rates = {int(x["n"]): float(x[form]["above"]["rate"]) for x in mine}
                floors.append(
                    {
                        "model": model,
                        "c": c,
                        "form": form,
                        "floor_2026_09_07": floor_under_2026_09_07(rates),
                        "first_at_or_below": first_at_or_below(rates),
                    }
                )
    return {
        "measurement": "event bootstrap floor under the constant tie correction (2026-12-09)",
        "seed": SEED,
        "n_grid": list(N_GRID),
        "baselines_per_event": BASELINES_PER_EVENT,
        "n_boot": N_BOOT,
        "replicates_per_cell": N_REPLICATES,
        "nominal_tail": NOMINAL_TAIL,
        "gaussian_dim": GAUSSIAN_DIM,
        "production_geometry": {
            "n_eggs": DEFAULT_N_CAL,
            "T_seconds": DEFAULT_T_SECONDS,
            "tau_s": SUBPATH_TAU_HEADLINE,
            "depth": HEADLINE_DEPTH,
            "c_grid": list(LOCKED_PHI_C_GRID),
        },
        "min_n_for_ci_in_force": MIN_N_FOR_CI,
        "recorded_2026_09_07": {
            str(n): {"uncorrected": a, "per_replicate": b}
            for n, (a, b) in RECORDED_2026_09_07.items()
        },
        "partial": partial,
        "commits": sorted(commits),
        "cpu_core_hours": cpu_s / 3600.0,
        "cells": cells,
        "floors": floors,
    }


def _pct(x: float) -> str:
    return f"{100 * x:.2f}"


def tables(summary: Mapping[str, Any]) -> str:
    """Return the summary's cells as Markdown: a table a (model, c), rates and Wilson intervals in %."""
    out = []
    groups: dict[tuple[str, Any], list[Mapping[str, Any]]] = {}
    for cell in summary["cells"]:
        groups.setdefault((cell["model"], cell["c"]), []).append(cell)
    for (model, c), cells in groups.items():
        out.append(f"\n{model}" + ("" if c is None else f", c = {c}") + "\n")
        out.append(
            "| n | m | reps | "
            + " | ".join(f"{f} above | {f} below" for f in FORMS)
            + " |\n|"
            + "---|" * (3 + 2 * len(FORMS))
        )
        for cell in cells:
            parts = [str(cell["n"]), str(cell["m"]), str(cell["replicates"])]
            for form in FORMS:
                for side in ("above", "below"):
                    r = cell[form][side]
                    lo, hi = r["wilson95"]
                    parts.append(f"{_pct(r['rate'])} [{_pct(lo)}, {_pct(hi)}]")
            out.append("| " + " | ".join(parts) + " |")
    out.append("\nfloors (from-above rate at most the nominal 2.5%)\n")
    out.append("| model | c | form | 2026-09-07 criterion | first n at or below |")
    out.append("|---|---|---|---|---|")
    for f in summary["floors"]:
        out.append(
            f"| {f['model']} | {f['c']} | {f['form']} | {f['floor_2026_09_07']} | "
            f"{f['first_at_or_below']} |"
        )
    out.append(f"\ncore-hours of work: {summary['cpu_core_hours']:.2f}")
    return "\n".join(out)


# ---------------------------------------------------------------------------------------- price


def price(replicates: int) -> dict[str, Any]:
    """Time ``replicates`` units of every (model, n) cell; extrapolate the run's core-hours."""
    cells: dict[str, float] = {}
    total = 0.0
    for model in MODELS:
        for n in N_GRID:
            start = time.perf_counter()
            for r in range(replicates):
                replicate_record(model, n, r)
            per_unit = (time.perf_counter() - start) / replicates
            cells[f"{model} n={n}"] = per_unit
            total += per_unit * N_REPLICATES
            print(f"{model} n = {n}: {per_unit:.2f} s a unit", flush=True)
    return {"seconds_a_unit": cells, "core_hours": total / 3600.0, "replicates_timed": replicates}


# ------------------------------------------------------------------------------------------ CLI


def main(argv: Sequence[str] | None = None) -> int:
    """Run one step; return the exit status, 1 for a refusal."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="step", required=True)
    p_price = sub.add_parser("price")
    p_price.add_argument("--replicates", type=int, default=2)
    p_run = sub.add_parser("run")
    p_run.add_argument("--out", type=Path, required=True)
    p_run.add_argument("--workers", type=int, required=True)
    p_run.add_argument("--replicates", type=int, default=N_REPLICATES)
    p_sum = sub.add_parser("summarise")
    p_sum.add_argument("--out", type=Path, required=True)
    p_sum.add_argument("--partial", action="store_true")
    args = parser.parse_args(argv)

    if args.step == "price":
        print(json.dumps(price(args.replicates), indent=2))
        return 0
    if args.step == "run":
        if args.workers < 1 or not 1 <= args.replicates <= N_REPLICATES:
            print(f"refused: workers {args.workers}, replicates {args.replicates}", file=sys.stderr)
            return 1
        driver = Path(__file__)
        try:
            commit = start_state(driver)
        except RuntimeError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        started = datetime.now(timezone.utc)
        clock = time.perf_counter()
        ran = run(args.out, workers=args.workers, replicates=args.replicates, commit=commit)
        try:
            unmoved(commit, driver)
        except RuntimeError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        record = {
            "units_run": ran,
            "replicates": args.replicates,
            **run_provenance(
                started=started,
                wall_s=time.perf_counter() - clock,
                workers=args.workers,
                git_head=commit,
            ),
        }
        stamp = started.strftime("%Y%m%dT%H%M%SZ")
        write_exclusive(args.out / f"run_{stamp}.json", json.dumps(record, indent=2).encode())
        return 0
    rows = [row for model in MODELS for row in load_rows(rows_path(args.out, model))]
    try:
        summary = summarise(rows, partial=args.partial)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    name = _SUMMARY if not args.partial else "summary_partial.json"
    path = args.out / name
    if args.partial:
        path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    else:
        write_exclusive(path, json.dumps(summary, indent=2).encode())
    print(tables(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
