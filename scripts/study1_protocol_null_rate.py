r"""Measure how often Study 1's confirmatory tree names a positive outcome when nothing is there.

Why this exists
---------------
On 2026-10-09 the owner asked whether the reanalysis commits the ISIS-2 "star signs" error. The
answer gave the confirmatory core a clean bill: Test A is required for any rejection, the zones
are strict, and the exploratory ledger gates nothing. It also named the number a sceptic would
compute first, and which nobody had computed: with thirteen named outcomes and three independent
routes to a positive one (Test A, Phase 4, Phase 5), what is the chance that the whole tree
reports *something* when nothing is there? The chat put it at "low single digits at most",
unmeasured. The owner asked for it to be measured.

What it runs
------------
Per replicate, the complete null at the §9 geometry: 450 event and 4,500 baseline windows, all
from the binomial null (ρ = 0), with 30 eggs, T = 900 s, τ_s = 3, depth 5 and B = 10,000. It is
built from the production pieces in the order ``_run_replicate`` uses them, and each subjob's first
replicate is checked equal to ``_run_replicate`` before its record counts.

- **Test A.** ``fast_linear_level_permutation_test`` at the provisional c = 0.5.
- **Test B.** The max-statistic p is read from the same draws. Production's Test B consumes the RNG
  exactly as that fast path does, so with one seed the draws are the same; ``check`` asserts the
  per-level p-values equal ``run_test_b_on_features``'s. The Bonferroni fallback of §10 is reported
  beside it.
- **Phase 5.** The three summaries and the joint RBF, as ``_run_replicate`` runs them.
- **Test C.** Production ``run_test_c_on_features``, the nested 5×5-CV AUC, on every replicate in
  which Test A is marginal (the only zone where C can move a replicate into or out of rejection)
  and on an unconditional subsample (replicates 0–479). Elsewhere C is read as a clean null. That
  default decides the routing between Outcomes 2 and 11 beside a clean-null A, and between a
  strong and a suggestive rejection beside a clean A, but no positive count. *(Corrected
  2026-10-23: this said C moves the verdict only when A is marginal; it moves it in three of
  A's four zones. The `scripts/` round, chunk 4a, lens 2, C3.)* That subsample stands in for the label-permutation null, which is
  unbuilt (registry ``s1-test-c-label-permutation``, absent). Under the complete null the AUC's
  distribution across replicates is its permutation distribution.

Phase 4 is not simulated here. Its null comes from the §6.8.5 stationary arm already run 9,900
times (M2's ``null_substrate``, with Q, and M4's min-p · H · W at §5.3's centre, the design read
out 2026-10-09). It is combined with the rest under independence. That overstates the chance of
any positive outcome if, as expected, the routes are positively associated.

The reading (fixed before any replicate)
----------------------------------------
**Zones** follow §7.1 with the provisional pre-lock values of job 990257
(``docs/phase6_diagnostics.md`` 2026-08-24):

- c = 0.5;
- the §9.2 threshold, 2.587×10⁻⁴;
- the Test-C AUC floor, 0.540;
- the Phase-5 joint-RBF floor, 2.239×10⁻³.

The event-bootstrap CI is unbuilt, so p ≥ 0.20 reads as clean null. That can only add Outcome 8.

**The verdict** is production ``combined_verdict`` with Test D robust. D only chooses between
positive outcomes.

**Phase 5 is "relational"** when its zone is a clean rejection (strict). The lenient reading, a
clean or marginal zone, is reported beside it, since no rule maps the zone to the ternary input.

**Positive outcomes**, the classes of the named outcomes, are counted three ways:

- **Phase-3 rejection.** Strong rejection, suggestive confirmation or fragile signal. It routes
  among Outcomes 1, 3, 4, 6, 7 and 12 and §7.5 by Test D, the gate, the §7.6 locus and Phases
  4/5, none of which is run here.
- **Production routing.** ``assemble_base_outcome`` on the rest, giving Outcome 8 or 13. Enrichment
  beside a marginal Test A goes to §7.5 since amendment 2026-11-06; the combination still counts it.
- **Event-linked positive.** Either of the two above. "Any positive" adds Outcome 5.

**Headline:** P(event-linked positive) with the strict Phase 5, the max-statistic B and the adopted
Phase-4 test, under independence. Every alternative reading is reported beside it. The comparison
is the chat's "low single digits at most".

Usage::

    python scripts/study1_protocol_null_rate.py check
    python scripts/study1_protocol_null_rate.py run --out OUT --subjob 0 --n-subjobs 4 --workers 12
    python scripts/study1_protocol_null_rate.py summarise --out OUT --m2 M2.json --m4 M4.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.event_set_calibration import (
    _N_CHANNELS,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_T_SECONDS,
    _c_weights,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    _simulate_group,
    fast_linear_level_permutation_test,
    fast_rbf_permutation_test,
)
from gcpsig.network.phase5 import _child_seeds, _standardise_pooled
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.signature import _level_offsets
from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.outcome import (
    GenuinenessGate,
    OutcomeInputs,
    Phase5Resolution,
    assemble_base_outcome,
)
from gcpsig.supervised.test_b import run_test_b_on_features
from gcpsig.supervised.test_c import (
    auc_interval_above_chance,
    permutation_shift_interval,
    run_test_c_on_features,
)

#: Seed arm of this measurement under ``RNG_SEED`` (the calibration uses 1-7, 9, 10 and 12, the
#: sub-path scripts 8 and 11, the splice run 20). Its own slot: it reproduces the calibration's
#: construction, not its draws (chunk 4a, lens 2, C4).
MEASUREMENT_ARM: Final[int] = 21
N_EGGS: Final[int] = 30
DEPTH: Final[int] = 5
B_PERM: Final[int] = 10_000
N_REPLICATES: Final[int] = 1_920
#: Replicates ``r < N_UNCONDITIONAL_C`` run Test C whatever Test A's zone: the stand-in null.
N_UNCONDITIONAL_C: Final[int] = 480

#: Provisional pre-lock values, job 990257 (``docs/phase6_diagnostics.md`` 2026-08-24).
C_LOCKED: Final[float] = 0.5
THRESHOLD: Final[float] = 2.587e-4
AUC_FLOOR: Final[float] = 0.540
P5_FLOOR: Final[float] = 2.239e-3
#: §6.6 / Appendix A, and §7.4 Outcome 5's band (``docs/phase4_diagnostics.md`` 2026-09-26).
P4_ALPHA: Final[float] = 0.01
Q_BAND: Final[float] = 18.42

REJECTIONS: Final[frozenset[Verdict]] = frozenset(
    {Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION, Verdict.FRAGILE_SIGNAL}
)


def spec_for(r: int, *, small: bool = False) -> _ReplicateSpec:
    """Return replicate ``r``'s production spec (``small``: the check's tiny geometry)."""
    if small:
        return _ReplicateSpec(
            master_seed=RNG_SEED,
            arm=MEASUREMENT_ARM,
            rho=0.0,
            c_phi=C_LOCKED,
            replicate=r,
            m_events=12,
            n_baseline_per_event=3,
            T_seconds=60,
            n_eggs=4,
            depth=DEPTH,
            B=300,
            chunk_size=DEFAULT_CHUNK_SIZE,
            with_phase5=True,
            sub_window_tau=SUBPATH_TAU_HEADLINE,
        )
    return _ReplicateSpec(
        master_seed=RNG_SEED,
        arm=MEASUREMENT_ARM,
        rho=0.0,
        c_phi=C_LOCKED,
        replicate=r,
        m_events=DEFAULT_M_EVENTS,
        n_baseline_per_event=DEFAULT_N_BASELINE_PER_EVENT,
        T_seconds=DEFAULT_T_SECONDS,
        n_eggs=N_EGGS,
        depth=DEPTH,
        B=B_PERM,
        chunk_size=DEFAULT_CHUNK_SIZE,
        with_phase5=True,
        sub_window_tau=SUBPATH_TAU_HEADLINE,
    )


def _features(spec: _ReplicateSpec) -> dict[str, Any]:
    """Simulate one replicate's two groups exactly as ``_run_replicate`` does."""
    rep_seq = _replicate_seed_seq(spec)
    ev_seq, bl_seq, ta_seq, p5_seq = rep_seq.spawn(4)
    (c_seq,) = rep_seq.spawn(1)
    x, ev_triples, _ = _simulate_group(
        rho=spec.rho,
        n_windows=spec.m_events,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=ev_seq,
        chunk_size=spec.chunk_size,
        with_triples=True,
        sub_window_tau=spec.sub_window_tau,
        injection=spec.injection,
        with_d2=spec.with_d2,
    )
    y, bl_triples, _ = _simulate_group(
        rho=0.0,
        n_windows=spec.m_events * spec.n_baseline_per_event,
        T_seconds=spec.T_seconds,
        n_eggs=spec.n_eggs,
        depth=spec.depth,
        seed_seq=bl_seq,
        chunk_size=spec.chunk_size,
        with_triples=True,
        sub_window_tau=spec.sub_window_tau,
        with_d2=spec.with_d2,
    )
    return {
        "x": x,
        "y": y,
        "ev_triples": ev_triples,
        "bl_triples": bl_triples,
        "ta_seed": int(ta_seq.generate_state(1, dtype=np.uint32)[0]),
        "p5_seed": int(p5_seq.generate_state(1, dtype=np.uint32)[0]),
        "c_seed": int(c_seq.generate_state(1, dtype=np.uint32)[0]),
    }


def test_b_from_levels(
    level_observed: npt.NDArray[np.float64], level_permuted: npt.NDArray[np.float64], c: float
) -> dict[str, Any]:
    """Test B on Test A's draws: per-level unadjusted and max-statistic p, the zone p, the fallback.

    Production's Test B computed, on φ-weighted levels, ``(1 + #{T_perm[b, n] ≥ T_obs[n]}) / (B +
    1)`` and ``(1 + #{max_n T_perm[b, n] ≥ T_obs[n]}) / (B + 1)`` when this measurement ran. The
    zone p (§7.2, "max-statistic (Westfall–Young) permutation p across levels") is the smallest
    adjusted p, which is the max statistic's own p. Amendment 2026-11-13 standardised each level
    before the maximum; this frozen instrument keeps the reduction it was run with.
    """
    w = _c_weights(c, level_observed.shape[0])
    obs = level_observed * w
    perm = level_permuted * w
    b = perm.shape[0]
    unadj = (1.0 + np.sum(perm >= obs[None, :], axis=0)) / (b + 1.0)
    pmax = perm.max(axis=1)
    fwer = (1.0 + np.sum(pmax[:, None] >= obs[None, :], axis=0)) / (b + 1.0)
    return {
        "p_unadj": unadj.tolist(),
        "p_fwer": fwer.tolist(),
        "p_maxstat": float(fwer.min()),
        "p_bonferroni": float(min(1.0, obs.size * float(unadj.min()))),
        "null_argmax_counts": np.bincount(perm.argmax(axis=1), minlength=obs.size).tolist(),
    }


def run_one(spec: _ReplicateSpec, *, run_c: bool | None = None) -> dict[str, Any]:
    """One replicate: Tests A and B, Phase 5, and Test C where it can matter."""
    t0 = time.perf_counter()
    f = _features(spec)
    offsets = _level_offsets(_N_CHANNELS, spec.depth)
    level = fast_linear_level_permutation_test(
        f["x"], f["y"], offsets=offsets, B=spec.B, seed=f["ta_seed"]
    )
    test_a = level.as_permutation_result(spec.c_phi)
    w = _c_weights(spec.c_phi, spec.depth)
    rec: dict[str, Any] = {
        "r": spec.replicate,
        "test_a_p": test_a.p_value,
        "test_a_mmd": test_a.observed,
        "level_mmds": [float(v) for v in level.level_observed * w],
        "test_b": test_b_from_levels(level.level_observed, level.level_permuted, spec.c_phi),
    }
    seeds = _child_seeds(f["p5_seed"], 5)
    summary_ps = []
    for col in range(3):
        res = fast_linear_level_permutation_test(
            f["ev_triples"][:, col : col + 1],
            f["bl_triples"][:, col : col + 1],
            offsets=[(0, 1)],
            B=spec.B,
            seed=seeds[col],
        )
        summary_ps.append(res.p_value_at_c(1.0))
    ev_std, bl_std = _standardise_pooled(f["ev_triples"], f["bl_triples"])
    joint = fast_rbf_permutation_test(ev_std, bl_std, B=spec.B, seed=seeds[3])
    rec.update(p5_joint_p=joint.p_value, p5_joint_mmd=joint.observed, p5_summary_ps=summary_ps)
    zone_a = zone_of(
        test_a.p_value,
        effect_exceeds_threshold=test_a.observed > THRESHOLD,
        effect_ci_excludes_null=False,
    )
    rec["zone_a"] = zone_a.value
    if run_c is None:
        run_c = spec.replicate < N_UNCONDITIONAL_C or zone_a is Zone.MARGINAL
    if run_c:
        tc = run_test_c_on_features(f["x"], f["y"], depth=spec.depth, seed=f["c_seed"])
        rec["test_c"] = {
            "auc": float(tc.full_signature_auc),
            "ci": [float(v) for v in tc.full_signature_auc_ci],
            "chance_consistent": bool(tc.chance_consistent),
            "reason": "unconditional" if spec.replicate < N_UNCONDITIONAL_C else "a_marginal",
        }
    else:
        rec["test_c"] = None
    rec["seconds"] = time.perf_counter() - t0
    return rec


def identity_with_production(spec: _ReplicateSpec, rec: dict[str, Any]) -> bool:
    """Return whether this replicate's shared fields equal production ``_run_replicate`` exactly."""
    ref = _run_replicate(spec)
    return bool(
        ref.test_a_p == rec["test_a_p"]
        and ref.test_a_mmd == rec["test_a_mmd"]
        and list(ref.level_mmds) == rec["level_mmds"]
        and ref.p5_joint_p == rec["p5_joint_p"]
        and ref.p5_joint_mmd == rec["p5_joint_mmd"]
        and list(ref.p5_summary_ps or ()) == rec["p5_summary_ps"]
    )


def _work(args: tuple[int, bool, bool]) -> dict[str, Any]:
    r, verify, small = args
    spec = spec_for(r, small=small)
    rec = run_one(spec)
    if verify:
        rec["identity_with_production"] = identity_with_production(spec, rec)
    return rec


def run_inputs(*, small: bool) -> dict[str, str]:
    """Return what a replicate is computed from: the commit and the replicate spec's digest.

    The spec is ``spec_for``'s, without the replicate index, so it holds the geometry, B, the arm,
    c and the seed. A resume across a commit is refused even when only documents changed: the
    driver pins one commit, and a refusal is loud where a mixed set is not (lens 8, L1).
    """
    spec = asdict(spec_for(0, small=small))
    spec.pop("replicate")
    digest = hashlib.sha256(json.dumps(spec, sort_keys=True, default=str).encode()).hexdigest()
    return {"git_head": str(provenance()["git_head"]), "spec_sha256": digest}


def cmd_run(args: argparse.Namespace) -> int:
    """Run this subjob's replicates, resumably; each invocation checks its first one."""
    out = Path(args.out) / "records"
    out.mkdir(parents=True, exist_ok=True)
    if args.n_subjobs < 1 or not 0 <= args.subjob < args.n_subjobs:
        print(f"FATAL: subjob {args.subjob} is not in [0, {args.n_subjobs})", file=sys.stderr)
        return 2
    count = int(args.count) if args.count is not None else N_REPLICATES
    mine = [r for r in range(count) if r % args.n_subjobs == args.subjob]
    todo = [r for r in mine if not (out / f"rep_{r:05d}.json").exists()]
    # A resume adopts what is on disk, so what is there must be this run's: the same commit and
    # replicate spec (which holds B and the geometry) and the same subjob count. Unstamped records,
    # the 2026-10-09 set's shape, say neither, so no resume onto them is legitimate (chunk 4a,
    # lens 3, I2; lens 8, L1: a resume across a code change mixed two constructions at exit 0).
    inputs = run_inputs(small=bool(args.small))
    for r in sorted(set(mine) - set(todo)):
        held = json.loads((out / f"rep_{r:05d}.json").read_text())
        if held.get("inputs") != inputs or held.get("n_subjobs") != args.n_subjobs:
            print(f"FATAL: rep_{r:05d}.json was not run with this run's inputs", file=sys.stderr)
            return 4
    # Each invocation checks its own first replicate against production, so a resume is checked
    # too, not only the subjob's first run (lens 8, L1).
    first = todo[0] if todo else None
    print(f"subjob {args.subjob}/{args.n_subjobs}: {len(todo)} of {len(mine)} to run", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        # Written as each finishes, not in submission order: a walltime kill loses only the
        # replicates still running.
        futures = [ex.submit(_work, (r, r == first, bool(args.small))) for r in todo]
        for fut in as_completed(futures):
            rec = fut.result() | {"inputs": inputs, "n_subjobs": args.n_subjobs}
            path = out / f"rep_{rec['r']:05d}.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(rec))
            os.replace(tmp, path)
            print(
                f"r={rec['r']} {rec['seconds']:.0f}s zone_a={rec['zone_a']} "
                f"c={'yes' if rec['test_c'] else 'no'} id={rec.get('identity_with_production')}",
                flush=True,
            )
            if rec.get("identity_with_production") is False:
                print("FATAL: replicate differs from production _run_replicate", file=sys.stderr)
                ex.shutdown(wait=False, cancel_futures=True)
                return 4
    return 0


# --------------------------------------------------------------------------------------------
# The read-out
# --------------------------------------------------------------------------------------------


def wilson(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    """Return the Wilson score interval for ``k`` successes in ``n``."""
    if n == 0:
        return [math.nan, math.nan]
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [centre - half, centre + half]


def rate(k: int, n: int) -> dict[str, Any]:
    """Return a count, its rate and its Wilson interval."""
    return {"k": k, "n": n, "p": k / n if n else math.nan, "wilson95": wilson(k, n)}


def record_problems(recs: list[dict[str, Any]]) -> list[str]:
    """Return why ``recs`` are not one complete run of this measurement; empty if they are.

    The headline is a rate over the planned replicates, so the read-out refuses a set that is
    partial, duplicated or past the plan, holds a replicate drawn at another permutation count
    (``--small``), whose records name different inputs, or whose identity checks, all True, do
    not reach every subjob. Records from before the stamps (the 2026-10-09 set) are read as one
    set, with one subjob per identity check at its subjob's first replicate (chunk 4a, lens 3, I2;
    lens 8, L1).
    """
    problems = []
    rs = sorted(int(rec["r"]) for rec in recs)
    if rs != list(range(N_REPLICATES)):
        problems.append(
            f"replicates are not 0-{N_REPLICATES - 1} once each: {len(rs)} records, "
            f"{len(set(rs))} distinct"
        )
    perms = {int(sum(rec["test_b"]["null_argmax_counts"])) for rec in recs}
    if perms != {B_PERM}:
        problems.append(f"permutation counts {sorted(perms)}, not {B_PERM}")
    checks = {
        int(rec["r"]): rec["identity_with_production"]
        for rec in recs
        if "identity_with_production" in rec
    }
    if len({json.dumps(rec.get("inputs"), sort_keys=True) for rec in recs}) > 1:
        problems.append("the records were computed from different inputs")
    stamps = {rec.get("n_subjobs") for rec in recs}
    if len(stamps) > 1:
        problems.append(f"records carry different subjob counts {sorted(stamps, key=str)}")
    stamped = next(iter(stamps)) if len(stamps) == 1 else None
    if stamped is not None:
        # Each invocation checks its first replicate, so each subjob has at least one check.
        covered = {r % int(stamped) for r in checks} == set(range(int(stamped)))
    else:
        # Unstamped records come from first runs only: one check per subjob, at r = 0 ... k - 1.
        covered = bool(checks) and sorted(checks) == list(range(len(checks)))
    if not checks or not all(checks.values()) or not covered:
        problems.append(f"identity checks {checks} do not cover every subjob, all True")
    return problems


def phase4_problems(m2: dict[str, Any], m4: dict[str, Any]) -> list[str]:
    """Return why M2's and M4's records cannot be paired by row; empty if they can.

    The combination pairs them by replicate index, which holds only if both cover the same
    replicates of the same plan on the same calendar (chunk 4a, lens 3, I2).
    """
    problems = []
    if m2["arm"] != "null_substrate" or m4["arm"] != "null_substrate":
        problems.append("Phase-4 records are not the stationary arm")
    for key in ("first", "count", "plan", "events_sha256"):
        if m2.get(key) != m4.get(key):
            problems.append(f"M2 and M4 differ in {key}")
    if not len(m2["p"]) == len(m2["q"]) == len(m4["p"]) == m2.get("count"):
        problems.append("M2's and M4's rows do not match their count")
    return problems


def _phase4_input(path: Path, doc: dict[str, Any]) -> dict[str, Any]:
    """Name a Phase-4 record in the summary: which file, and which calendar and plan it read."""
    return {
        "path": str(path),
        "md5": hashlib.md5(path.read_bytes()).hexdigest(),
        "events_sha256": doc.get("events_sha256"),
        "plan": doc.get("plan"),
    }


def cmd_summarise(args: argparse.Namespace) -> int:
    """Read the records out under the pre-fixed reading; exits 4 if a check failed.

    The summary names its inputs, and an existing one is refused rather than replaced: the dated
    read-out sits beside the records it reads, so a re-read on other Phase-4 records (the
    re-registered calendar's, say) would otherwise rewrite it in place (lens 8, L2).
    """
    summary_path = Path(args.out) / "summary.json"
    if summary_path.exists():
        print(
            f"FATAL: {summary_path} exists; move it aside to read the records again",
            file=sys.stderr,
        )
        return 4
    recs = [
        json.loads(p.read_text()) for p in sorted((Path(args.out) / "records").glob("rep_*.json"))
    ]
    n = len(recs)
    if n == 0:
        print("no records", file=sys.stderr)
        return 4
    checks = [rec["identity_with_production"] for rec in recs if "identity_with_production" in rec]
    problems = record_problems(recs)
    for msg in problems:
        print(f"FATAL: {msg}", file=sys.stderr)
    if problems:
        return 4
    # Test C's stand-in null: the unconditional subsample's AUCs, leave-one-out.
    uncond = {
        rec["r"]: rec["test_c"]["auc"]
        for rec in recs
        if rec["test_c"] and rec["test_c"]["reason"] == "unconditional"
    }
    null_aucs = np.array(sorted(uncond.values()))

    def p_c(rec: dict[str, Any]) -> float:
        auc = rec["test_c"]["auc"]
        pool = (
            null_aucs
            if rec["r"] not in uncond
            else np.delete(null_aucs, int(np.searchsorted(null_aucs, uncond[rec["r"]])))
        )
        return float((1 + np.count_nonzero(pool >= auc)) / (pool.size + 1))

    def c_interval(rec: dict[str, Any]) -> tuple[float, float]:
        # §6.3's interval, the permutation shift (amendment 2026-11-19), on the stand-in null p_c
        # reads, so the p and the interval read one null, as they read one set of permutations on
        # the archive. The per-fold t-interval the records hold (`ci`) is no longer §6.3's.
        auc = rec["test_c"]["auc"]
        pool = (
            null_aucs
            if rec["r"] not in uncond
            else np.delete(null_aucs, int(np.searchsorted(null_aucs, uncond[rec["r"]])))
        )
        return permutation_shift_interval(auc, pool)

    m2 = json.loads(Path(args.m2).read_text())
    m4 = json.loads(Path(args.m4).read_text())
    unpaired = phase4_problems(m2, m4)
    for msg in unpaired:
        print(f"FATAL: {msg}", file=sys.stderr)
    if unpaired:
        return 4
    q = np.array(m2["q"], dtype=float)
    p4 = {
        "adopted_minp53_HW": np.array([row[m4["configs"].index("minp53")] for row in m4["p"]]),
        "registered_full_HD": np.array([row[m2["configs"].index("full.H.D")] for row in m2["p"]]),
    }
    n4 = q.size
    out: dict[str, Any] = {"replicates": n, "phase4_replicates": n4, "identity_checks": len(checks)}
    out["inputs"] = {
        "records": recs[0].get("inputs"),
        "m2": _phase4_input(Path(args.m2), m2),
        "m4": _phase4_input(Path(args.m4), m4),
    }

    readings: dict[str, Any] = {}
    for b_key in ("p_maxstat", "p_bonferroni"):
        for p5_mode in ("strict", "lenient"):
            routes: Counter[str] = Counter()
            r35 = np.zeros(n, dtype=bool)
            rejection = np.zeros(n, dtype=bool)
            for i, rec in enumerate(recs):
                za = zone_of(
                    rec["test_a_p"],
                    effect_exceeds_threshold=rec["test_a_mmd"] > THRESHOLD,
                    effect_ci_excludes_null=False,
                )
                zb = zone_of(
                    rec["test_b"][b_key],
                    effect_exceeds_threshold=rec["test_a_mmd"] > THRESHOLD,
                    effect_ci_excludes_null=False,
                )
                if rec["test_c"] is not None:
                    zc = zone_of(
                        p_c(rec),
                        effect_exceeds_threshold=rec["test_c"]["auc"] > AUC_FLOOR,
                        effect_ci_excludes_null=auc_interval_above_chance(c_interval(rec)),
                    )
                elif za is Zone.MARGINAL:
                    print(
                        f"FATAL: replicate {rec['r']} is A-marginal without Test C", file=sys.stderr
                    )
                    return 4
                else:
                    # Unrun C is read as a clean null. It is read: it splits Outcome 2 from 11 and a
                    # strong from a suggestive rejection, but moves no replicate into or out of a
                    # positive outcome (chunk 4a, lens 2, C3).
                    zc = Zone.CLEAN_NULL
                verdict = combined_verdict(za, zb, zc, window_robust=True)
                zp5 = zone_of(
                    rec["p5_joint_p"],
                    effect_exceeds_threshold=rec["p5_joint_mmd"] > P5_FLOOR,
                    effect_ci_excludes_null=False,
                )
                relational = zp5 is Zone.CLEAN_REJECTION or (
                    p5_mode == "lenient" and zp5 is Zone.MARGINAL
                )
                rejection[i] = verdict in REJECTIONS
                r35[i] = rejection[i] or (za is Zone.CLEAN_NULL and relational)
                if rejection[i]:
                    routes[f"phase3_{verdict.value}"] += 1
                    continue
                # Paired production routing against Phase-4 replicate i (independent draws).
                res = assemble_base_outcome(
                    OutcomeInputs(
                        verdict=verdict,
                        test_a_zone=za,
                        test_b_zone=zb,
                        test_c_zone=zc,
                        locus=None,
                        phase4_enrichment=bool(p4["adopted_minp53_HW"][i] < P4_ALPHA),
                        phase4_event_independent_anomalies=bool(q[i] > Q_BAND),
                        phase5=Phase5Resolution.RELATIONAL if relational else Phase5Resolution.NULL,
                        genuineness_gate=GenuinenessGate.NOT_APPLICABLE,
                        phase1_integrity_reproduced=True,
                    )
                )
                if res.outcome is not None:
                    key = f"outcome_{res.outcome.value}"
                elif res.section_7_5 is not None:
                    key = f"section_7_5:{res.section_7_5}"
                else:
                    key = f"undetermined:{res.undetermined}"
                routes[key] += 1
            k35, krej = int(r35.sum()), int(rejection.sum())
            per_test = {}
            for name, p4arr in p4.items():
                enr = p4arr < P4_ALPHA
                any4 = enr | (q > Q_BAND)
                p_r35 = k35 / n
                per_test[name] = {
                    "phase4_enrichment": rate(int(enr.sum()), n4),
                    "phase4_enrich_or_q": rate(int(any4.sum()), n4),
                    "event_linked_positive": 1 - (1 - p_r35) * (1 - enr.mean()),
                    "any_positive": 1 - (1 - p_r35) * (1 - any4.mean()),
                }
            readings[f"B={b_key}|P5={p5_mode}"] = {
                "phase3_rejection": rate(krej, n),
                "r35_rejection_or_outcome8": rate(k35, n),
                "paired_routing_counts": dict(sorted(routes.items())),
                "combined_under_independence": per_test,
            }
    out["readings"] = readings
    out["headline"] = readings["B=p_maxstat|P5=strict"]["combined_under_independence"][
        "adopted_minp53_HW"
    ]["event_linked_positive"]

    za_all = [
        zone_of(
            rec["test_a_p"],
            effect_exceeds_threshold=rec["test_a_mmd"] > THRESHOLD,
            effect_ci_excludes_null=False,
        )
        for rec in recs
    ]
    out["test_a_zones"] = dict(Counter(z.value for z in za_all))
    out["test_a_p_lt_0.05"] = rate(sum(rec["test_a_p"] < 0.05 for rec in recs), n)
    out["test_a_p_lt_0.005"] = rate(sum(rec["test_a_p"] < 0.005 for rec in recs), n)
    out["test_a_mmd_gt_threshold"] = rate(sum(rec["test_a_mmd"] > THRESHOLD for rec in recs), n)
    out["test_b_maxstat_p_lt_0.005"] = rate(
        sum(rec["test_b"]["p_maxstat"] < 0.005 for rec in recs), n
    )
    out["test_b_null_argmax_share"] = (
        np.sum([rec["test_b"]["null_argmax_counts"] for rec in recs], axis=0) / (n * B_PERM)
    ).tolist()
    out["p5_p_lt_0.005"] = rate(sum(rec["p5_joint_p"] < 0.005 for rec in recs), n)
    out["p5_mmd_gt_floor"] = rate(sum(rec["p5_joint_mmd"] > P5_FLOOR for rec in recs), n)
    out["test_c_unconditional"] = {
        "n": int(null_aucs.size),
        "auc_quantiles": {str(qq): float(np.quantile(null_aucs, qq)) for qq in (0.5, 0.95, 0.995)}
        if null_aucs.size
        else {},
        "auc_gt_floor": rate(int(np.sum(null_aucs > AUC_FLOOR)), int(null_aucs.size)),
    }
    out["test_c_runs"] = sum(rec["test_c"] is not None for rec in recs)
    out["seconds_per_replicate"] = float(np.mean([rec["seconds"] for rec in recs]))
    text = json.dumps(out, indent=2, default=float)
    with summary_path.open("x") as fh:
        fh.write(text)
    print(text)
    return 0


# --------------------------------------------------------------------------------------------
# The instrument checks
# --------------------------------------------------------------------------------------------


def cmd_check(_: argparse.Namespace) -> int:
    """Run before any replicate, at a tiny geometry; exits 4 on any failure."""
    failures = []
    for r in (0, 1):
        spec = spec_for(r, small=True)
        rec = run_one(spec, run_c=False)
        same = identity_with_production(spec, rec)
        print(f"replicate {r}: equal to production _run_replicate: {same}")
        if not same:
            failures.append(f"replicate {r} differs from _run_replicate")
        f = _features(spec)
        tb = run_test_b_on_features(
            f["x"],
            f["y"],
            depth=spec.depth,
            T_seconds=spec.T_seconds,
            c_phi=spec.c_phi,
            B=spec.B,
            seed=f["ta_seed"],
            exploratory_reason="instrument check of a dated measurement",
            tau=spec.sub_window_tau,
        )
        # This measurement read Test B's family-wise p as raw maxT, production's reduction when it
        # ran. Amendment 2026-11-13 standardised production's levels before the maximum, so only
        # the unadjusted per-level p's, which that amendment left alone, can still be checked.
        prod_unadj = [tb.level_p_values_unadjusted[n] for n in range(1, spec.depth + 1)]
        same_b = prod_unadj == rec["test_b"]["p_unadj"]
        print(
            f"replicate {r}: Test B unadjusted p-values equal to run_test_b_on_features: {same_b} "
            f"(this measurement's raw max-stat p {rec['test_b']['p_maxstat']:.4f})"
        )
        if not same_b:
            failures.append(
                f"replicate {r}: Test B differs ({prod_unadj} vs {rec['test_b']['p_unadj']})"
            )
    big = replace(spec_for(0), replicate=0)
    print(
        f"production geometry: {big.m_events} events, {big.m_events * big.n_baseline_per_event} "
        f"baselines, N={big.n_eggs}, T={big.T_seconds}, tau={big.sub_window_tau}, B={big.B}, c={big.c_phi}"
    )
    for msg in failures:
        print(f"FAIL: {msg}", file=sys.stderr)
    return 4 if failures else 0


def provenance() -> dict[str, Any]:
    """Return the run's git HEAD, host, time and versions."""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        ).stdout.strip()
    except OSError:
        head = ""
    return {
        "git_head": head,
        "host": platform.node(),
        "time": datetime.now(timezone.utc).isoformat(),
        "numpy": np.__version__,
        "python": sys.version.split()[0],
    }


def main() -> int:
    """Dispatch the command line."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--subjob", type=int, default=0)
    r.add_argument("--n-subjobs", type=int, default=1)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--count", type=int, default=None, help="smoke tests only")
    r.add_argument(
        "--small", action="store_true", help="smoke tests only: the check's tiny geometry"
    )
    s = sub.add_parser("summarise")
    s.add_argument("--out", required=True)
    s.add_argument("--m2", required=True, help="M2's null_substrate record (p by config, and q)")
    s.add_argument("--m4", required=True, help="M4's null_substrate record (minp53)")
    args = ap.parse_args()
    if args.cmd == "run":
        print(json.dumps(provenance()), flush=True)
    return int({"check": cmd_check, "run": cmd_run, "summarise": cmd_summarise}[args.cmd](args))


if __name__ == "__main__":
    raise SystemExit(main())
