"""Verification of the §7.6 correlation persistence conjunct — pre-committed 2026-09-18, before any replicate.

What is being verified
----------------------
``docs/preregistration_design_notes.md`` 2026-09-18 proposes that the §7.6
correlation region — the Outcome 4 / Outcome 1 locus — additionally require
``persistence_share < 0.5``: the part of the level-2 second-moment excess that is fresh each
second must be the majority. The project lead fixed that meaning of the label (the 1-second
timescale); the threshold follows from "majority", not from this run. This run **checks** the
conjunct through the real Test-B entry point at the production geometry: its criteria read the
persistence share on the 2026-08-24 correlation region directly, and the adopted predicate,
:func:`gcpsig.supervised.level_locus.in_correlation_region`, is recorded beside them, not read by
them (this said the run checked the conjunct "as implemented in" that predicate; review, chunk 5,
claims C3). It adopts nothing.

It is independent of the directional proposal pre-committed in 5c82b21: every criterion below
reads the correlation region only, conditional on the 2026-08-24 correlation region holding, so
its verdict means the same whichever directional region is eventually adopted. Each replicate
records both directional readings for the report.

Everything below — cells, sizes, replicate count, seed, criteria — is fixed in this commit.

The cells
---------
*Fresh each second* — the conjunct must leave the label in place — **gated for retention**:

- ``coherence_rho_w``, ``coherence_5rho_w`` — generator (ii) at the §6.8.7 anchor and 5× it;
- ``variance_inflation_1.03`` — generator (iii);
- ``coherence_5rho_w_factor_ar_0.2`` — inter-egg correlation whose shared factor has lag-1
  autocorrelation 0.2 (π = 0.233 in expectation, below the 0.5652 factor boundary).

*Persistent* — the conjunct must remove the label — **gated for exclusion**:

- ``mixed_push_netvar_matched`` — half the event windows shifted up by 0.0229σ per egg, half down
  (π = 2/3; this said 0.668, from a variance model 25× too large, claims C7): the disguise that
  prompted the amendment;
- ``temporal_ar_0.02`` — within-egg AR(1) (π = 1);
- ``coherence_rho_w_factor_ar_0.9`` — inter-egg correlation whose shared factor persists (π = 0.643).

*Reported, not gated* — where finite-sample noise or the boundary itself decides, so no criterion
can score them fairly: ``coherence_rho_star``, ``coherence_rho_w_factor_ar_0.2``,
``coherence_rho_w_factor_ar_0.5`` (π = 0.463), the three blends ``coherence_rho_w_plus_mixed_push``
at a push-to-coherence netvar ratio of ½, 1 and 2 (π = 0.40, 0.50, 0.57), and
``mixed_push_rho_star_equivalent`` (the mixed push only just detectable).

The pass criteria (all must hold)
---------------------------------
For each gated cell, let *base* be the live replicates (positive total) in which the 2026-08-24
correlation region holds, and *removed* those of them the conjunct removes (π̂ ≥ 0.5).

1. **Retention** — every retention cell: removed ≤ :data:`RETENTION_MAX_REMOVAL` of base.
2. **Exclusion** — every exclusion cell: removed ≥ :data:`EXCLUSION_MIN_REMOVAL` of base.
3. **Coverage** — every gated cell: base ≥ :data:`COVERAGE_MIN` of live replicates, so the two
   conditional rates rest on the replicates the 2026-08-24 rule would actually label.
4. **Completeness** — every gated cell: exactly :data:`N_SIM` replicates, at most
   :data:`DEGENERATE_MAX_FRACTION` with a non-positive total.

If any fails, the conjunct is not adopted: the correlation region stays as written, the failure
is recorded, and §7.6 gains a disclosure that its correlation label cannot tell fresh-each-second
structure from persistent structure, with the persistence share reported beside it.

References
----------
- ``docs/preregistration_design_notes.md`` 2026-09-18 (the proposal and argument).
- ``docs/phase6_diagnostics.md`` 2026-09-17, both entries (the measurements).
- ``docs/pre_registration.md`` §7.6, §7.4 Outcomes 1 and 4, §6.8 (generators), §6.8.7 (anchors).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_MEAN, TRIAL_THEORETICAL_VARIANCE
from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.runners.level_locus_verification import (
    BASE_GENERATORS,
    baseline_trial_sums,
    delta_netvar_matched,
    retired_region_2026_08_24,
    trial_sums_for,
    window_features,
)
from gcpsig.controls.runners.level_locus_verification import N_BASELINE as _DIRECTIONAL_N_BASELINE
from gcpsig.controls.runners.level_locus_verification import N_EGGS as _DIRECTIONAL_N_EGGS
from gcpsig.controls.runners.level_locus_verification import N_EVENT as _DIRECTIONAL_N_EVENT
from gcpsig.controls.runners.level_locus_verification import T_SECONDS as _DIRECTIONAL_T_SECONDS
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.level_locus import (
    LEVEL_LOCUS_C,
    LEVEL_LOCUS_DEPTH,
    PERSISTENCE_SHARE_MAX,
    classify_level_locus,
    in_correlation_region,
    in_directional_region,
)
from gcpsig.supervised.test_b import run_test_b_on_features

#: Seed of the verification. Fixed here, before any replicate; distinct from 5c82b21's 2026091703.
SEED: Final[int] = 2026091704
#: The family's geometry has one owner, the directional verification: the events, the
#: baselines (``baseline_trial_sums``) and the mixed push's δ (``delta_netvar_matched``) all
#: read it, so a re-plan cannot draw them at two geometries (review, chunk 5, reuse R2).
N_EGGS: Final[int] = _DIRECTIONAL_N_EGGS
T_SECONDS: Final[int] = _DIRECTIONAL_T_SECONDS
#: The calibration's M and its baselines, through the directional plan (the owner's decision of
#: 2026-12-03): 467 and 4,670 since 2026-12-08 (item 20 (a)), 465 and 4,650 before. The recorded
#: run drew 450 and 4,500 at its own commit.
N_EVENT: Final[int] = _DIRECTIONAL_N_EVENT
N_BASELINE: Final[int] = _DIRECTIONAL_N_BASELINE
N_SIM: Final[int] = 200
#: Test-B permutations: the persistence share, the shares and the odd share are read from the
#: observed samples only, so B moves nothing read here.
B_SHARES: Final[int] = 100
EXPLORATORY_REASON: Final[str] = (
    "§7.6 persistence-conjunct verification: level shares, odd share and persistence share are "
    "read from the observed samples only, which no permutation draw enters"
)
#: The sign-mixed shift whose expected MMD² equals coherence at ρ* — measured in
#: ``docs/phase6_diagnostics.md`` 2026-09-17 (``mixed_equal_to_rho_star``), not derived here.
DELTA_MIXED_RHO_STAR_EQUIVALENT: Final[float] = 0.012750415324899803

RETENTION_MAX_REMOVAL: Final[float] = 0.01
EXCLUSION_MIN_REMOVAL: Final[float] = 0.95
COVERAGE_MIN: Final[float] = 0.50
DEGENERATE_MAX_FRACTION: Final[float] = 0.10


class Role(str, Enum):
    """What the conjunct must do to a cell."""

    RETAIN = "retain"
    EXCLUDE = "exclude"
    REPORT = "report"


Generator = Literal[
    "coherence",
    "variance_inflation",
    "mixed_push",
    "temporal_ar",
    "factor_ar",
    "coherence_plus_mixed_push",
]


@dataclass(frozen=True)
class Cell:
    """One injection of the plan."""

    label: str
    role: Role
    generator: Generator
    #: Contemporaneous inter-egg correlation (generator (ii) and the factor-AR variant).
    rho: float = 0.0
    #: Lag-1 autocorrelation: of each egg (temporal_ar) or of the shared factor (factor_ar).
    phi: float = 0.0
    #: Per-egg variance scale (generator (iii)).
    scale: float = 1.0
    #: Per-egg shift, σ units; applied +δ to the first half of the windows and −δ to the rest.
    delta: float = 0.0

    @property
    def gated(self) -> bool:
        """Whether a criterion reads this cell."""
        return self.role is not Role.REPORT


def verification_plan() -> tuple[Cell, ...]:
    """Return the pre-committed cells, in run order."""
    rho_w = float(rho_window_equivalent(N_EGGS, float(T_SECONDS)))
    rho_star = 4.11e-4  # pre_registration.md §9.1, provisional pre-lock (2026-08-24 re-run)
    a_w = (N_EGGS - 1) * rho_w
    d_nv = delta_netvar_matched()

    def blend_delta(ratio: float) -> float:
        # The push's per-second netvar excess m² = N·δ² is `ratio` times coherence's a_w.
        return float(np.sqrt(ratio * a_w / N_EGGS))

    retain, exclude, report = Role.RETAIN, Role.EXCLUDE, Role.REPORT
    return (
        Cell("coherence_rho_w", retain, "coherence", rho=rho_w),
        Cell("coherence_5rho_w", retain, "coherence", rho=5 * rho_w),
        Cell("variance_inflation_1.03", retain, "variance_inflation", scale=1.03),
        Cell("coherence_5rho_w_factor_ar_0.2", retain, "factor_ar", rho=5 * rho_w, phi=0.2),
        Cell("mixed_push_netvar_matched", exclude, "mixed_push", delta=d_nv),
        Cell("temporal_ar_0.02", exclude, "temporal_ar", phi=0.02),
        Cell("coherence_rho_w_factor_ar_0.9", exclude, "factor_ar", rho=rho_w, phi=0.9),
        Cell("coherence_rho_star", report, "coherence", rho=rho_star),
        Cell("coherence_rho_w_factor_ar_0.2", report, "factor_ar", rho=rho_w, phi=0.2),
        Cell("coherence_rho_w_factor_ar_0.5", report, "factor_ar", rho=rho_w, phi=0.5),
        Cell("coherence_rho_w_plus_mixed_push_half", report, "coherence_plus_mixed_push",
             rho=rho_w, delta=blend_delta(0.5)),
        Cell("coherence_rho_w_plus_mixed_push_equal", report, "coherence_plus_mixed_push",
             rho=rho_w, delta=blend_delta(1.0)),
        Cell("coherence_rho_w_plus_mixed_push_double", report, "coherence_plus_mixed_push",
             rho=rho_w, delta=blend_delta(2.0)),
        Cell("mixed_push_rho_star_equivalent", report, "mixed_push",
             delta=DELTA_MIXED_RHO_STAR_EQUIVALENT),
    )  # fmt: skip


def replicate_seed_sequence(cell: Cell, replicate: int) -> np.random.SeedSequence:
    """Return the seed of one replicate: the verification seed, ``blake2b(label)``, the index."""
    label = int.from_bytes(hashlib.blake2b(cell.label.encode(), digest_size=4).digest(), "big")
    return np.random.SeedSequence([SEED, label, replicate])


def factor_ar_trial_sums(
    *, rho: float, phi: float, n_windows: int, seed_seq: np.random.SeedSequence
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_windows, N)`` generator-(ii) trial sums whose shared factor is AR(1).

    Per window: ``z_i(t) = √ρ·g(t) + √(1−ρ)·ε_i(t)`` with ``g`` a stationary unit-variance AR(1)
    of lag-1 autocorrelation ``phi`` and ``ε`` independent N(0, 1); ``X = 100 + √50·z``, float32,
    unclipped — generator (ii)'s construction with its i.i.d. factor replaced. ``phi = 0`` is
    generator (ii) in law. Every egg keeps the null marginal and pair correlation ``rho``.
    """
    blocks = []
    innovation = float(np.sqrt(1.0 - phi * phi))
    for child in seed_seq.spawn(n_windows):
        rng = np.random.default_rng(child)
        g = np.empty(T_SECONDS, dtype=np.float64)
        shocks = rng.standard_normal(T_SECONDS)
        g[0] = shocks[0]
        for t in range(1, T_SECONDS):
            g[t] = phi * g[t - 1] + innovation * shocks[t]
        eps = rng.standard_normal((T_SECONDS, N_EGGS))
        z = np.sqrt(rho) * g[:, None] + np.sqrt(1.0 - rho) * eps
        blocks.append(
            (TRIAL_THEORETICAL_MEAN + np.sqrt(TRIAL_THEORETICAL_VARIANCE) * z).astype(np.float32)
        )
    return np.stack(blocks, axis=1)


def _split_signs(n_windows: int) -> npt.NDArray[np.float64]:
    """+1 for the first half of the windows, −1 for the rest."""
    n_up = n_windows // 2
    return np.concatenate([np.ones(n_up), -np.ones(n_windows - n_up)])


def event_trial_sums(
    cell: Cell, *, n_windows: int, seed_seq: np.random.SeedSequence
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_windows, N)`` event-window trial sums for ``cell``.

    Coherence, variance inflation, the mixed push and within-egg AR come from the directional
    verification's :func:`trial_sums_for`, where this module had byte-identical copies of them
    (review, chunk 5, reuse R2); the recorded draws are unchanged.
    """
    shape = {"n_paths": n_windows, "T_seconds": T_SECONDS, "n_eggs_per_window": N_EGGS}
    if cell.generator in BASE_GENERATORS:
        return trial_sums_for(
            cell.generator,
            n_windows=n_windows,
            seed_seq=seed_seq,
            delta=cell.delta,
            rho=cell.rho,
            scale=cell.scale,
            phi=cell.phi,
        )
    if cell.generator == "factor_ar":
        return factor_ar_trial_sums(
            rho=cell.rho, phi=cell.phi, n_windows=n_windows, seed_seq=seed_seq
        )
    if cell.generator == "coherence_plus_mixed_push":
        sums = _generate_window_trial_sums(
            injection="inter_egg_correlation", magnitude=cell.rho, seed_seq=seed_seq, **shape
        )
        # Generator (ii) emits X = 100 + √50·z unclipped, so adding ±δ·√50 shifts each z by ±δ.
        offsets = (
            _split_signs(n_windows) * cell.delta * np.sqrt(TRIAL_THEORETICAL_VARIANCE)
        ).astype(np.float32)
        shifted: npt.NDArray[np.float32] = (sums + offsets[None, :, None]).astype(np.float32)
        return shifted
    raise ValueError(f"unknown generator {cell.generator!r}")  # pragma: no cover


def measure_replicate(
    cell: Cell, replicate: int, *, n_event: int = N_EVENT, n_baseline: int = N_BASELINE
) -> dict[str, Any]:
    """Run one replicate of ``cell`` through Test B and the §7.6 regions; return its record."""
    event_seq, baseline_seq, test_seq = replicate_seed_sequence(cell, replicate).spawn(3)
    ev = window_features(event_trial_sums(cell, n_windows=n_event, seed_seq=event_seq))
    bl = window_features(baseline_trial_sums(n_windows=n_baseline, seed_seq=baseline_seq))
    res = run_test_b_on_features(
        ev,
        bl,
        depth=LEVEL_LOCUS_DEPTH,
        T_seconds=T_SECONDS,
        c_phi=LEVEL_LOCUS_C,
        B=B_SHARES,
        seed=int(test_seq.generate_state(1, dtype=np.uint32)[0]),
        exploratory_reason=EXPLORATORY_REASON,
        # §7.6 reads only τ_s = 3 results, and the result records the τ_s it is given (K5,
        # chunk 5); the shares, odd share and persistence share do not depend on it.
        tau=SUBPATH_TAU_HEADLINE,
    )
    shares = res.level_share
    live = res.total_mmd_squared > 0.0
    base = retired_region_2026_08_24(shares, res.total_mmd_squared) == "correlation"
    return {
        "cell": cell.label,
        "replicate": replicate,
        "total": res.total_mmd_squared,
        "level_share": [shares[n] for n in range(1, LEVEL_LOCUS_DEPTH + 1)],
        "odd_share": res.odd_share,
        "persistence_share": res.persistence_share,
        "level2_persistent_excess": res.level2_persistent_excess,
        "level2_contemporaneous_excess": res.level2_contemporaneous_excess,
        "live": live,
        "base_correlation_region": base,
        "correlation_region": in_correlation_region(res),
        "removed": base and res.persistence_share >= PERSISTENCE_SHARE_MAX,
        "directional_region": in_directional_region(res),
        "retired_region": retired_region_2026_08_24(shares, res.total_mmd_squared),
        "locus": classify_level_locus(res).value,
    }


def summarise_cell(cell: Cell, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarise one cell: live, base and removed counts, the loci, persistence-share quantiles."""
    live = [r for r in records if r["live"]]
    base = [r for r in live if r["base_correlation_region"]]
    pis = np.asarray([r["persistence_share"] for r in live], dtype=np.float64)
    summary: dict[str, Any] = {
        "label": cell.label,
        "role": cell.role.value,
        "n": len(records),
        "n_degenerate": len(records) - len(live),
        "n_base": len(base),
        "n_removed": sum(1 for r in base if r["removed"]),
        "locus": {k: sum(1 for r in live if r["locus"] == k) for k in ("correlation", "directional", "neither")},
        "retired_region": {k: sum(1 for r in live if r["retired_region"] == k) for k in ("correlation", "directional", "neither")},
    }  # fmt: skip
    if len(pis):
        summary["persistence_share_quantiles"] = {
            q: float(np.quantile(pis, float(q))) for q in ("0", "0.01", "0.05", "0.5", "0.95", "0.99", "1")
        }  # fmt: skip
    return summary


@dataclass(frozen=True)
class VerificationVerdict:
    """The pre-committed verdict: ``passed`` only if no criterion failed."""

    passed: bool
    failures: tuple[str, ...]
    summaries: tuple[dict[str, Any], ...]


def evaluate(
    records_by_label: Mapping[str, Sequence[Mapping[str, Any]]],
    plan: Sequence[Cell] | None = None,
) -> VerificationVerdict:
    """Apply the four pass criteria to the replicates of every planned cell.

    Raises
    ------
    ValueError
        If the plan gates no cell: with nothing gated no criterion can fail, and an empty or
        report-only plan read PASS (review, ``controls/runners/`` chunk 5, invariants I8).
    """
    cells = verification_plan() if plan is None else tuple(plan)
    if not any(cell.gated for cell in cells):
        raise ValueError("the plan gates no cell, so it has no verdict to give")
    failures: list[str] = []
    summaries = []
    for cell in cells:
        summary = summarise_cell(cell, records_by_label.get(cell.label, ()))
        summaries.append(summary)
        if not cell.gated:
            continue
        n, n_live = summary["n"], summary["n"] - summary["n_degenerate"]
        n_base, n_removed = summary["n_base"], summary["n_removed"]
        if n != N_SIM:
            failures.append(f"{cell.label}: completeness — {n} replicates, expected {N_SIM}")
            continue
        if summary["n_degenerate"] > DEGENERATE_MAX_FRACTION * n:
            failures.append(
                f"{cell.label}: completeness — {summary['n_degenerate']}/{n} degenerate, "
                f"above {DEGENERATE_MAX_FRACTION:.0%}"
            )
            continue
        if n_base < COVERAGE_MIN * n_live:
            failures.append(
                f"{cell.label}: coverage — the 2026-08-24 correlation region held in "
                f"{n_base}/{n_live}, below {COVERAGE_MIN:.0%}"
            )
            continue
        if cell.role is Role.RETAIN and n_removed > RETENTION_MAX_REMOVAL * n_base:
            failures.append(
                f"{cell.label}: retention — removed {n_removed}/{n_base}, "
                f"above {RETENTION_MAX_REMOVAL:.0%}"
            )
        if cell.role is Role.EXCLUDE and n_removed < EXCLUSION_MIN_REMOVAL * n_base:
            failures.append(
                f"{cell.label}: exclusion — removed {n_removed}/{n_base}, "
                f"below {EXCLUSION_MIN_REMOVAL:.0%}"
            )
    return VerificationVerdict(
        passed=not failures, failures=tuple(failures), summaries=tuple(summaries)
    )
