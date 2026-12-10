r"""Phase 5's period reading against generator (v) spread over each event's registered period.

A design measurement, the owner's question of 2026-12-04. §6.9.9's design measurement found Phase
5's central reading detects generator (v), sign-balanced pairwise structure the aggregate cannot
see, in 0.80 of sets only at 8.74 × ρ_w at 65 eggs. Phase 5's period reading (§6.7, amendment
2026-11-25) reads every 900-s tile of each event's registered period against five shadow weeks,
and whether pooling the tiles lets it see a period-wide (v) at GCP's scale is not measured. This
measures it. It reads no archive file: every trial is drawn. It moves no registered value.

**A set.** Every event of the pinned main-set calendar the period rule admits, tiled by
production's rule (:func:`gcpsig.controls.runners.period_floors.event_tiles`), with five shadow
schedules of the same tiles, every tile at ``N`` eggs. In each event's own tiles, generator (v)
on its registered seconds: per-pair |ρ| = m · ρ_w(N, S_e), S_e the event's registered seconds (the
period floors' accounting, GCP's claimed per-event total spread evenly over them); each egg's sign
fixed for the event and balanced at random
(:func:`gcpsig.controls.runners.mask_family_validation.balanced_signs`, the §6.9.9 validation's
genuine simulation); loading lᵢ = sᵢ·√ρ, and each second zᵢ = lᵢ·f + √(1 − lᵢ²)·εᵢ. Shadows and
unregistered seconds at ρ = 0, the same generator's null. Each tile's registered M_b triple
(:func:`gcpsig.network.phase5.registered_triple`) and Phase 5's period reading
(:func:`gcpsig.network.period.period_phase5_test`) at B.

**Seed.** :data:`SEED`, this measurement's own, fixed here before any set (CLAUDE.md: a dated
measurement carries its own seed), spread as ``SeedSequence(SEED, spawn_key=(round(1000 m),
replicate))``.

**Records.** One line a set in ``DIR/m<multiple>.jsonl``: its multiple, replicate, Phase 5's
period p and statistic, its block and tile counts and its seconds; and ``DIR/provenance.json`` per
run: this script's sha256, and the path and git head of the ``gcpsig`` it imported.

Usage::

    run --calendar C --n-eggs 65 --multiples 3 9 --sets 2 --workers 4 --out DIR
    summary --out DIR

**The period rule's geometry, stated (amendment 2026-12-09, seventh entry).** A set reads every tile
of each admitted event (:func:`gcpsig.controls.runners.period_floors.admitted_calendar`,
:func:`~gcpsig.controls.runners.period_floors.event_tiles`: 464 events, 23,235 tiles on the
registered calendar), the rule as it stood before amendment 2026-12-09 (seventh entry)'s read-once
pass; the result recorded in ``docs/phase5_diagnostics.md`` was measured on it, and it is kept as
measured. Under the read-once rule (:func:`~gcpsig.controls.runners.period_floors.read_once_tiles`)
the rule reads 17,958 tiles of 414 events there, so the recorded power is not that of the rule as
decided.

References
----------
- ``docs/pre_registration.md`` §6.7 (the period reading, amendment 2026-11-25), §6.9.9.
- ``docs/amendments.md`` 2026-11-25; 2026-11-27; 2026-12-03 (second entry).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_MEAN
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners.mask_family_validation import balanced_signs
from gcpsig.controls.runners.phase4_enrichment_control import load_calendar, load_main_set_calendar
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.period import period_phase5_test
from gcpsig.network.phase5 import registered_triple
from gcpsig.supervised import period_rule as pr

SEED = 2026120402
_WORKER: dict[str, Any] = {}


def events_of(calendar: Path) -> tuple[pf.EventTiles, ...]:
    """Return the pinned calendar's events the period rule admits, tiled."""
    windows = load_main_set_calendar(calendar)
    _, rejected = load_calendar(calendar)
    kept, _left = pf.admitted_calendar(windows, rejected=rejected)
    return pf.event_tiles(kept)


def draw_v(per_second: np.ndarray, signs: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Return ``(seconds, eggs)`` standard scores of generator (v) at a per-second ρ.

    Each egg's loading is ``sᵢ·√ρ``; a second's score is ``lᵢ·f + √(1 − lᵢ²)·εᵢ`` with one common
    ``f`` a second, so each egg has unit variance and a pair's correlation is ``sᵢ·sⱼ·ρ``.
    """
    load = np.sqrt(per_second)[:, None] * signs[None, :]
    f = rng.standard_normal((per_second.size, 1))
    eps = rng.standard_normal((per_second.size, signs.shape[0]))
    return np.asarray(load * f + np.sqrt(1.0 - load * load) * eps)


def schedule_triples(
    tiles: pf.EventTiles, rho: float, signs: np.ndarray, rng: np.random.Generator
) -> np.ndarray:
    """Return one schedule's ``(tiles, 3)`` registered triples, generator (v) at ``rho``."""
    n_tiles, n = tiles.registered.shape[0], signs.shape[0]
    per_second = np.where(tiles.registered, rho, 0.0).reshape(-1)
    z = draw_v(per_second, signs, rng)
    trials = (TRIAL_THEORETICAL_MEAN + pf._TRIAL_STD * z).astype(np.float32)
    trials = trials.reshape(n_tiles, pf.TILE, n)
    windows = _windows_from_trial_sums(np.ascontiguousarray(trials.transpose(1, 0, 2)))
    return np.stack([registered_triple(w) for w in windows])


def run_set(multiple: float, replicate: int) -> dict[str, Any]:
    """Draw one set at ``multiple`` and read Phase 5's period reading."""
    events, n, b = _WORKER["events"], _WORKER["n"], _WORKER["b"]
    start = time.monotonic()
    seq = np.random.SeedSequence(SEED, spawn_key=(round(1000 * multiple), replicate))
    draws, reading = seq.spawn(2)
    blocks = []
    for tiles, event_seq in zip(events, draws.spawn(len(events)), strict=True):
        rho = multiple * rho_window_equivalent(n, float(tiles.registered_seconds))
        sign_seq, *schedule_seqs = event_seq.spawn(1 + 1 + pr.N_SHADOWS)
        signs = balanced_signs(n, np.random.default_rng(sign_seq))
        rows = [
            schedule_triples(tiles, rho if j == 0 else 0.0, signs, np.random.default_rng(s))
            for j, s in enumerate(schedule_seqs)
        ]
        blocks.append(np.stack(rows))
    result = period_phase5_test(
        blocks,
        n_permutations=b,
        seed=int(reading.generate_state(1)[0]),
        exploratory_reason=None if b >= B_PREREG else "a timing pilot",
    )
    return {
        "multiple": float(multiple),
        "replicate": int(replicate),
        "p": float(result.p),
        "statistic": float(result.statistic),
        "blocks": len(blocks),
        "tiles": int(sum(t.registered.shape[0] for t in events)),
        "seconds": time.monotonic() - start,
    }


def provenance() -> dict[str, Any]:
    """Return this script's sha256 and the imported gcpsig's path and git head."""
    import gcpsig

    root = Path(gcpsig.__file__).resolve().parents[2]
    head = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    return {
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "gcpsig": str(Path(gcpsig.__file__).resolve().parent),
        "gcpsig_head": head or None,
        "seed": SEED,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


def cmd_run(args: argparse.Namespace) -> int:
    """Draw the sets and append one record a set to its multiple's file."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "provenance.json", "a", encoding="utf-8") as handle:
        handle.write(json.dumps({**provenance(), "argv": sys.argv[1:]}) + "\n")
    events = events_of(Path(args.calendar))
    _WORKER.update(events=events, n=int(args.n_eggs), b=int(args.b))
    jobs = [(m, r) for m in args.multiples for r in range(args.first, args.first + args.sets)]
    print(
        f"{len(events)} events, {sum(t.registered.shape[0] for t in events)} tiles, {len(jobs)} sets",
        flush=True,
    )
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=args.workers, mp_context=context) as pool:
        futures = [pool.submit(run_set, m, r) for m, r in jobs]
        for future in as_completed(futures):
            record = future.result()
            with open(out / f"m{record['multiple']:g}.jsonl", "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record) + "\n")
            print(json.dumps(record), flush=True)
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    """Print each multiple's count below 0.05 and its median seconds a set."""
    for path in sorted(Path(args.out).glob("m*.jsonl")):
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        k = sum(r["p"] < 0.05 for r in rows)
        secs = sorted(r["seconds"] for r in rows)
        print(f"{path.stem}: {k}/{len(rows)} below 0.05, median {secs[len(secs) // 2]:.0f} s a set")
    return 0


def main() -> int:
    """Parse the step and run it."""
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    r = sub.add_parser("run")
    r.add_argument("--calendar", required=True)
    r.add_argument("--n-eggs", type=int, default=65)
    r.add_argument("--multiples", type=float, nargs="+", required=True)
    r.add_argument("--sets", type=int, default=2)
    r.add_argument("--first", type=int, default=0)
    r.add_argument("--b", type=int, default=B_PREREG)
    r.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summary")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_summary)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    sys.exit(main())
