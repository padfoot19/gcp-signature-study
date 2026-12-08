"""Verification of the §7.8-C2 lag reading — pre-committed 2026-09-18, before any replicate.

What is being verified
----------------------
``docs/preregistration_design_notes.md`` 2026-09-18 (second entry) proposes that §7.8-C2 read the
lag structure of a detected difference's persistent part:
:func:`gcpsig.supervised.lag_structure.classify_lag_structure` returns ``FLAT`` when at least half
the lag-1 second-moment excess survives one more second, ``DECAYING`` when less does, and
``UNRESOLVED`` unless the lag-1 excess γ̂₁ is resolved above zero (one-sided, z = 1.96) and the
contrast d is resolved (two-sided). A γ̂₁ resolved below zero, anti-persistence, therefore reads
``UNRESOLVED`` and is reported with its z (this said "when either quantity is inside its 95%
interval"; review, chunk 5, linear L3; amendment 2026-10-01, sixth entry). It exists to separate
the two mechanisms §7.6's persistence conjunct removes from the correlation locus but cannot tell
apart — a window-long push of either sign (flat) and temporal correlation on the one-second scale
(decaying). The threshold follows from "halves within a second", not from this run. This run
**checks** the reading, as implemented, through the real Test-B entry point at the production
geometry. It adopts nothing.

Every injection is one the two §7.6 verifications already ran, referenced **by label** from their
committed plans (:mod:`~gcpsig.controls.runners.level_locus_verification`, 5c82b21;
:mod:`~gcpsig.controls.runners.level_locus_persistence_verification`, e120f59) and drawn by
their generators — so no size or construction is re-derived here. Only the seed is new.

Everything below — cells, expectations, replicate count, seed, criteria — is fixed in this
commit.

The cells
---------
*Flat* (a window-long push, the persistent part constant across the sub-path):

- ``mixed_push_netvar_matched``, ``push_netvar_matched`` — the sign-mixed and the consistent push
  at the GCP's netvar size, 0.0229σ per egg: the disguise, and its directional twin;
- ``push_0.1`` — a consistent push well above it;
- ``coherence_rho_w_plus_mixed_push_equal`` and ``…_double`` — coherence at ρ_w with a
  sign-mixed push whose netvar excess equals it or doubles it;
- misread-gated only (resolved too rarely to gate resolution): ``…_half`` and
  ``mixed_push_rho_star_equivalent``.

*Decaying* (temporal correlation, the persistent part decaying within the second):

- ``temporal_ar_0.02`` — within-egg AR(1), the persistence verification's own cell;
- misread-gated only: coherence with an AR(0.2) shared factor at ρ_w and at 5ρ_w.

*Fresh* (no persistent part — the reading must not label them): coherence at ρ*, ρ_w, 5ρ_w and
variance inflation 1.03.

*Reported, not gated*: coherence at ρ_w with an AR(0.5) shared factor (exactly on the
threshold) and with an AR(0.9) one (λ = 0.9: flat by the reading's definition, which is the
limit this reading discloses).

The pass criteria (all must hold)
---------------------------------
Every replicate is read; the reading does not depend on the MMD total.

1. **No misreading** — every flat cell: ``DECAYING`` in at most :data:`MISREAD_MAX` of its
   replicates; every decaying cell: ``FLAT`` in at most :data:`MISREAD_MAX`.
2. **Resolution** — every resolution-gated cell: its expected reading in at least
   :data:`RESOLUTION_MIN` of its replicates.
3. **Fresh stays unlabelled** — every fresh cell: ``FLAT`` or ``DECAYING`` in at most
   :data:`FRESH_MAX_LABELLED` of its replicates. The one-sided γ̂₁ gate caps a fresh cell's
   labelled rate at 0.025 with correct standard errors (predicted 0.0028, measured 0.0033), so
   this 5% bound guards against standard errors under-reported by about 2×, not the resolution
   level (this called it "the two-sided resolution level itself"; linear L3). It is
   pre-committed: disclosed, not re-cut.
4. **Completeness** — every gated cell: exactly :data:`N_SIM` replicates.

If any fails, the reading is not adopted; §7.8-C2 keeps its disclosed limitation and reports the
per-lag excesses without a reading.

References
----------
- ``docs/preregistration_design_notes.md`` 2026-09-18, second entry (the proposal and argument).
- ``docs/phase6_diagnostics.md`` 2026-09-18, third entry (the measurements that shaped it,
  including the predicted rate of every reading in every cell).
- ``docs/pre_registration.md`` §7.8-C2, §7.8-A5, §7.6.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.controls.runners import level_locus_persistence_verification as persistence
from gcpsig.controls.runners import level_locus_verification as directional
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.lag_structure import (
    LAG_DECAY_THRESHOLD,
    LAG_RESOLUTION_Z,
    classify_lag_structure,
    lag_contrast,
)
from gcpsig.supervised.level_locus import (
    LEVEL_LOCUS_C,
    LEVEL_LOCUS_DEPTH,
    in_correlation_region,
    in_level_share_region,
)
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features

#: Seed of the verification. Fixed here, before any replicate; distinct from 2026091703/04.
SEED: Final[int] = 2026091805
#: Test B's metadata. The events and baselines are drawn by the two §7.6 modules at the
#: directional verification's geometry; this module had its own N_EGGS (read nowhere) and
#: T_SECONDS, which a re-plan could edit without moving a single draw (review, chunk 5, R2).
T_SECONDS: Final[int] = directional.T_SECONDS
#: The calibration's M and its baselines, through the directional plan (the owner's decision of
#: 2026-12-03): 467 and 4,670 since 2026-12-08 (item 20 (a)), 465 and 4,650 before. The recorded
#: run drew 450 and 4,500 at its own commit.
N_EVENT: Final[int] = directional.N_EVENT
N_BASELINE: Final[int] = directional.N_BASELINE
N_SIM: Final[int] = 200
#: Test-B permutations: the lag excesses, their covariance and every share read here come from
#: the observed samples only, so B moves nothing this run reads.
B_SHARES: Final[int] = 100
EXPLORATORY_REASON: Final[str] = (
    "§7.8-C2 lag-reading verification: the lag excesses, their covariance and the shares are "
    "read from the observed samples only, which no permutation draw enters"
)

MISREAD_MAX: Final[float] = 0.01
RESOLUTION_MIN: Final[float] = 0.50
FRESH_MAX_LABELLED: Final[float] = 0.05


class Expect(str, Enum):
    """The lag structure a cell's persistent part has by construction."""

    FLAT = "flat"
    DECAYING = "decaying"
    FRESH = "fresh"
    #: Reported, not gated.
    NONE = "none"


Source = Literal["directional", "persistence"]


@dataclass(frozen=True)
class Cell:
    """One injection: a cell of an earlier verification's plan, by label, with an expectation."""

    label: str
    source: Source
    expect: Expect
    #: Whether criterion 2 (resolution) is read on this cell.
    resolution: bool = False

    @property
    def gated(self) -> bool:
        """Whether any criterion reads this cell."""
        return self.expect is not Expect.NONE


def verification_plan() -> tuple[Cell, ...]:
    """Return the pre-committed cells, in run order."""
    flat, decaying, fresh, none = Expect.FLAT, Expect.DECAYING, Expect.FRESH, Expect.NONE
    return (
        Cell("mixed_push_netvar_matched", "persistence", flat, resolution=True),
        Cell("push_netvar_matched", "directional", flat, resolution=True),
        Cell("push_0.1", "directional", flat, resolution=True),
        Cell("coherence_rho_w_plus_mixed_push_equal", "persistence", flat, resolution=True),
        Cell("coherence_rho_w_plus_mixed_push_double", "persistence", flat, resolution=True),
        Cell("coherence_rho_w_plus_mixed_push_half", "persistence", flat),
        Cell("mixed_push_rho_star_equivalent", "persistence", flat),
        Cell("temporal_ar_0.02", "persistence", decaying, resolution=True),
        Cell("coherence_5rho_w_factor_ar_0.2", "persistence", decaying),
        Cell("coherence_rho_w_factor_ar_0.2", "persistence", decaying),
        Cell("coherence_rho_star", "persistence", fresh),
        Cell("coherence_rho_w", "persistence", fresh),
        Cell("coherence_5rho_w", "persistence", fresh),
        Cell("variance_inflation_1.03", "persistence", fresh),
        Cell("coherence_rho_w_factor_ar_0.5", "persistence", none),
        Cell("coherence_rho_w_factor_ar_0.9", "persistence", none),
    )


def source_cell(cell: Cell) -> directional.Cell | persistence.Cell:
    """Return the committed cell ``cell`` names, from the plan it names.

    Raises
    ------
    KeyError
        If that plan has no cell of this label — the reference has gone stale.
    """
    plan = (
        directional.verification_plan()
        if cell.source == "directional"
        else persistence.verification_plan()
    )
    matches = [c for c in plan if c.label == cell.label]
    if len(matches) != 1:
        raise KeyError(f"{cell.source} plan has {len(matches)} cells labelled {cell.label!r}")
    return matches[0]


def replicate_seed_sequence(cell: Cell, replicate: int) -> np.random.SeedSequence:
    """Return the seed of one replicate: the verification seed, ``blake2b(label)``, the index."""
    label = int.from_bytes(hashlib.blake2b(cell.label.encode(), digest_size=4).digest(), "big")
    return np.random.SeedSequence([SEED, label, replicate])


def event_trial_sums(
    cell: Cell, *, n_windows: int, seed_seq: np.random.SeedSequence
) -> npt.NDArray[np.float32]:
    """Draw ``(T, n_windows, N)`` event-window trial sums with the source plan's own generator."""
    source = source_cell(cell)
    if isinstance(source, directional.Cell):
        return directional.event_trial_sums(source, n_windows=n_windows, seed_seq=seed_seq)
    return persistence.event_trial_sums(source, n_windows=n_windows, seed_seq=seed_seq)


def measure_replicate(
    cell: Cell, replicate: int, *, n_event: int = N_EVENT, n_baseline: int = N_BASELINE
) -> dict[str, Any]:
    """Run one replicate of ``cell`` through Test B and the lag reading; return its record."""
    event_seq, baseline_seq, test_seq = replicate_seed_sequence(cell, replicate).spawn(3)
    ev = directional.window_features(event_trial_sums(cell, n_windows=n_event, seed_seq=event_seq))
    bl = directional.window_features(
        directional.baseline_trial_sums(n_windows=n_baseline, seed_seq=baseline_seq)
    )
    res = run_test_b_on_features(
        ev,
        bl,
        depth=LEVEL_LOCUS_DEPTH,
        T_seconds=T_SECONDS,
        c_phi=LEVEL_LOCUS_C,
        B=B_SHARES,
        seed=int(test_seq.generate_state(1, dtype=np.uint32)[0]),
        exploratory_reason=EXPLORATORY_REASON,
        tau=SUBPATH_TAU_HEADLINE,
    )
    return {"cell": cell.label, "replicate": replicate, **lag_fields(res)}


def lag_fields(res: TestBResult) -> dict[str, Any]:
    """Return what a replicate's record reads off its Test B: the lag reading and the regions.

    Split out of :func:`measure_replicate` on 2026-12-05 so the §7.6 / §7.8-C2 follow-up
    measurement (:mod:`gcpsig.controls.runners.level_locus_followup`) records the same fields, read
    the same way, on the central and the period rule's Test B; the record is unchanged.
    """
    contrast, contrast_se = lag_contrast(res)
    cov = res.lag_excess_covariance
    return {
        "reading": classify_lag_structure(res).value,
        "lag_excess": [res.lag_excess[k] for k in sorted(res.lag_excess)],
        "lag_se": [float(np.sqrt(cov[k, k])) for k in range(cov.shape[0])],
        "lag12_corr": float(cov[1, 2] / np.sqrt(cov[1, 1] * cov[2, 2])),
        "lag_decay_ratio": res.lag_decay_ratio,
        "contrast": contrast,
        "contrast_se": contrast_se,
        "total": res.total_mmd_squared,
        "persistence_share": res.persistence_share,
        "odd_share": res.odd_share,
        "correlation_region": in_correlation_region(res),
        # The 2026-08-24 level-share region. The conjunct removes a replicate iff this holds and
        # the persistence share is >= 0.5; ``correlation_region`` above is false either way, so
        # the removed population could not be rebuilt from these records (review, chunk 5, C1
        # and seams S3). Added after the pinned run (9eede70, 1009207[]); its records lack it.
        "level_share_region": in_level_share_region(res),
    }


def summarise_cell(cell: Cell, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarise one cell: the readings, overall and among replicates the conjunct calls persistent."""
    readings = ("flat", "decaying", "unresolved")
    persistent = [r for r in records if r["persistence_share"] >= 0.5]
    summary: dict[str, Any] = {
        "label": cell.label,
        "expect": cell.expect.value,
        "resolution_gated": cell.resolution,
        "n": len(records),
        "reading": {k: sum(1 for r in records if r["reading"] == k) for k in readings},
        "n_persistent": len(persistent),
        "reading_when_persistent": {
            k: sum(1 for r in persistent if r["reading"] == k) for k in readings
        },
    }
    if records:
        ratio = np.asarray([r["lag_decay_ratio"] for r in records], dtype=np.float64)
        z = np.asarray([r["contrast"] / r["contrast_se"] for r in records], dtype=np.float64)
        summary["lag_decay_ratio_median"] = float(np.nanmedian(ratio))
        summary["contrast_z_quantiles"] = {
            q: float(np.quantile(z, float(q))) for q in ("0.05", "0.5", "0.95")
        }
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
        n, reading = summary["n"], summary["reading"]
        if n != N_SIM:
            failures.append(f"{cell.label}: completeness — {n} replicates, expected {N_SIM}")
            continue
        if cell.expect is Expect.FRESH:
            labelled = reading["flat"] + reading["decaying"]
            if labelled > FRESH_MAX_LABELLED * n:
                failures.append(
                    f"{cell.label}: fresh — labelled {labelled}/{n}, above {FRESH_MAX_LABELLED:.0%}"
                )
            continue
        expected = cell.expect.value
        opposite = "decaying" if cell.expect is Expect.FLAT else "flat"
        if reading[opposite] > MISREAD_MAX * n:
            failures.append(
                f"{cell.label}: misread — {opposite} {reading[opposite]}/{n}, "
                f"above {MISREAD_MAX:.0%}"
            )
        if cell.resolution and reading[expected] < RESOLUTION_MIN * n:
            failures.append(
                f"{cell.label}: resolution — {expected} {reading[expected]}/{n}, "
                f"below {RESOLUTION_MIN:.0%}"
            )
    return VerificationVerdict(
        passed=not failures, failures=tuple(failures), summaries=tuple(summaries)
    )


#: The reading's constants as this plan was written against — checked by the PBS guard, so a
#: run cannot silently verify a different threshold.
READING_CONSTANTS: Final[tuple[float, float]] = (LAG_DECAY_THRESHOLD, LAG_RESOLUTION_Z)
