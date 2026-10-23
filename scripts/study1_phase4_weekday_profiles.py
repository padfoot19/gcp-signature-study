r"""Measure the §6.6 headline's Type-I under weekday profiles (a-ii) does not model: Tuesday-low, Friday-high.

Why this exists
---------------
The §6.8.5 production verdict (``docs/phase4_diagnostics.md`` 2026-10-07) found the ``weekly_1``
arm calibrated at 0.01 and hot above it, because the whole-day shift null keeps time of day and
not day of week. A first-order proxy (``scripts/study1_phase4_weekly_alignment.py``) put the
registered calendar's weekday mix at the edge of its shift distribution for two shapes the arm
does not model: a low Tuesday (limit p 0.012) and a high Friday (0.076). The project lead asked
(2026-10-07) for those two shapes to be measured on the production construction. This is a
measurement: it changes no part of the registered control and no cut.

What it runs
------------
Exactly ``phase4_type_i_block``'s replicate for ``weekly_1`` as it was drawn until 2026-10-21 — the null substrate field, the
production gaps, the kNN score's fitted second-order response (``records/response.json``) to the
structure's covariates, the §6.6 headline p — with the weekly day profile replaced:

- ``weekend``: the modelled shape (``phase4_fields``: weekends ``WEEKEND_VALUE``, weekdays
  ``WEEKDAY_VALUE``), the control. It must reproduce the production ``weekly_1`` record bit for bit.
- ``tuesday_low`` and ``friday_high``: one weekday moved against the other six, scaled to the
  weekend shape's size — zero mean over the week, as the weekend shape has, and the same standard
  deviation across the seven days, sqrt(0.4) in units of ``A_W`` on the per-second variance. That is
  ``k (1/7 - 1[Tue])`` and ``k (1[Fri] - 1/7)`` with ``k = 7 sqrt(0.4 / 6)``: the moved day at
  ∓1.549, the rest at ±0.258.

Each replicate r draws from ``default_rng([seed, stream(weekly_1), r])``, the production weekly
arm's stream until 2026-10-21 (``DESIGN_MEASUREMENT_STREAMS``; the arm draws a fresh one since
amendment 2026-10-21, because this measurement chose on it), so the three profiles see the same null fields and gaps and differ only in their
shape: a paired comparison. The weekly structure is deterministic (the era, seasonal, New-Year,
diurnal and burst amplitudes are 0, and nothing is drawn after the structure), so its covariates are
computed once.

Runs at
-------
``fd2f983``, the commit its records name; there it reproduces them exactly. At HEAD it refuses the
calendar they were read on (file sha256 ``0a387eb8…``, events digest ``e34d7c83…``; the pin moved
to the re-registered calendar with amendment 2026-10-10, second entry), and its ``_headline_p`` is the adopted §6.6 test, not the whole-day
``full`` rule it measured, so its built-in weekend control fails against the 2026-10-07 record. Its
stream helper still draws the recorded fields. The ``scripts/`` round, lens 2, C1.

**Before any re-run** (the ``scripts/`` round, chunk 4a, lens 3, I5): ``summarise`` reads its
parts' p-values and checks only that they tile the replicates from 0. It does not compare the
parts' ``plan``, ``events_sha256``, ``response``, ``profile_values`` or ``git_head``, and it
recomputes the arm bar for whatever count arrives, so two parts from different calendars, or a
short run against a bar the plan never fixed, read as the measurement. The 2026-10-07 records are
one 9,900-value part per profile, at ``fd2f983`` on events digest ``e34d7c83…``, so they were not
exposed. A re-run should refuse parts that differ in any of those fields and read 133 only at
9,900. ``run`` also writes its output before the weekend control is checked, so a failed control
leaves a file ``summarise`` will read if it is named.

How it is read (fixed before the run, 2026-10-07)
-------------------------------------------------
Each profile runs 9,900 replicates and is read at 0.01 against (a)'s own arm rule: 133 or more
rejections is significant inflation under a one-sided exact binomial at 0.005 / 8, as it would be
for a registered arm. Either answer is recorded and taken to the project lead; neither changes the
registered control, which passed, or any cut.

- **Both under 133:** the 0.01 tail holds under these shapes at the modelled weekly size too, and the
  proxy's edge ranking does not translate into inflation at that size. Disclosed.
- **Either at 133 or more:** the shift null's 0.01 tail depends on the shape of weekly structure the
  archive may carry, at a size (a-ii) already models. That is a protocol question for the project
  lead (any remedy is an amendment, and is measured before it is adopted).

The rate at other sizes is not measured here; the CDF and the pairing with ``weekly_1`` are
reported beside the rate.

Usage::

    python scripts/study1_phase4_weekday_profiles.py run --profile P --calendar C --response R \
        --first F --count N --workers W --out FILE [--check-record weekly_1_record.json]
    python scripts/study1_phase4_weekday_profiles.py summarise FILE... [--baseline weekly_1_record]
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import socket
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy import stats

from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    plan_record,
    production_plan,
)
from gcpsig.controls.phase4_fields import (
    A_W,
    WEEKDAY_VALUE,
    WEEKEND_VALUE,
    RealisedStructure,
    StructureCovariates,
    StructureResponse,
    covariates_from,
    null_substrate_scores,
    production_keep_mask,
    structured_scores,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    DESIGN_MEASUREMENT_STREAMS,
    TYPE_I_ARM_SIZE,
    _headline,
    _headline_p,
    binomial_fail_at,
    events_digest,
)

_ARM = "weekly_1"
_K = 7.0 * math.sqrt(0.4 / 6.0)
_TUE, _FRI = 1, 4
_CDF_AT = (0.001, 0.005, 0.01, 0.02, 0.05, 0.10, 0.25, 0.50)


def profile(name: str) -> npt.NDArray[np.float64]:
    """Return the named profile's value for Monday .. Sunday, in units of ``A_W``."""
    day = np.arange(7)
    if name == "weekend":
        return np.where(day >= 5, WEEKEND_VALUE, WEEKDAY_VALUE).astype(np.float64)
    if name == "tuesday_low":
        return _K * (1.0 / 7.0 - (day == _TUE))
    if name == "friday_high":
        return _K * ((day == _FRI) - 1.0 / 7.0)
    raise ValueError(f"unknown profile {name!r}")


def covariates(name: str) -> StructureCovariates:
    """Return the profile's per-window covariates on the production grid, as ``realise_structure``."""
    grid = production_plan().grid
    weekday = np.array([(grid.start + timedelta(days=d)).weekday() for d in range(grid.n_days)])
    # realise_structure's weekly factor is 1 + weekly * A_W * shape; weekly = 1.0, and the other
    # factors are exactly 1.0 at zero amplitude, so this is its var_day bit for bit.
    var_day = 1.0 + 1.0 * A_W * profile(name)[weekday]
    zeros = np.zeros(grid.n_days)
    none = np.empty(0, dtype=np.int64)
    return covariates_from(
        RealisedStructure(
            grid=grid,
            var_day=var_day,
            mean_day=zeros,
            lag_day=zeros,
            diurnal=0.0,
            burst_starts=none,
            burst_ends=none,
        )
    )


_CONTEXT: dict[str, Any] = {}


def _rng(seed: int, stream: str, replicate: int) -> np.random.Generator:
    """Draw as recorded: the control's stream for ``stream`` until 2026-10-21 (amendment 2026-10-21)."""
    return np.random.default_rng([seed, DESIGN_MEASUREMENT_STREAMS[stream], replicate])


def _one(r: int) -> float:
    """One replicate in a worker, as ``phase4_type_i_block`` drew it for ``weekly_1`` until 2026-10-21."""
    plan = _CONTEXT["plan"]
    rng = _rng(plan.seed, _ARM, r)
    scores = null_substrate_scores(plan.grid.n_windows, rng)
    keep = production_keep_mask(plan.grid.n_windows, rng)
    scores = structured_scores(scores, _CONTEXT["covariates"], _CONTEXT["response"])
    return _headline_p(plan.grid, scores, keep, _CONTEXT["headline"])


def _git_head() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


def cmd_run(args: argparse.Namespace) -> int:
    """Run a replicate range of one profile and write its values."""
    plan = production_plan()
    events = load_main_set_calendar(Path(args.calendar))
    doc = json.loads(Path(args.response).read_text(encoding="utf-8"))
    if doc["plan"] != plan_record(plan):
        raise SystemExit(f"FATAL: {args.response} was fitted under another plan")
    response = StructureResponse(**doc["response"])
    _CONTEXT.update(
        plan=plan,
        headline=_headline(events),
        response=response,
        covariates=covariates(args.profile),
    )
    replicates = list(range(args.first, args.first + args.count))
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    if args.workers > 1:
        with mp.get_context("fork").Pool(args.workers) as pool:
            values = pool.map(_one, replicates, chunksize=1)
    else:
        values = [_one(r) for r in replicates]
    out = {
        "profile": args.profile,
        "profile_values": profile(args.profile).tolist(),
        "stream_arm": _ARM,
        "first": args.first,
        "count": args.count,
        "values": values,
        "plan": plan_record(plan),
        "events_sha256": events_digest(events),
        "response": asdict(response),
        "provenance": {
            "git_head": _git_head(),
            "host": socket.gethostname(),
            "started": started.isoformat(),
            "wall_s": time.perf_counter() - t0,
            "workers": args.workers,
        },
    }
    path = Path(args.out)
    with path.open("x", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"{args.profile}: {len(values)} values in {out['provenance']['wall_s']:.0f} s -> {path}")
    if args.check_record:
        rec = json.loads(Path(args.check_record).read_text(encoding="utf-8"))
        if rec["task"]["label"] != _ARM or rec["task"]["first"] != 0:
            raise SystemExit(f"FATAL: {args.check_record} is not the {_ARM} record")
        ref = np.asarray(rec["values"][args.first : args.first + args.count])
        mine = np.asarray(values)
        if ref.size != mine.size:
            raise SystemExit("FATAL: the record does not cover this replicate range")
        print(
            f"check against {args.check_record}: {int(np.sum(ref == mine))} of {mine.size} "
            f"identical, largest |difference| {float(np.max(np.abs(ref - mine))):.3g}"
        )
        if args.profile == "weekend" and not np.array_equal(ref, mine):
            print("FATAL: the weekend control does not reproduce the production weekly_1 record")
            return 4
    return 0


def _read(paths: list[str]) -> dict[str, npt.NDArray[np.float64]]:
    """Concatenate each profile's runs in replicate order, refusing gaps and overlaps."""
    runs: dict[str, list[tuple[int, list[float]]]] = {}
    for p in paths:
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        runs.setdefault(doc["profile"], []).append((doc["first"], doc["values"]))
    out = {}
    for name, parts in runs.items():
        parts.sort()
        expect = 0
        values: list[float] = []
        for first, vals in parts:
            if first != expect:
                raise SystemExit(f"FATAL: {name} has a gap or overlap at replicate {expect}")
            values += vals
            expect = first + len(vals)
        out[name] = np.asarray(values)
    return out


def cmd_summarise(args: argparse.Namespace) -> int:
    """Print each profile's rate at 0.01, its CDF, and the paired comparison with ``weekly_1``."""
    arms = _read(args.files)
    if args.baseline:
        rec = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        arms = {"weekly_1 (record)": np.asarray(rec["values"]), **arms}
    print("arm".ljust(20) + "".join(f"{q:>8}" for q in _CDF_AT) + "   mean")
    for name, p in arms.items():
        print(
            name.ljust(20)
            + "".join(f"{np.mean(p < q):8.4f}" for q in _CDF_AT)
            + f"  {p.mean():.3f}"
        )
    for name, p in arms.items():
        n, k = p.size, int(np.sum(p < 0.01))
        lo, hi = stats.binomtest(k, n).proportion_ci(method="wilson")
        fail_at = binomial_fail_at(n, 0.01, TYPE_I_ARM_SIZE)
        print(
            f"{name}: {k}/{n} = {k / n:.4f} at 0.01, Wilson 95% [{lo:.4f}, {hi:.4f}], "
            f"P(X >= k | 0.01) = {stats.binom.sf(k - 1, n, 0.01):.3g}, "
            f"(a)'s rule would fail at {fail_at}"
        )
    if args.baseline:
        base = arms["weekly_1 (record)"]
        for name, p in arms.items():
            if name.startswith("weekly_1") or p.size > base.size:
                continue
            b = base[: p.size]
            both = int(np.sum((p < 0.01) & (b < 0.01)))
            only_new, only_base = (
                int(np.sum((p < 0.01) & (b >= 0.01))),
                int(np.sum((p >= 0.01) & (b < 0.01))),
            )
            rho = stats.spearmanr(p, b).statistic
            print(
                f"{name} vs weekly_1, paired over {p.size}: both {both}, only {name} {only_new}, "
                f"only weekly_1 {only_base}; Spearman {rho:.3f}"
            )
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--profile", required=True, choices=("weekend", "tuesday_low", "friday_high"))
    r.add_argument("--calendar", required=True)
    r.add_argument("--response", required=True)
    r.add_argument("--first", type=int, default=0)
    r.add_argument("--count", type=int, required=True)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--out", required=True)
    r.add_argument("--check-record", default=None)
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summarise")
    s.add_argument("files", nargs="+")
    s.add_argument("--baseline", default=None)
    s.set_defaults(fn=cmd_summarise)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
