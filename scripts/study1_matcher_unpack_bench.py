"""§4.5's matcher at the main set's scale, before and after a window's read unpacked only its bytes.

A dated measurement (``docs/phase3_diagnostics.md`` 2026-12-06; ``docs/optimization_ledger.md``
row 24). :meth:`gcpsig.eventset.index.DayCells.valid` unpacked a whole day's packed rows for every
read, and §4.5's matcher reads about 23,600 candidate windows a window. It now unpacks only the
bytes holding the seconds asked. This run measures, on a synthetic index of the main set's span,
whether the matcher's output is unchanged and what the change saves.

**Before and after.** "After" is the tree this runs from. "Before" is the module
``gcpsig.eventset.index`` as it stood at ``03f9905e``, read from git by the job (``--reference``)
and executed as a module of its own. Its ``DayCells.valid`` and ``ArchiveIndex.window`` are
patched onto the current classes for the "before" runs, so the reads go through the old code
verbatim. The probe checks it switched: the before reads unpack 10,800 bytes a row, the after
reads at most ``T // 8 + 2``.

**The index** (seeded, below): every day of ``gcpsig.config.MAIN_SET``, 2000-01-01 to 2015-12-31.
The roster grows from 28 eggs to 65 over the first eight years and holds at 65, 15 eggs leaving
and being replaced. Each egg reports each second with its own rate, 95% to 100%; 2% of egg-days
are absent; 5% of egg-days have one gap of 10 s to 2 h; 2% of days have a network outage of
1 minute to 4 hours; 0.5% of days have no file. The trials never enter: the index holds only
which cells are valid.

**What is compared, window by window, before against after.** Every field of each
:class:`gcpsig.eventset.matching.MatchedWindow`, the random stream's state after the draw, and the
occupancy left behind, from the same seed and the same occupancy:

- §4.5's plain match: 12 windows at each T of ``LOCKED_DURATIONS``, τ_s alternating 3 and 15 with
  the window, so 3 at T = 60 and 900 and 15 at T = 300 and 3,600;
- Phase 5's exact active-egg-set preference: 8 windows at T = 900;
- §7.8-D2's era match: 8 windows at T = 900, on a calendar of four equal epochs;
- two contrasts of 10 windows at T = 900 and τ_s = 15 (``match_contrast``, the occupancy carried
  from window to window), one plain and one with the preference.

Each window's start is a uniformly drawn second of the main set, so some sit near midnight and
off the byte grid. Its own interval is occupied, as a registered window's is. The order of the
before and after runs alternates by window.

**Also measured, not taken:** the per-day unpack cache the 2026-11-14 entry proposed (a
least-recently-used cache of four whole unpacked days, read-only), on 8 windows at T = 900, for
the ledger's *Declined* table. And a profile of one after-match at T = 900, to price what the
change leaves.

**Seed.** :data:`MEASUREMENT_SEED`, fixed here before any replicate, recorded with the result. It
is not ``RNG_SEED``: a dated measurement carries its own (``CLAUDE.md``, amendment 2026-10-08).

**Output:** one JSON file (``--out``): the commit, the host, the index's size, each window's
record (mode, T, τ_s, candidates, seconds before and after, equal or not) and a summary. Exits 1
if any window differs.

Run single-threaded (one BLAS thread): ``scripts/hpc/bench/study1_matcher_unpack_vanda.pbs``.
"""

from __future__ import annotations

import argparse
import cProfile
import importlib.util
import inspect
import io
import json
import platform
import pstats
import resource
import subprocess
import sys
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import fields
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import MAIN_SET
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import (
    MatchedWindow,
    Occupancy,
    candidate_starts,
    match_contrast,
    match_window,
)
from gcpsig.eventset.plan import LOCKED_DURATIONS

#: This measurement's seed, fixed before any replicate (the run of 2026-12-06).
MEASUREMENT_SEED: Final[int] = 2026120620

#: The roster: 28 eggs at the start, 65 after eight years, 15 replacements.
START_EGGS, FULL_EGGS, GROWTH_DAYS, REPLACED = 28, 65, 8 * 365, 15

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def build_index(
    rng: np.random.Generator, first: date, last: date
) -> tuple[ArchiveIndex, dict[str, Any]]:
    """Build the synthetic index of the module docstring; return it and its size."""
    n_days = (last - first).days + 1
    growth = min(GROWTH_DAYS, n_days // 2)
    join = np.zeros(FULL_EGGS + REPLACED, dtype=np.int64)
    join[START_EGGS:FULL_EGGS] = np.sort(rng.integers(1, growth, FULL_EGGS - START_EGGS))
    leave = np.full(FULL_EGGS + REPLACED, n_days, dtype=np.int64)
    leavers = rng.choice(FULL_EGGS, REPLACED, replace=False)
    for k, egg in enumerate(leavers):
        swap = int(rng.integers(max(join[egg], growth) + 1, n_days - 1))
        leave[egg] = swap
        join[FULL_EGGS + k] = swap
    rate = rng.uniform(0.95, 1.0, FULL_EGGS + REPLACED)
    days: dict[date, DayCells] = {}
    sizes: list[int] = []
    for i in range(n_days):
        day = first + timedelta(days=i)
        on = np.flatnonzero((join <= i) & (i < leave))
        on = on[rng.random(on.size) >= 0.02]
        if rng.random() < 0.005 or on.size == 0:
            continue
        valid = rng.random((on.size, DAY_SECONDS)) < rate[on, None]
        for row in np.flatnonzero(rng.random(on.size) < 0.05):
            a = int(rng.integers(0, DAY_SECONDS))
            valid[row, a : a + int(rng.integers(10, 7_200))] = False
        if rng.random() < 0.02:
            a = int(rng.integers(0, DAY_SECONDS))
            valid[:, a : a + int(rng.integers(60, 14_400))] = False
        keep = valid.any(axis=1)
        if not keep.any():
            continue
        days[day] = DayCells(
            day=day,
            egg_ids=tuple(int(e) + 1 for e in on[keep]),
            packed=np.packbits(valid[keep], axis=1),
        )
        sizes.append(int(keep.sum()))
    index = ArchiveIndex(first_day=first, last_day=last, days=days)
    packed_bytes = sum(c.packed.nbytes for c in days.values())
    return index, {
        "days_in_span": n_days,
        "days_held": len(days),
        "eggs_a_day": {
            "min": min(sizes),
            "median": float(np.median(sizes)),
            "max": max(sizes),
        },
        "packed_gb": packed_bytes / 1e9,
    }


def load_reference(path: Path) -> ModuleType:
    """Load the old ``gcpsig.eventset.index``, executed as a module of its own."""
    spec = importlib.util.spec_from_file_location("gcpsig_eventset_index_reference", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    source = inspect.getsource(module.DayCells.valid)
    if "lo = first // 8" in source or "count=DAY_SECONDS" not in source:
        raise SystemExit(f"{path} is not the whole-day unpack")
    return module


_NEW_VALID = DayCells.valid
_NEW_WINDOW = ArchiveIndex.window


def _day_cache_valid() -> Callable[[DayCells, int, int], npt.NDArray[np.bool_]]:
    """Return the 2026-11-14 entry's option 2, a prototype: four whole unpacked days, read-only."""
    cache: OrderedDict[int, npt.NDArray[np.bool_]] = OrderedDict()

    def valid(self: DayCells, first: int, stop: int) -> npt.NDArray[np.bool_]:
        key = id(self)
        bits = cache.get(key)
        if bits is None:
            bits = np.unpackbits(self.packed, axis=1, count=DAY_SECONDS).astype(bool)
            bits.flags.writeable = False
            cache[key] = bits
            if len(cache) > 4:
                cache.popitem(last=False)
        else:
            cache.move_to_end(key)
        return bits[:, first:stop]

    return valid


@contextmanager
def reading(mode: str, reference: ModuleType) -> Iterator[None]:
    """Patch the index's read for one run: ``after``, ``before`` or ``day_cache``."""
    if mode == "before":
        DayCells.valid = reference.DayCells.valid  # type: ignore[method-assign]
        ArchiveIndex.window = reference.ArchiveIndex.window  # type: ignore[method-assign]
    elif mode == "day_cache":
        DayCells.valid = _day_cache_valid()  # type: ignore[method-assign, assignment]
    elif mode != "after":
        raise ValueError(mode)
    try:
        yield
    finally:
        DayCells.valid = _NEW_VALID  # type: ignore[method-assign]
        ArchiveIndex.window = _NEW_WINDOW  # type: ignore[method-assign]


def _seconds(t: datetime) -> int:
    return int((t - _EPOCH).total_seconds())


def _records_equal(a: list[MatchedWindow], b: list[MatchedWindow]) -> bool:
    return len(a) == len(b) and all(
        getattr(x, f.name) == getattr(y, f.name)
        for x, y in zip(a, b, strict=True)
        for f in fields(MatchedWindow)
    )


def _match(
    mode: str,
    reference: ModuleType,
    index: ArchiveIndex,
    windows: list[tuple[datetime, int, int]],
    seed: int,
    *,
    prefer: bool,
    epochs: RosterEpochs | None,
    contrast: bool,
) -> tuple[list[MatchedWindow], Any, Any, float, float]:
    """One mode's matches: records, stream state, occupancy, wall and CPU seconds."""
    first, last = index.first_day, index.last_day
    rng = np.random.default_rng(seed)
    with reading(mode, reference):
        w0, c0 = time.perf_counter(), time.process_time()
        if contrast:
            taus = {tau for _, _, tau in windows}
            assert len(taus) == 1
            out = list(
                match_contrast(
                    [(s, t) for s, t, _ in windows],
                    tau=taus.pop(),
                    index=index,
                    first_day=first,
                    last_day=last,
                    registry=EventRegistry(events=()),
                    rng=rng,
                    prefer_exact_active_set=prefer,
                    epochs=epochs,
                )
            )
            occupied: Any = None
        else:
            occupancy = Occupancy((_seconds(s), _seconds(s) + t) for s, t, _ in windows)
            out = [
                match_window(
                    s,
                    t,
                    tau=tau,
                    index=index,
                    first_day=first,
                    last_day=last,
                    occupancy=occupancy,
                    rng=rng,
                    prefer_exact_active_set=prefer,
                    epochs=epochs,
                )
                for s, t, tau in windows
            ]
            occupied = (list(occupancy._starts), list(occupancy._stops))
        wall, cpu = time.perf_counter() - w0, time.process_time() - c0
    return out, rng.bit_generator.state, occupied, wall, cpu


def _unpack_widths(
    mode: str, reference: ModuleType, index: ArchiveIndex, window: tuple[datetime, int, int]
) -> dict[str, int]:
    """Count the bytes each unpack reads in one match: the check that the patch switched it."""
    widths: list[int] = []
    unpack = np.unpackbits

    def spy(a: npt.NDArray[np.uint8], *args: Any, **kwargs: Any) -> npt.NDArray[np.uint8]:
        widths.append(int(a.shape[-1]))
        return unpack(a, *args, **kwargs)

    np.unpackbits = spy  # type: ignore[assignment]
    try:
        _match(mode, reference, index, [window], 0, prefer=False, epochs=None, contrast=False)
    finally:
        np.unpackbits = unpack
    return {"calls": len(widths), "max_bytes_a_row": max(widths), "min_bytes_a_row": min(widths)}


def _draw_windows(
    rng: np.random.Generator, first: date, last: date, n: int, durations: list[int], taus: list[int]
) -> list[tuple[datetime, int, int]]:
    lo = _seconds(datetime.combine(first, datetime.min.time(), tzinfo=UTC))
    hi = _seconds(datetime.combine(last, datetime.min.time(), tzinfo=UTC)) + DAY_SECONDS
    out = []
    for k in range(n):
        t = durations[k % len(durations)]
        s = int(rng.integers(lo, hi - t))
        out.append((_EPOCH + timedelta(seconds=s), t, taus[k % len(taus)]))
    return out


def _cpu_model() -> str:
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return platform.processor()


def _four_epochs(first: date, last: date) -> RosterEpochs:
    n = (last - first).days + 1
    starts = tuple(first + timedelta(days=n * k // 4) for k in range(4))
    return RosterEpochs(labels=("e00", "e01", "e02", "e03"), starts=starts, last_day=last)


def main(argv: list[str] | None = None) -> int:
    """Run the measurement; see the module docstring."""
    parser = argparse.ArgumentParser(description="§4.5's matcher before and after (row 24)")
    parser.add_argument("--reference", type=Path, required=True, help="index.py at 03f9905e")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--quick", action="store_true", help="a 60-day span and few windows: a smoke"
    )
    args = parser.parse_args(argv)
    reference = load_reference(args.reference)
    first, last = MAIN_SET
    per_t, n_exact, n_era, n_contrast, n_cache = 12, 8, 8, 10, 8
    if args.quick:
        last = first + timedelta(days=59)
        per_t, n_exact, n_era, n_contrast, n_cache = 1, 1, 1, 2, 1
    seeds = np.random.SeedSequence(MEASUREMENT_SEED).spawn(3)
    build_rng, window_rng = (np.random.default_rng(s) for s in seeds[:2])
    match_seeds = [int(x) for x in np.random.default_rng(seeds[2]).integers(0, 2**63, 1000)]

    w0 = time.perf_counter()
    index, size = build_index(build_rng, first, last)
    size["build_s"] = time.perf_counter() - w0
    size["maxrss_gb_after_build"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    print(f"index: {size}", flush=True)

    durations = list(LOCKED_DURATIONS)
    groups: list[tuple[str, list[tuple[datetime, int, int]], dict[str, Any]]] = []
    for w in _draw_windows(window_rng, first, last, per_t * len(durations), durations, [3, 15]):
        groups.append(("plain", [w], {"prefer": False, "epochs": None, "contrast": False}))
    for w in _draw_windows(window_rng, first, last, n_exact, [900], [3]):
        groups.append(
            ("exact_active_set", [w], {"prefer": True, "epochs": None, "contrast": False})
        )
    epochs = _four_epochs(first, last)
    for w in _draw_windows(window_rng, first, last, n_era, [900], [3]):
        groups.append(("era", [w], {"prefer": False, "epochs": epochs, "contrast": False}))
    for prefer in (False, True):
        ws = _draw_windows(window_rng, first, last, n_contrast, [900], [15])
        name = "contrast_exact_active_set" if prefer else "contrast"
        groups.append((name, ws, {"prefer": prefer, "epochs": None, "contrast": True}))
    cache_windows = _draw_windows(window_rng, first, last, n_cache, [900], [3])

    records: list[dict[str, Any]] = []
    for k, (name, ws, kw) in enumerate(groups):
        seed = match_seeds[k]
        order = ("after", "before") if k % 2 == 0 else ("before", "after")
        runs = {mode: _match(mode, reference, index, ws, seed, **kw) for mode in order}
        a, b = runs["after"], runs["before"]
        equal = _records_equal(a[0], b[0]) and a[1] == b[1] and a[2] == b[2]
        n_cand = sum(len(candidate_starts(s, t, first, last)) for s, t, _ in ws)
        rec = {
            "mode": name,
            "windows": [[s.isoformat(), t, tau] for s, t, tau in ws],
            "candidates": n_cand,
            "pool_sizes": [m.pool_size for m in a[0]],
            "baselines": [len(m.baselines) for m in a[0]],
            "after_s": a[3],
            "after_cpu_s": a[4],
            "before_s": b[3],
            "before_cpu_s": b[4],
            "equal": equal,
        }
        records.append(rec)
        print(
            f"{k:3d} {name:26s} T={ws[0][1]:5d} n={len(ws):2d} cand={n_cand:6d} "
            f"after={a[3]:7.2f}s before={b[3]:7.2f}s ratio={b[3] / a[3]:5.2f} equal={equal}",
            flush=True,
        )

    cache_records: list[dict[str, Any]] = []
    plain: dict[str, Any] = {"prefer": False, "epochs": None, "contrast": False}
    for k, w in enumerate(cache_windows):
        seed = match_seeds[500 + k]
        after = _match("after", reference, index, [w], seed, **plain)
        cached = _match("day_cache", reference, index, [w], seed, **plain)
        equal = _records_equal(after[0], cached[0]) and after[1:3] == cached[1:3]
        cache_records.append(
            {
                "window": [w[0].isoformat(), w[1], w[2]],
                "candidates": len(candidate_starts(w[0], w[1], first, last)),
                "after_s": after[3],
                "day_cache_s": cached[3],
                "equal": equal,
            }
        )
        print(
            f"cache {k} after={after[3]:.2f}s day_cache={cached[3]:.2f}s equal={equal}", flush=True
        )

    probe = _draw_windows(window_rng, first, last, 1, [900], [3])[0]
    widths = {mode: _unpack_widths(mode, reference, index, probe) for mode in ("after", "before")}
    profiler = cProfile.Profile()
    profiler.enable()
    _match("after", reference, index, [probe], 0, prefer=False, epochs=None, contrast=False)
    profiler.disable()
    text = io.StringIO()
    pstats.Stats(profiler, stream=text).sort_stats("tottime").print_stats(15)

    def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
        cand = sum(r["candidates"] for r in rows)
        after, before = sum(r["after_s"] for r in rows), sum(r["before_s"] for r in rows)
        return {
            "windows": sum(len(r["windows"]) for r in rows),
            "candidates": cand,
            "after_us_a_candidate": after / cand * 1e6,
            "before_us_a_candidate": before / cand * 1e6,
            "ratio": before / after,
        }

    by_t = {
        str(t): summary([r for r in records if r["mode"] == "plain" and r["windows"][0][1] == t])
        for t in durations
    }
    all_equal = all(r["equal"] for r in records) and all(r["equal"] for r in cache_records)
    result = {
        "measurement": "docs/phase3_diagnostics.md 2026-12-06",
        "seed": MEASUREMENT_SEED,
        "commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip(),
        "reference": str(args.reference),
        "host": platform.node(),
        "cpu": _cpu_model(),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "span": [first.isoformat(), last.isoformat()],
        "index": size,
        "records": records,
        "day_cache": cache_records,
        "unpack_widths": widths,
        "profile_after_T900": text.getvalue(),
        "summary": {
            "windows_compared": sum(len(r["windows"]) for r in records),
            "all_equal": all_equal,
            "plain_by_T": by_t,
            "all_modes": summary(records),
            "day_cache_vs_after": {
                "after_s": sum(r["after_s"] for r in cache_records),
                "day_cache_s": sum(r["day_cache_s"] for r in cache_records),
            },
            "maxrss_gb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6,
        },
    }
    args.out.write_text(json.dumps(result, indent=1))
    print(json.dumps(result["summary"], indent=1), flush=True)
    print(json.dumps(widths), flush=True)
    return 0 if all_equal else 1


if __name__ == "__main__":
    raise SystemExit(main())
