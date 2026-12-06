"""The era check's two engine changes at production scale, before against after: a dated measurement.

A dated measurement (``docs/phase6_diagnostics.md`` 2026-12-06, second entry;
``docs/optimization_ledger.md`` rows 25 and 26). The owner decided on 2026-12-06 that §7.8-D2's era
check, in the real check and in §9.5's calibration of E, builds each window's feature at depth 5
without the whole-window echo (lever ii) and scores Test A by sufficient sums (lever i), and that
(i) is measured against Test A's p-values at production geometry before any §9.5 replicate
(``docs/preregistration_design_notes.md`` 2026-12-06, fifth entry, item 3). This runs on synthetic
data only. It is not a §9.5 replicate: it draws no §9.5 placement, reads no P(adopt) and selects
nothing.

**Before and after.** "After" is the tree this runs from. "Before" is
``gcpsig.supervised.phase3.features``, ``gcpsig.controls.era_freeze`` and
``gcpsig.controls.runners.era_check`` as they stood at :data:`BEFORE`, read from git by the job
(``--before-dir``) and executed as modules of their own, the old ``era_freeze`` bound to the old
``contrast_features``. So the before features are the old ``epoch_replicate`` verbatim (depth 6
and the echo, read at depth 5), and the before p is the old ``epoch_replicate_p`` verbatim
(``run_test_a_on_features``, three Grams rebuilt a draw).

**The synthetic archive.** §9.5's own (:class:`gcpsig.controls.runners.e_calibration.
TrialArchive`, clean at ``a = 0`` and planted at ``a = 1``) on a coverage of the main set's span
(:class:`~gcpsig.controls.runners.e_calibration.Coverage`): 28 eggs from the first day, 37 more
joining across 2000–2007, so 65 by 2008; on 600 seeded gap days, one to five eggs each absent for
30 s to 2 h, and on half of them every egg absent for 3 to 60 s, so a window there has unreported
seconds, no echo and fewer complete sub-paths. A quarter of the windows start at a gap.

**Part A, lever (ii), and both levers end to end** (:func:`part_a`): 200 replicates on each
archive, at §9.5's E = 4 geometry: four epochs of 147, 127, 121 and 73 events (468), each event at
T = 900 s within its quarter of the span with ten baselines anywhere in it (5% of events six to
nine), τ_s = 3. Each epoch's replicate is built before and after; the event and baseline arrays
must be equal bit for bit. Its Test A p at c = 0.5 and B = 10,000, on the era check's permutation
seeds under :data:`MEASUREMENT_SEED`, is computed by the new engine on both feature sets, and on
the first :data:`PART_A_PRODUCTION` replicates also by the old ``epoch_replicate_p`` on the
before features: before (old features, old engine) against after (new features, new engine). The
summary composes each archive's verdict from the 200 p-values an epoch both ways.

**Part B, lever (i)** (:func:`part_b`): Test A's p by production's engine
(``run_test_a_on_features``) and by the new (``era_check.epoch_replicate_p``) on the same
features, seed and B = 10,000, at epoch sizes from the E = 1 epoch (468 events, 4,680 baselines)
down to the merge floor's (2 events, 8 baselines: C(10, 2) = 45 labelings), :data:`GEOMETRIES`,
c cycling over 0.5, 1 and 3. For each draw: the sum form's value (the engine with its band at
zero), the guarded engine's, production's; the largest difference in ULPs, relative and against
the band's scale; the comparisons with the observed statistic that flip; the draws the band handed
back; and the p each way.

**Seed.** :data:`MEASUREMENT_SEED`, fixed here before any replicate, recorded with the result. It is
not ``RNG_SEED``: a dated measurement carries its own (``CLAUDE.md``, amendment 2026-10-08).

**Output:** one JSON per unit under ``OUT/units`` (resumable; a unit recorded is skipped), and
``summary`` writes ``OUT/summary.json``. ``summary`` exits 1 if any feature array differs or any p
differs between engines.

Run single-threaded (one BLAS thread), as the era check's jobs run:
``scripts/hpc/bench/study1_era_engine_vanda.pbs``.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import multiprocessing
import platform
import resource
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt

import gcpsig.mmd.permutation as pm
from gcpsig.config import MAIN_SET
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners import e_calibration as ec
from gcpsig.controls.runners import era_check as era
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.paths.features import N_CHANNELS, SUBPATH_TAU_HEADLINE, phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.supervised.test_a import run_test_a_on_features

#: The measurement's own seed, fixed before any replicate.
MEASUREMENT_SEED: Final[int] = 2026120622
#: The commit whose modules are "before": the merge preceding the two levers (d56e1b01's parent).
BEFORE: Final[str] = "9dec75c7877ac423fbc636e653348f2a9f6e208c"
B: Final[int] = 10_000
T: Final[int] = 900
TAU: Final[int] = SUBPATH_TAU_HEADLINE
REASON: Final[str] = "a dated measurement of the era check's engines at its own seed"
#: Part A: §9.5's E = 4 epoch sizes on the draft geometry (design note §3), c and replicate counts.
PART_A_EPOCHS: Final[tuple[int, ...]] = (147, 127, 121, 73)
PART_A_C: Final[float] = 0.5
PART_A_REPLICATES: Final[int] = 200
PART_A_PRODUCTION: Final[int] = 20
#: Part B: (events, baselines an event, replicates). The first is the E = 1 epoch; the last the
#: merge floor's 45 labelings.
GEOMETRIES: Final[tuple[tuple[int, int, int], ...]] = (
    (468, 10, 20),
    (147, 10, 30),
    (73, 10, 30),
    (34, 10, 30),
    (17, 10, 30),
    (5, 10, 30),
    (3, 10, 30),
    (2, 10, 30),
    (2, 4, 30),
)
PART_B_C: Final[tuple[float, ...]] = (0.5, 1.0, 3.0)
#: The synthetic coverage.
EGGS: Final[tuple[int, ...]] = tuple(range(3001, 3066))
FIRST_EGGS: Final[int] = 28
GAP_DAYS: Final[int] = 600
PLANTED: Final[float] = 1.0

SPAN_FIRST = datetime(MAIN_SET[0].year, MAIN_SET[0].month, MAIN_SET[0].day, tzinfo=UTC)
SPAN_END = datetime(MAIN_SET[1].year, MAIN_SET[1].month, MAIN_SET[1].day, tzinfo=UTC) + timedelta(
    days=1
)
LO, HI = int(SPAN_FIRST.timestamp()), int(SPAN_END.timestamp())


def _rng(*parts: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence(MEASUREMENT_SEED, spawn_key=parts))


# ----------------------------------------------------------------------------------- the archive


def _subtract(
    intervals: list[tuple[int, int]], blocks: Sequence[tuple[int, int]]
) -> list[tuple[int, int]]:
    out = intervals
    for a, b in sorted(blocks):
        nxt: list[tuple[int, int]] = []
        for lo, hi in out:
            if b <= lo or a >= hi:
                nxt.append((lo, hi))
                continue
            if lo < a:
                nxt.append((lo, a))
            if b < hi:
                nxt.append((b, hi))
        out = nxt
    return out


def build_coverage() -> tuple[ec.Coverage, list[tuple[int, int]]]:
    """Return the coverage and every gap block (start, end), each a Unix-second half-open span."""
    rng = _rng(0)
    join = dict.fromkeys(EGGS[:FIRST_EGGS], LO)
    late = sorted(
        int(x) for x in rng.integers(LO, int(datetime(2008, 1, 1, tzinfo=UTC).timestamp()), 37)
    )
    join.update(zip(EGGS[FIRST_EGGS:], late, strict=True))
    days = rng.choice((HI - LO) // 86_400, size=GAP_DAYS, replace=False)
    egg_blocks: dict[int, list[tuple[int, int]]] = {e: [] for e in EGGS}
    gaps: list[tuple[int, int]] = []
    for d in sorted(int(x) for x in days):
        day0 = LO + d * 86_400
        for egg in rng.choice(EGGS, size=int(rng.integers(1, 6)), replace=False):
            a = day0 + int(rng.integers(0, 86_400 - 7_200))
            b = a + int(rng.integers(30, 7_201))
            egg_blocks[int(egg)].append((a, b))
            gaps.append((a, b))
        if rng.random() < 0.5:
            a = day0 + int(rng.integers(0, 86_400 - 60))
            b = a + int(rng.integers(3, 61))
            for egg in EGGS:
                egg_blocks[egg].append((a, b))
            gaps.append((a, b))
    intervals = {e: tuple(_subtract([(join[e], HI)], egg_blocks[e])) for e in EGGS if join[e] < HI}
    return ec.Coverage(MAIN_SET[0], MAIN_SET[1], intervals), sorted(gaps)


def archive_key() -> tuple[int, int]:
    """Return the two archives' Philox key, the measurement's own."""
    words = np.random.SeedSequence(MEASUREMENT_SEED, spawn_key=(2,)).generate_state(2, np.uint64)
    return int(words[0]), int(words[1])


# ----------------------------------------------------------------------------------- placements


def _start(rng: np.random.Generator, lo: int, hi: int, gaps: Sequence[tuple[int, int]]) -> int:
    """Return a window start in ``[lo, hi − T]``: a quarter of the time at a gap in range."""
    near = [g for g in gaps if lo + T <= g[0] and g[1] <= hi - T]
    if near and rng.random() < 0.25:
        a, b = near[int(rng.integers(0, len(near)))]
        return int(rng.integers(a - T + 1, b))
    return int(rng.integers(lo, hi - T))


def _when(t: int) -> datetime:
    return datetime.fromtimestamp(t, UTC)


def epoch_record(
    rng: np.random.Generator,
    n_events: int,
    per_event: int,
    event_span: tuple[int, int],
    gaps: Sequence[tuple[int, int]],
    replicate: int,
    first_id: int,
    shortfall: bool,
) -> dict[str, Any]:
    """One epoch's placement record: its events in ``event_span``, baselines in the main set."""
    planned, matched = [], []
    for k in range(n_events):
        s = _start(rng, event_span[0], event_span[1], gaps)
        count = per_event
        if shortfall and rng.random() < 0.05:
            count = int(rng.integers(6, per_event)) if per_event > 6 else per_event
        starts = sorted(_start(rng, LO, HI, gaps) for _ in range(count))
        planned.append(
            PlannedWindow(
                event_id=first_id + k,
                duration_seconds=T,
                t_start=_when(s),
                sample_set="main",
                sub_duration=False,
                include_rejected=False,
            )
        )
        matched.append(
            MatchedWindow(
                window_start=_when(s),
                duration_seconds=T,
                tau=TAU,
                baselines=tuple(_when(b) for b in starts),
                pool_size=count,
                pool_size_without_coverage=count,
                pool_size_without_share=count,
            )
        )
    return ec.sizing_record(replicate, planned, matched)


# ---------------------------------------------------------------------------------- the modules


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_W: dict[str, Any] = {}


def _init(before_dir: str) -> None:
    """Load the before modules and build the archives (once a process, before the fork)."""
    if _W:
        return
    d = Path(before_dir)
    old_features = _load("features_before", d / "features.py")
    old_ef = _load("era_freeze_before", d / "era_freeze.py")
    old_era = _load("era_check_before", d / "era_check.py")
    contrasts: list[Any] = []

    def spy(*a: Any, **k: Any) -> Any:
        c = old_features.contrast_features(*a, **k)
        contrasts.append(c)
        return c

    old_ef.contrast_features = spy  # type: ignore[attr-defined]
    coverage, gaps = build_coverage()
    index = coverage.index()
    key = archive_key()
    _W.update(
        old_ef=old_ef,
        old_era=old_era,
        contrasts=contrasts,
        gaps=gaps,
        index=index,
        archives={
            "clean": ec.TrialArchive(index, key, magnitude=0.0),
            "planted": ec.TrialArchive(index, key, magnitude=PLANTED),
        },
    )


def _peak_gb() -> float:
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024**2


# ------------------------------------------------------------------------------------- part A


def part_a(archive: str, replicate: int) -> dict[str, Any]:
    """One replicate of the E = 4 geometry on one archive, before against after."""
    arch = _W["archives"][archive]
    rng = _rng(1, replicate)  # the same placements on both archives
    quarter = (HI - LO) // len(PART_A_EPOCHS)
    epochs: list[dict[str, Any]] = []
    first = 0
    for k, n in enumerate(PART_A_EPOCHS):
        span = (LO + k * quarter, LO + (k + 1) * quarter)
        record = epoch_record(rng, n, 10, span, _W["gaps"], replicate, first, shortfall=True)
        first += n
        label = f"e{k:02d}"
        contrast = ef.placement_contrast(record)
        starts = [w.t_start for w, _ in contrast] + [b for _, m in contrast for b in m.baselines]
        t0 = time.perf_counter()
        for s in starts:
            arch.window(s, T)
        gen_s = time.perf_counter() - t0
        t0 = time.perf_counter()
        after = ef.epoch_replicate(None, record, window_of=arch.window)
        after_s = time.perf_counter() - t0
        _W["contrasts"].clear()
        t0 = time.perf_counter()
        before = _W["old_ef"].epoch_replicate(None, record, window_of=arch.window)
        before_s = time.perf_counter() - t0
        (old_contrast,) = _W["contrasts"]
        era.check_epoch_replicate(after, where=label, n_events=n)
        same = {
            side: bool(
                np.array_equal(getattr(before, side), getattr(after, side))
                and getattr(before, side).shape == getattr(after, side).shape
                and np.ascontiguousarray(getattr(before, side)).tobytes()
                == np.ascontiguousarray(getattr(after, side)).tobytes()
            )
            for side in ("event_features", "baseline_features")
        }
        kw: dict[str, Any] = {
            "epoch": label,
            "replicate": replicate,
            "c_phi": PART_A_C,
            "B": B,
            "seed": MEASUREMENT_SEED,
            "exploratory_reason": REASON,
        }
        t0 = time.perf_counter()
        p_after = era.epoch_replicate_p(after, **kw)
        engine_s = time.perf_counter() - t0
        p_before_new = era.epoch_replicate_p(before, **kw)
        row: dict[str, Any] = {
            "epoch": label,
            "n_events": n,
            "n_baselines": len(after.baseline_features),
            "windows": len(starts),
            "windows_unreported": len(starts)
            - len(old_contrast.echo_event_rows)
            - len(old_contrast.echo_baseline_rows),
            "equal": same,
            "gen_s": gen_s,
            "after_s": after_s,
            "before_s": before_s,
            "engine_s": engine_s,
            "p_after": p_after,
            "p_before_new_engine": p_before_new,
        }
        if replicate < PART_A_PRODUCTION:
            t0 = time.perf_counter()
            row["p_before_production"] = float(_W["old_era"].epoch_replicate_p(before, **kw))
            row["production_s"] = time.perf_counter() - t0
        epochs.append(row)
    return {"part": "A", "archive": archive, "replicate": replicate, "epochs": epochs}


# ------------------------------------------------------------------------------------- part B


@contextmanager
def _band(guard: float) -> Iterator[list[int]]:
    """Run the engine with its guard at ``guard``, counting the draws it hands back."""
    calls: list[int] = []
    names = vars(pm)  # the engine's module globals, which it reads at each call
    original_guard, original_stat = names["SUM_ENGINE_GUARD"], names["linear_mmd_squared"]

    def counted(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
        calls.append(1)
        return float(original_stat(x, y))

    names["SUM_ENGINE_GUARD"], names["linear_mmd_squared"] = guard, counted
    try:
        yield calls
    finally:
        names["SUM_ENGINE_GUARD"], names["linear_mmd_squared"] = original_guard, original_stat


def _draw_scales(
    x: npt.NDArray[np.float64], y: npt.NDArray[np.float64], seed: int
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.bool_]]:
    """Each draw's band scale S, and whether it redraws the observed partition, replayed.

    A redraw (the event group's rows are rows 0 … n − 1 in some order) ties the observed statistic
    in exact arithmetic. The rows are distinct windows, so no other draw does.
    """
    n, m = len(x), len(y)
    z = np.vstack([x, y])
    norms = np.sqrt(np.einsum("ij,ij->i", z, z))
    r_pool = float(norms.sum())
    rng = pm._resolve_rng(seed, n, m)
    idx = np.arange(n + m)
    out = np.empty(B)
    redraw = np.zeros(B, dtype=bool)
    for b in range(B):
        rng.shuffle(idx)
        rx = float(norms[idx[:n]].sum())
        ry = max(r_pool - rx, 0.0)
        out[b] = rx * rx / (n * (n - 1)) + ry * ry / (m * (m - 1)) + 2.0 * rx * ry / (n * m)
        redraw[b] = int(idx[:n].max()) < n
    return out, redraw


def part_b(geometry: int, replicate: int) -> dict[str, Any]:
    """One replicate of one Part B geometry: production's Test A against the era check's."""
    n, per_event, _ = GEOMETRIES[geometry]
    archive = ("clean", "planted")[replicate % 2]
    c = PART_B_C[replicate % len(PART_B_C)]
    arch = _W["archives"][archive]
    rng = _rng(3, geometry, replicate)
    record = epoch_record(
        rng, n, per_event, (LO, HI), _W["gaps"], replicate, 0, shortfall=per_event == 10
    )
    label = f"g{geometry:02d}"
    rep = ef.epoch_replicate(None, record, window_of=arch.window)
    era.check_epoch_replicate(rep, where=label, n_events=n)
    seed = era.era_check_seed(label, replicate, seed=MEASUREMENT_SEED)
    x_w = phi_weight(rep.event_features, c=c, n_channels=N_CHANNELS, depth=HEADLINE_DEPTH)
    y_w = phi_weight(rep.baseline_features, c=c, n_channels=N_CHANNELS, depth=HEADLINE_DEPTH)
    t0 = time.perf_counter()
    p_new = era.epoch_replicate_p(
        rep,
        epoch=label,
        replicate=replicate,
        c_phi=c,
        B=B,
        seed=MEASUREMENT_SEED,
        exploratory_reason=REASON,
    )
    new_s = time.perf_counter() - t0
    with _band(pm.SUM_ENGINE_GUARD) as calls:
        guarded = pm.linear_sum_permutation_test(x_w, y_w, B, seed=seed)
    handed_back = len(calls) - 1  # the observed statistic is one call
    with _band(0.0) as calls_zero:
        sums = pm.linear_sum_permutation_test(x_w, y_w, B, seed=seed)
    t0 = time.perf_counter()
    prod = run_test_a_on_features(
        rep.event_features,
        rep.baseline_features,
        depth=HEADLINE_DEPTH,
        T_seconds=T,
        c_phi=c,
        kernel="linear",
        B=B,
        seed=seed,
        exploratory_reason=REASON,
    )
    production_s = time.perf_counter() - t0
    scale, redraw = _draw_scales(x_w, y_w, seed)
    d = len(x_w[0])
    band = pm.SUM_ENGINE_GUARD * pm._UNIT_ROUNDOFF * (d + 2 * (len(x_w) + len(y_w)) + 64) * scale
    obs = prod.mmd_squared
    pd_, sd_, gd_ = (
        prod.permutation_distribution,
        sums.permutation_distribution,
        guarded.permutation_distribution,
    )
    delta = np.abs(sd_ - pd_)
    nonzero = pd_ != 0.0
    gap = np.abs(pd_ - obs)
    tied = gap == 0.0
    distinct = ~redraw
    return {
        "part": "B",
        "geometry": geometry,
        "replicate": replicate,
        "n_events": n,
        "n_baselines": len(y_w),
        "archive": archive,
        "c_phi": c,
        "p_production": prod.p_value,
        "p_new": p_new,
        "p_engine_guarded": guarded.p_value,
        "p_sum_form_unguarded": sums.p_value,
        "observed_equal": bool(guarded.observed == prod.mmd_squared == sums.observed),
        "draws_handed_back": handed_back,
        "draws_handed_back_unguarded": len(calls_zero) - 1,
        "flips_sum_form": int(np.sum((sd_ >= obs) != (pd_ >= obs))),
        "flips_guarded": int(np.sum((gd_ >= obs) != (pd_ >= obs))),
        "max_abs_delta": float(delta.max()),
        "max_rel_delta": float((delta[nonzero] / np.abs(pd_[nonzero])).max())
        if nonzero.any()
        else 0.0,
        "max_ulps": float((delta / np.spacing(np.abs(pd_))).max()),
        "max_delta_over_band": float((delta / band).max()),
        "max_delta_over_scale": float((delta / scale).max()),
        "redraws_of_observed": int(redraw.sum()),
        "redraws_tied_bitwise_in_production": int((tied & redraw).sum()),
        "distinct_tied_bitwise_in_production": int((tied & distinct).sum()),
        "nearest_distinct_over_max_delta": float(gap[distinct].min() / delta.max())
        if distinct.any() and delta.max() > 0
        else math.inf,
        "nearest_distinct_over_band": float((gap[distinct] / band[distinct]).min())
        if distinct.any()
        else math.inf,
        "stat_spread": float(pd_.std()),
        "new_s": new_s,
        "production_s": production_s,
        "observed": obs,
    }


# ------------------------------------------------------------------------------------- driver


def units() -> list[tuple[str, int, int]]:
    """Every unit, the longest first: ("A", archive index, replicate) or ("B", geometry, rep)."""
    out: list[tuple[str, int, int]] = []
    out += [("B", 0, j) for j in range(GEOMETRIES[0][2])]
    out += [("A", a, r) for r in range(PART_A_PRODUCTION) for a in (0, 1)]
    out += [("B", g, j) for g in range(1, len(GEOMETRIES)) for j in range(GEOMETRIES[g][2])]
    out += [("A", a, r) for r in range(PART_A_PRODUCTION, PART_A_REPLICATES) for a in (0, 1)]
    return out


def _name(unit: tuple[str, int, int]) -> str:
    return f"{unit[0]}_{unit[1]}_{unit[2]:03d}.json"


def _run_unit(job: tuple[tuple[str, int, int], str, str]) -> str:
    unit, before_dir, out = job
    _init(before_dir)
    started = time.perf_counter()
    kind, i, r = unit
    doc = part_a(("clean", "planted")[i], r) if kind == "A" else part_b(i, r)
    doc.update(seed=MEASUREMENT_SEED, wall_s=time.perf_counter() - started, peak_gb=_peak_gb())
    path = Path(out) / "units" / _name(unit)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    tmp.rename(path)
    return path.name


def cmd_run(args: argparse.Namespace) -> int:
    """Run this task's units not yet recorded, on ``--workers`` forked processes."""
    out = Path(args.out)
    (out / "units").mkdir(parents=True, exist_ok=True)
    mine = [u for k, u in enumerate(units()) if k % args.tasks == args.task]
    todo = [u for u in mine if not (out / "units" / _name(u)).exists()]
    print(f"task {args.task}/{args.tasks}: {len(mine)} units, {len(todo)} to run", flush=True)
    _init(args.before_dir)  # build once before the fork, shared copy-on-write
    ctx = multiprocessing.get_context("fork")
    with ctx.Pool(args.workers, maxtasksperchild=None) as pool:
        for name in pool.imap_unordered(
            _run_unit, [(u, args.before_dir, str(out)) for u in todo], chunksize=1
        ):
            print(f"{datetime.now(UTC).isoformat()} {name}", flush=True)
    return 0


def _verdicts(rows: Sequence[Mapping[str, Any]], key: str, n: int) -> list[Any]:
    plan = [era.MergedEpoch((f"e{k:02d}",), m) for k, m in enumerate(PART_A_EPOCHS)]
    out = []
    for archive in ("clean", "planted"):
        by_epoch: dict[str, list[float]] = {m.label: [] for m in plan}
        for doc in sorted(
            (d for d in rows if d["archive"] == archive and d["replicate"] < n),
            key=lambda d: d["replicate"],
        ):
            for e in doc["epochs"]:
                by_epoch[e["epoch"]].append(e[key])
        v = era.era_check_verdict(
            by_epoch,
            plan=plan,
            c_phi=PART_A_C,
            B=B,
            seed=MEASUREMENT_SEED,
            exploratory_reason=REASON,
        )
        out.append(
            {
                "archive": archive,
                "replicates": n,
                "passed": v.passed,
                "failing": list(v.failing_epochs),
                "epochs": [
                    [e.epoch, e.ks.statistic, e.ks.p_value, e.type_i.count, e.passed]
                    for e in v.epochs
                ],
            }
        )
    return out


def cmd_summary(args: argparse.Namespace) -> int:
    """Compose every unit; exit 1 if a feature or a p differs, or a unit is missing."""
    out = Path(args.out)
    docs = [
        json.loads(p.read_text(encoding="utf-8")) for p in sorted((out / "units").glob("*.json"))
    ]
    a = [d for d in docs if d["part"] == "A"]
    b = [d for d in docs if d["part"] == "B"]
    rows_a = [e for d in a for e in d["epochs"]]
    failures: list[str] = []
    unequal = [e for e in rows_a if not all(e["equal"].values())]
    if unequal:
        failures.append(f"{len(unequal)} epoch replicates' features differ")
    p_ab = [e for e in rows_a if e["p_after"] != e["p_before_new_engine"]]
    p_prod = [
        e for e in rows_a if "p_before_production" in e and e["p_after"] != e["p_before_production"]
    ]
    if p_ab or p_prod:
        failures.append(f"part A p differs: {len(p_ab)} (features), {len(p_prod)} (end to end)")
    p_b = [d for d in b if not (d["p_new"] == d["p_production"] == d["p_engine_guarded"])]
    if p_b:
        failures.append(f"part B: {len(p_b)} p differ between engines")
    windows = sum(e["windows"] for e in rows_a)
    per_window = {k: sum(e[k] for e in rows_a) / windows for k in ("gen_s", "after_s", "before_s")}
    geometry: dict[str, Any] = {}
    for g, (n, per, _) in enumerate(GEOMETRIES):
        rows = [d for d in b if d["geometry"] == g]
        if not rows:
            continue
        geometry[f"{n}x{per}"] = {
            "replicates": len(rows),
            "p_differ_guarded": sum(d["p_new"] != d["p_production"] for d in rows),
            "p_differ_sum_form_unguarded": sum(
                d["p_sum_form_unguarded"] != d["p_production"] for d in rows
            ),
            "flips_guarded": sum(d["flips_guarded"] for d in rows),
            "flips_sum_form": sum(d["flips_sum_form"] for d in rows),
            "draws_handed_back": sum(d["draws_handed_back"] for d in rows),
            "max_ulps": max(d["max_ulps"] for d in rows),
            "max_rel_delta": max(d["max_rel_delta"] for d in rows),
            "max_abs_delta": max(d["max_abs_delta"] for d in rows),
            "max_delta_over_band": max(d["max_delta_over_band"] for d in rows),
            "max_delta_over_scale": max(d["max_delta_over_scale"] for d in rows),
            "redraws_of_observed": sum(d["redraws_of_observed"] for d in rows),
            "redraws_tied_bitwise_in_production": sum(
                d["redraws_tied_bitwise_in_production"] for d in rows
            ),
            "distinct_tied_bitwise_in_production": sum(
                d["distinct_tied_bitwise_in_production"] for d in rows
            ),
            "nearest_distinct_over_max_delta": min(
                d["nearest_distinct_over_max_delta"] for d in rows
            ),
            "nearest_distinct_over_band": min(d["nearest_distinct_over_band"] for d in rows),
            "observed_equal": all(d["observed_equal"] for d in rows),
            "new_s_median": float(np.median([d["new_s"] for d in rows])),
            "production_s_median": float(np.median([d["production_s"] for d in rows])),
            "baselines": [min(d["n_baselines"] for d in rows), max(d["n_baselines"] for d in rows)],
        }
    summary: dict[str, Any] = {
        "seed": MEASUREMENT_SEED,
        "before": BEFORE,
        "part_a": {
            "units": len(a),
            "epoch_replicates": len(rows_a),
            "windows": windows,
            "windows_unreported": sum(e["windows_unreported"] for e in rows_a),
            "features_unequal": len(unequal),
            "p_differ_features": len(p_ab),
            "p_end_to_end_compared": sum("p_before_production" in e for e in rows_a),
            "p_differ_end_to_end": len(p_prod),
            "per_window_s": per_window,
            "engine_s_by_epoch": {
                str(n): float(np.median([e["engine_s"] for e in rows_a if e["n_events"] == n]))
                for n in PART_A_EPOCHS
            },
            "production_s_by_epoch": {
                str(n): float(
                    np.median(
                        [
                            e["production_s"]
                            for e in rows_a
                            if e["n_events"] == n and "production_s" in e
                        ]
                        or [math.nan]
                    )
                )
                for n in PART_A_EPOCHS
            },
            "verdicts_after": _verdicts(a, "p_after", PART_A_REPLICATES),
            "verdicts_before_new_engine": _verdicts(a, "p_before_new_engine", PART_A_REPLICATES),
            "verdicts_after_first": _verdicts(a, "p_after", PART_A_PRODUCTION),
            "verdicts_before_production_first": _verdicts(
                a, "p_before_production", PART_A_PRODUCTION
            ),
            "peak_gb": max((d["peak_gb"] for d in a), default=0.0),
        },
        "part_b": {
            "units": len(b),
            "geometries": geometry,
            "peak_gb": max((d["peak_gb"] for d in b), default=0.0),
        },
        "failures": failures,
        "host": platform.node(),
    }
    complete = len(a) == 2 * PART_A_REPLICATES and len(b) == sum(g[2] for g in GEOMETRIES)
    summary["complete"] = complete
    if summary["part_a"]["verdicts_after"] != summary["part_a"]["verdicts_before_new_engine"]:
        failures.append("part A verdicts differ (features)")
    if (
        summary["part_a"]["verdicts_after_first"]
        != summary["part_a"]["verdicts_before_production_first"]
    ):
        failures.append("part A verdicts differ (end to end, first replicates)")
    (out / "summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(summary, indent=1, sort_keys=True))
    return 1 if failures or not complete else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run a step."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--task", type=int, default=0)
    r.add_argument("--tasks", type=int, default=1)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--before-dir", required=True)
    r.add_argument("--out", required=True)
    s = sub.add_parser("summary")
    s.add_argument("--out", required=True)
    args = p.parse_args(argv)
    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "run": cmd_run,
        "summary": cmd_summary,
    }
    return handlers[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
