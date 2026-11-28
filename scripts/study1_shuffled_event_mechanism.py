r"""§6.8.2's archive effect on Test A's central stream, diagnosed against each event's fixed-time set.

The replicate-scheme study found Test A's central stream carrying an archive effect of about 0.002
when 200 placements share one archive, and the period halves and Phase 5 carrying none
(``docs/phase6_diagnostics.md`` 2026-11-29). The owner's decision of 2026-11-29: diagnose the
mechanism before choosing a remedy.

**The hypothesis.** With its time of day kept, an event's central window is always one of its fixed
set: the window at its own time of day, on each of the span's days. Its baselines come from the much
larger pool within ±1 hour. In one archive the fixed set's mean feature departs by chance from the
pool's, and every placement of the archive reads that same departure, so their p-values share it.
The period halves read event tiles and shadows at the same time of day, which share no such
departure. The hypothesis also predicts the effect's size: one draw from about 518 windows, so a
correlation of about 1/518.

**What is run.** Each of the study's 100 synthetic archives is rebuilt from its seed
(``scripts/study1_shuffled_event_study.py``'s ``SyntheticArchive``, the same coordinates). For each
of the 41 tuning events:
- the fixed set, its T-window at its own time of day on every day its shift range allows;
- a pool sample, :data:`POOL_PER_DAY` windows a day at minute offsets drawn within ±1 hour, offset 0
  excluded.

Each window's feature is production's (``window_feature`` at τ_s = 3, depth 5), weighted as Test A
weights it (``phi_weight`` at c = 0.5). An archive's offset is D = ‖(1/41) Σ_e (m_fixed,e −
m_pool,e)‖², the squared norm of the events' mean gap. Under the linear kernel, that is the shift
the archive gives the expected central statistic of every placement.

**The reading, fixed before any archive is rebuilt.**
- **Primary.** The Spearman correlation across the 100 archives between D and the archive's mean
  probit central p-value in the study's records. The hypothesis predicts it negative: a larger
  offset, smaller p-values. It is supported if the one-sided p is below 0.01.
- **Controls.** The same correlation for the keep and flip halves, which the hypothesis predicts at
  0.
- **Reported:** the share of the central stream's between-archive variance that D accounts for.

Usage::

    plan     --study-plan plan.json --out mechanism.json
    count    --plan mechanism.json
    task     --plan mechanism.json --index k --out records/
    compose  --plan mechanism.json --records records/ --study-records study_records/ --out m.json

References
----------
- ``docs/phase6_diagnostics.md`` 2026-11-29; ``docs/preregistration_design_notes.md`` 2026-11-28.
- ``docs/pre_registration.md`` §4.5, §6.8 item 2.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_shuffled_event_study as study

from gcpsig.acquisition.registry import EventRegistry, parse_registry_html
from gcpsig.config import TUNING_SET
from gcpsig.controls.phase4_control_run import run_provenance, start_state
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.shuffled_event import shift_range
from gcpsig.paths.features import N_CHANNELS, NoCompleteSubpathError, phi_weight, window_feature

F64 = npt.NDArray[np.float64]

#: Fixed here before any archive is rebuilt (amendment 2026-10-08).
SEED: Final[int] = 2026112901
POOL_PER_DAY: Final[int] = 4
STREAMS: Final[tuple[str, ...]] = ("central", "keep", "flip")


def _feature(archive: study.SyntheticArchive, start: datetime) -> F64 | None:
    try:
        f = window_feature(archive.window(start, study.T), tau=study.TAU, depth=study.DEPTH)
    except NoCompleteSubpathError:
        return None
    weighted = phi_weight(f[None, :], c=study.C_PHI, n_channels=N_CHANNELS, depth=study.DEPTH)
    return np.asarray(weighted[0], dtype=np.float64)


def archive_offset(
    design: Mapping[str, Any], registry: EventRegistry, archive_number: int
) -> dict[str, Any]:
    """Rebuild one study archive and return its offset D and each event's gap norm."""
    by_id = {e.id: e for e in registry.events}
    archive = study.SyntheticArchive(
        study.design_index(design["study"]), (study.SEED, 11, archive_number)
    )
    rng = np.random.default_rng(np.random.SeedSequence([SEED, archive_number]))
    first_day, last_day = TUNING_SET
    gaps, sizes = [], []
    for planned in study.planned_windows(design["study"]):
        windows = tuple(by_id[planned.event_id].windows)
        low, high = shift_range(windows, planned, first_day, last_day)
        fixed, pool = [], []
        for days in range(low, high + 1):
            start = planned.t_start + timedelta(days=days)
            if start.date() not in archive.index.days:
                continue
            f = _feature(archive, start)
            if f is not None:
                fixed.append(f)
            offsets = rng.choice(
                np.r_[np.arange(-60, 0), np.arange(1, 61)], POOL_PER_DAY, replace=False
            )
            for k in offsets:
                g = _feature(archive, start + timedelta(minutes=int(k)))
                if g is not None:
                    pool.append(g)
        gap = np.mean(fixed, axis=0) - np.mean(pool, axis=0)
        gaps.append(gap)
        sizes.append((len(fixed), len(pool)))
    mean_gap = np.mean(gaps, axis=0)
    return {
        "archive": archive_number,
        "D": float(mean_gap @ mean_gap),
        "event_gap_norms": [float(g @ g) for g in gaps],
        "sizes": sizes,
    }


def design_record(study_plan: Mapping[str, Any]) -> dict[str, Any]:
    """Return what every record is computed under."""
    return {"seed": SEED, "pool_per_day": POOL_PER_DAY, "study": study_plan}


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def mean_probits(rows: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """Return an archive's mean probit p-value on each stream, as the study's line reads them."""
    return {s: float(np.mean(study.probit([r[s] for r in rows]))) for s in STREAMS}


def compose(
    offsets: Sequence[Mapping[str, Any]], archives: Sequence[Sequence[Mapping[str, Any]]]
) -> dict[str, Any]:
    """Return the reading: each stream's Spearman correlation with D, and the variance share."""
    d = np.asarray([o["D"] for o in offsets], dtype=np.float64)
    probits = [mean_probits(rows) for rows in archives]
    out: dict[str, Any] = {"archives": len(d), "streams": {}}
    for s in STREAMS:
        y = np.asarray([p[s] for p in probits], dtype=np.float64)
        rho, p_two = spearmanr(d, y)
        rho, p_two = float(rho), float(p_two)
        r = float(np.corrcoef(d, y)[0, 1])
        out["streams"][s] = {
            "spearman": rho,
            "p_one_sided_negative": p_two / 2 if rho < 0 else 1 - p_two / 2,
            "pearson": r,
            "variance_share": r * r,
        }
    central = out["streams"]["central"]
    out["supported"] = central["p_one_sided_negative"] < 0.01
    out["D_mean"], out["D_sd"] = float(d.mean()), float(d.std(ddof=1))
    return out


def main() -> int:
    """Write the plan, count its tasks, run one, or compose."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--study-plan", type=Path, required=True)
    plan.add_argument("--out", type=Path, required=True)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--registry", type=Path, required=True)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    comp = steps.add_parser("compose")
    comp.add_argument("--plan", type=Path, required=True)
    comp.add_argument("--records", type=Path, required=True)
    comp.add_argument("--study-records", type=Path, required=True)
    comp.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        design = design_record(json.loads(args.study_plan.read_text(encoding="utf-8")))
        write_exclusive(args.out, json.dumps(design).encode("utf-8"))
        print(f"{design['study']['archives']} archives -> {args.out}")
        return 0
    design = json.loads(args.plan.read_text(encoding="utf-8"))
    if int(design.get("seed", -1)) != SEED:
        sys.exit("refused: the plan was not written at this seed")
    n = int(design["study"]["archives"])
    if args.step == "count":
        print(n)
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        digest, offsets = design_digest(design), []
        for a in range(n):
            path = args.records / f"archive_{a:04d}.json"
            if not path.exists():
                sys.exit(f"refused: archive {a} has no record")
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc["design_sha256"] != digest:
                sys.exit(f"refused: archive {a} ran under another design")
            offsets.append(doc["offset"])
        try:
            archives = study.read_archives(design["study"], args.study_records)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        out = compose(offsets, archives)
        write_exclusive(args.out, json.dumps(out, indent=2).encode("utf-8"))
        print(json.dumps(out, indent=1))
        return 0
    if not 0 <= args.index < n:
        sys.exit(f"refused: --index {args.index} is outside the plan")
    path = args.out / f"archive_{args.index:04d}.json"
    if path.exists():
        print(f"archive {args.index} is already recorded; skipped")
        return 0
    if hashlib.sha256(args.registry.read_bytes()).hexdigest() != design["study"]["registry_sha256"]:
        sys.exit("refused: the registry is not the study's")
    registry = parse_registry_html(args.registry.read_text(encoding="utf-8"))
    try:
        heads = {start_state(Path(__file__)), start_state(Path(study.__file__))}
        if len(heads) != 1:
            raise RuntimeError(f"the drivers name commits {sorted(heads)}")
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    started, clock = datetime.now(UTC), time.perf_counter()
    offset = archive_offset(design, registry, args.index)
    doc = {
        "design_sha256": design_digest(design),
        "offset": offset,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=heads.pop()
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"archive {args.index}: D {offset['D']:.4e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
