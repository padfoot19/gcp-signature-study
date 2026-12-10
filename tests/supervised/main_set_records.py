"""Records shaped as the real runs write them, for the main-set outcome composer's tests.

Where each comes from, so a reader can judge what each test of the composer rests on
(``docs/testing_instructions.md`` §2.8: a record shape the driver does not write is not typed by
hand here):

- **Phase 3.** The record's body is :func:`phase3_body`. Its Test B blocks are the driver's own
  serialiser (``driver._test_b``) on a real :class:`~gcpsig.supervised.test_b.TestBResult` (the
  carrying rule's, where the record carries a §7.6 locus, on §5.1 features built to give that
  locus, which the producer's own reading confirms: :func:`locus_test_b`), its
  §6.1 grid the driver's ``driver._test_a`` on a :class:`~gcpsig.supervised.test_a.TestAResult` per
  cell, its gate
  block the driver's own (``driver._gate_block``) on a real §6.8.6 gate
  (:func:`gcpsig.controls.genuineness.genuineness_gate`), its §8 active-egg strata the driver's
  serialiser (``ActiveEggStrata.record``) on strata typed here (:func:`strata`), whose rows in §8's
  table are the driver's too (``ActiveEggStrata.rows``), its Test D curve the driver's
  ``robustness_curve`` on a :class:`~gcpsig.supervised.test_d.TestDResult` and the period rule's
  moves ``asdict`` of the driver's ``PeriodMove`` (:func:`window_robustness_blocks`; the slow
  driver test does not yet compare these two blocks' shapes), and it is written by the driver's writer
  (:func:`gcpsig.supervised.phase3.record.write_phase3_record`). Its other keys are typed here; the
  slow driver test (``tests/supervised/phase3/test_driver.py``,
  ``test_the_composer_fixtures_record_has_the_drivers_shape``) compares this body's shape with the
  record the real driver writes on a synthetic archive, so a key the driver does not write, or one
  it writes and this does not, fails there.
- **Phase 5.** The real driver's record (:func:`gcpsig.network.phase5_run.phase5_record`, written
  by :func:`~gcpsig.network.phase5_run.write_phase5_record`) on the pseudo-archive of
  ``tests/network/test_phase5_run.py``, with the fields a real run writes differently set as it
  writes them: the run's kind, the Phase-1 verdict its hold released it on
  (:func:`gcpsig.supervised.phase3.driver.admit_archive_run`'s own return), the cleanings it read
  (:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`'s own return), the registered
  configuration, a clean manifest, and the script's span and registry. Each central block's D² and
  1/IPR come from the run's own result (:func:`with_phase5_exploratory`), held to the driver's form
  once the driver writes them.
- **The era decision** each real Phase-3, Phase-5, supplementaries and battery record names
  (``era_check``): :func:`gcpsig.controls.era_freeze.admit_era_verdict`'s own record, on the era
  check's verdict as its ``compose`` writes it (:func:`tests.controls.era_records.write_era_verdict`),
  :func:`era_decision`. Each writer below sets it as its driver sets it.
- **Phase 1.** :func:`tests.acquisition.phase1_days.phase1_envelope`, the verdict's form, with the
  import manifest :func:`gcpsig.controls.runners._verdict.write_verdict` adds to every verdict.
- **Phase 4** and the main-set clone: the real driver on its substituted scan
  (``tests/controls/test_phase4_run_driver.py``), used by the composer's tests directly.
- **§7.8's supplementaries.** The body is the driver's own serialiser
  (:func:`gcpsig.supervised.supplementaries_run.supplementaries_body`) on each analysis's own result
  on synthetic windows (:func:`supplementaries_run`; A1's period half is
  :func:`gcpsig.network.lagged.lagged_period_reading` on
  :func:`~gcpsig.network.lagged.lag_augmented_triple`'s triples), written by the driver's writer,
  with the fields its script adds set as a real run sets them, and the Phase-3 and Phase-5 records
  read as the driver reads them (:func:`write_supplementaries_record`).
  ``tests/supervised/test_supplementaries_run.py`` reads the record the real driver writes on the
  pseudo-archive with the composer's reader, so a form the two disagree on fails there.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import pytest

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.period_battery as pb
import gcpsig.alternatives.population_density as pd_
import gcpsig.controls.runners._verdict as verdict_module
from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.alternatives.attribution import MaskFamily
from gcpsig.alternatives.day_of_week import DayOfWeekResult, StratumEffect
from gcpsig.alternatives.event_category import CATEGORIES
from gcpsig.alternatives.spectral_band import BandComparison, SpectralBandResult
from gcpsig.alternatives.stratified import StratumContrast
from gcpsig.controls.era_freeze import admit_era_verdict
from gcpsig.controls.genuineness import GenuinenessReport
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.network.lagged import (
    LaggedPeriodResult,
    lag_augmented_triple,
    lagged_period_reading,
    run_lagged_correlation,
)
from gcpsig.network.phase5 import Phase5Result
from gcpsig.network.phase5_run import Phase5Config, Phase5Run
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.window import Window
from gcpsig.registered import PROVISIONAL_MINIMUMS, RegisteredValues
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import locus_for
from gcpsig.supervised.phase3 import driver
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.period import PeriodMove
from gcpsig.supervised.phase3.reports import (
    STRATA_STREAM,
    STRATUM_TOO_FEW,
    ActiveEggStrata,
    Stratum,
    robustness_curve,
)
from gcpsig.supervised.phase3.run import KERNELS, Phase3Config
from gcpsig.supervised.supplementaries_run import (
    CarryingReading,
    LaggedPeriodReading,
    LaggedReading,
    SupplementariesRun,
)
from gcpsig.supervised.supplementary import (
    per_event_contributions,
    run_sub_window_scan,
    subpath_signatures,
)
from gcpsig.supervised.test_a import TestAResult
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features
from gcpsig.supervised.test_d import (
    PERTURBATION_LABELS,
    ROBUSTNESS_LABELS,
    TestDResult,
    _p_value_band,
    perturbation_spec,
)
from gcpsig.supervised.test_d import window_robust as section_6_4_criterion
from tests.acquisition.phase1_days import HEAD
from tests.controls import era_records as er
from tests.controls.test_genuineness import _gate, _roster

#: The driver every main-set manifest here names. The composer refuses a manifest naming no driver
#: whose blob it records (review round 4, K3); the world's scratch R holds no script, so one of
#: its committed files stands for the driver, as a run under ``python -m`` names its module. All
#: the tie reads of it is its path among the files and its blob at R.
TIE_DRIVER = "src/gcpsig/supervised/outcome.py"


def tie_manifest(blobs: dict[str, str]) -> dict[str, Any]:
    """An import manifest tied to R: R's blobs for the modules named, and :data:`TIE_DRIVER` among
    them as the driver, from a clean tree."""
    assert TIE_DRIVER in blobs, "the scratch R must hold the driver the manifest names"
    return {"files": dict(blobs), "driver": TIE_DRIVER, "clean": True}


def _test_b_block(seed: int) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    result = run_test_b_on_features(
        rng.normal(size=(6, 1364)),
        rng.normal(size=(12, 1364)),
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        B=20,
        exploratory_reason="a composer fixture",
        tau=3,
    )
    return driver._test_b(result)


#: The seconds in each synthetic window of :func:`locus_features`, and the rows each side holds.
LOCUS_WINDOW_SECONDS = 300
LOCUS_ROWS = 40


def _z_series(rng: np.random.Generator, locus: str) -> npt.NDArray[np.float64]:
    """One event window's network z-series under the effect that gives ``locus``.

    The three are ``tests/supervised/test_level_locus.py``'s ``TestThroughTheRealEntryPoint``
    constructions: variance 1.5, fresh each second, as inter-egg correlation gives the network
    series (correlation); a shift of 0.1 per second (directional); and within-egg AR(1) at 0.2,
    whose levels read correlational and whose excess persists across seconds (neither, by the
    persistence conjunct).
    """
    n = LOCUS_WINDOW_SECONDS
    if locus == "correlation":
        return np.asarray(np.sqrt(1.5) * rng.standard_normal(n), dtype=np.float64)
    if locus == "directional":
        return rng.standard_normal(n) + 0.1
    if locus == "neither":
        e = rng.standard_normal(n)
        x = np.empty(n)
        x[0] = e[0]
        for t in range(1, n):
            x[t] = 0.2 * x[t - 1] + np.sqrt(1 - 0.04) * e[t]
        return x
    raise ValueError(f"no construction gives the locus {locus!r}")


@functools.cache
def _locus_features(
    locus: str, n_events: int, n_baselines: int
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    seed = {"correlation": 11, "directional": 12, "neither": 13}[locus]
    rng = np.random.default_rng(seed)

    def row(z: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        return subpath_expected_signature(z, tau=3, depth=5)

    events = np.vstack([row(_z_series(rng, locus)) for _ in range(n_events)])
    baselines = np.vstack(
        [row(rng.standard_normal(LOCUS_WINDOW_SECONDS)) for _ in range(n_baselines)]
    )
    return events, baselines


def locus_features(
    locus: str, *, n_events: int = LOCUS_ROWS, n_baselines: int = LOCUS_ROWS
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """§5.1 features (depth 5, τ_s = 3) of event windows under ``locus``'s effect, and of null ones.

    Each row is one window's mean sub-path signature (:func:`subpath_expected_signature`), the
    feature Test B reads; the events are :func:`_z_series`'s windows and the baselines i.i.d.
    N(0, 1). Fixed seeds; copies, so a caller cannot change another's.
    """
    events, baselines = _locus_features(locus, n_events, n_baselines)
    return events.copy(), baselines.copy()


@functools.cache
def _locus_test_b(locus: str) -> TestBResult:
    events, baselines = locus_features(locus)
    result = run_test_b_on_features(
        events,
        baselines,
        depth=5,
        T_seconds=LOCUS_WINDOW_SECONDS,
        c_phi=0.5,
        B=20,
        seed=0,
        exploratory_reason="a composer fixture",
        tau=3,
    )
    # What the Phase-3 run records as the locus: phase3_verdict reads it through locus_for. A
    # construction that stopped giving its locus is a broken fixture, not a test result.
    read = locus_for(result, test_a_rejected=True)
    if read is not LevelLocus(locus):
        raise AssertionError(f"the {locus} construction reads {read}")
    return result


def locus_test_b(locus: str) -> TestBResult:
    """Test B at L = 5, c = 0.5, τ_s = 3 on :func:`locus_features`, whose §7.6 locus is ``locus``.

    The Test B the Phase-3 run's §7.6 reads (``driver.run_phase3``'s ``locus_result``), on
    synthetic features. Its locus is checked through
    :func:`gcpsig.supervised.outcome.locus_for`, the producer's own reading, when it is built.
    """
    return _locus_test_b(locus)


def locus_block(locus: str) -> dict[str, Any]:
    """:func:`locus_test_b`'s result as the driver records it (``driver._test_b``), a fresh copy."""
    return copy.deepcopy(driver._test_b(locus_test_b(locus)))


def grid_cells(p_values: Mapping[tuple[int, int, str], float]) -> list[dict[str, Any]]:
    """§6.1's 24 cells, each the driver's own serialiser (``driver._test_a``) on a TestAResult.

    Each cell's p is ``p_values``' where it names the cell, else 0.5; its MMD² is a distinct value
    per cell, so a reader that took one cell for another is seen.
    """
    cells = []
    for i, (t, depth, kernel) in enumerate(
        (t, depth, kernel)
        for t in (60, 300, 900, 3600)
        for depth in (4, 5, 6)
        for kernel in KERNELS
    ):
        result = TestAResult(
            mmd_squared=1e-6 * (i + 1),
            p_value=p_values.get((t, depth, kernel), 0.5),
            permutation_distribution=np.zeros(1),
            B=10_000,
            depth=depth,
            T_seconds=t,
            c_phi=0.5,
            kernel=kernel,
            n_event_paths=14,
            n_baseline_paths=140,
        )
        cells.append(driver._test_a(result))
    return cells


def window_robustness_blocks(
    *,
    central_p: float,
    carrier: str,
    window_robust: bool,
    period_events: int,
    c_phi: float,
    p_values: Mapping[tuple[str, str], float] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """§6.4's twelve perturbations under each rule, each in the driver's own form.

    The central rule's block is the driver's (``{"is_robust", "curve"}``, the curve
    :func:`gcpsig.supervised.phase3.reports.robustness_curve` on a
    :class:`~gcpsig.supervised.test_d.TestDResult` whose unperturbed run is the headline at
    ``central_p``); the period rule's is ``asdict`` of a
    :class:`~gcpsig.supervised.phase3.period.PeriodMove` per label, none where the rule has no
    events. Each p is ``p_values``' where it names ``(rule, label)``. Otherwise the carrying rule's
    four smallest read ``window_robust`` (each under 0.05 when robust, the first of them 0.3 when
    not), and every other p is distinct, as is every MMD² and block count, so a reader that took
    one perturbation or rule for another is seen.
    """
    given = dict(p_values or {})
    defaults: dict[tuple[str, str], float] = {}
    for r, rule in enumerate(("central", "period")):
        for i, label in enumerate(PERTURBATION_LABELS):
            defaults[(rule, label)] = round(0.1 + 0.05 * i + 0.01 * r, 6)
    for k, label in enumerate(ROBUSTNESS_LABELS):
        defaults[(carrier, label)] = 0.3 if (k == 0 and not window_robust) else 0.01 + 0.001 * k
    p = {**defaults, **given}

    def result(t: int, mmd: float, p_value: float) -> TestAResult:
        return TestAResult(
            mmd_squared=mmd,
            p_value=p_value,
            permutation_distribution=np.zeros(1),
            B=10_000,
            depth=5,
            T_seconds=t,
            c_phi=c_phi,
            kernel="linear",
            n_event_paths=14,
            n_baseline_paths=140,
        )

    perturbed = {}
    for i, label in enumerate(PERTURBATION_LABELS):
        kind, size = perturbation_spec(label)
        t = 900 if kind == "start_offset" else round(900 * size)
        perturbed[label] = result(t, 2e-6 * (i + 1), p[("central", label)])
    central = {label: r.p_value for label, r in perturbed.items()}
    band = _p_value_band(central_p)
    curve = robustness_curve(
        TestDResult(
            unperturbed_result=result(900, 1e-6, central_p),
            perturbation_results=perturbed,
            band_unperturbed=band,
            band_consistency={k: _p_value_band(v) == band for k, v in central.items()},
            is_robust=section_6_4_criterion(central),
            depth=5,
            c_phi=c_phi,
            B=10_000,
            n_event_windows=14,
            excluded_events={},
            baseline_counts={},
        ),
        range(1, 15),
    )
    period = {
        label: asdict(
            PeriodMove(
                p_pair=p[("period", label)],
                n_blocks=period_events - (i % 2) if period_events > 2 else period_events,
                n_positions=8 * period_events - i,
            )
        )
        for i, label in enumerate(PERTURBATION_LABELS)
        if period_events
    }
    return {"is_robust": section_6_4_criterion(central), "curve": curve}, period


def gate_report(verdict: str = "not_applicable") -> GenuinenessReport:
    """A real §6.8.6 gate: every subset healthy, above or below the floor, or one egg carrying."""
    if verdict == "survived":
        return _gate(_roster())
    if verdict == "triggered":
        from gcpsig.controls.genuineness import SubsetFamily
        from tests.controls.test_genuineness import FULL, _subset

        carrying = _subset(SubsetFamily.SINGLE_EGG, "egg-1", 0.04, FULL * 0.1)
        return _gate(_roster(egg1=carrying))
    return _gate(_roster(), es_full=1e-9)


#: The zones in which Test A rejects, typed from §7.1's zoning as the driver reads it for §7.4's
#: signed shift: a clean rejection or the marginal zone.
TEST_A_REJECTS: tuple[str, ...] = ("clean_rejection", "marginal")


def signed_shift_block(direction: str, *, B: int, rule: str = "central") -> dict[str, Any]:
    """§7.4's signed shift S in ``direction``, as the driver records it (``asdict`` of
    ``SignedShift``) from ``B`` permutations, read on ``rule``'s windows: the carrier's
    (amendment 2026-12-08, eighth entry).

    Each direction is §7.4's rule on its own numbers, typed here: deficit, S < 0 with its p under
    0.05; excess, S > 0 with its p under 0.05; indeterminate, neither p small. Each p is a count of
    one stream over B + 1, the two counts summing past B + 1 as one stream's do. The counts of
    windows are distinct, so a reader that swapped them is seen.
    """
    third = (B + 1) // 3
    statistic, excess, deficit = {
        "excess": (0.04, 3, B),
        "deficit": (-0.04, B, 3),
        "indeterminate": (0.01, third, B + 2 - third),
    }[direction]
    return {
        "statistic": statistic,
        "p_excess": excess / (B + 1),
        "p_deficit": deficit / (B + 1),
        "direction": direction,
        "n_events": 7,
        "n_baselines": 21,
        "B": B,
        "rule": rule,
    }


def phase3_body(
    *,
    config: Phase3Config,
    zones: tuple[str, str, str] = ("clean_null", "clean_null", "clean_null"),
    verdict: str = "suggestive_null",
    window_robust: bool = False,
    locus: str | None = None,
    carrier: str = "central",
    gate: str = "not_applicable",
    period_events: tuple[int, ...] = tuple(range(1, 15)),
    period_p: float = 0.6,
    period_statistic: float = -1e-6,
    period_half: str = "keep",
    period_interval: tuple[float, float] = (-2e-6, 1e-6),
    lag_excess: dict[int, float] | None = None,
    lag_covariance: list[list[float]] | None = None,
    arms: list[dict[str, Any]] | None = None,
    grid_p: Mapping[tuple[int, int, str], float] | None = None,
    carrying_locus: Mapping[str, Any] | None = None,
    decision: Mapping[str, Any] | None = None,
    test_d_p: Mapping[tuple[str, str], float] | None = None,
    not_run_arms: Mapping[str, str] | None = None,
    refused_arms: Mapping[str, Mapping[str, Any]] | None = None,
    signed_shift: Mapping[str, Any] | None | Literal["as the driver writes it"] = (
        "as the driver writes it"
    ),
) -> dict[str, Any]:
    """The body ``run_phase3`` returns, with the script's additions, for a run at ``config``.

    ``grid_p`` sets §6.1's cells' p (:func:`grid_cells`; the headline cell's defaults to the
    decision's ``central_p``, and where ``grid_p`` sets it the decision's ``central_p`` is set to
    it, since the driver writes the one p in both places), ``carrying_locus`` replaces fields of
    the carrying rule's Test B block, and ``decision`` fields of ``test_a_decision``. ``arms``
    replaces §8's arm rows; the active-egg strata's rows (:func:`strata`, read beside the
    decision's ``central_p``) follow them, as the driver appends them. Test D's two blocks are
    :func:`window_robustness_blocks`' at ``window_robust`` and the carrier, ``test_d_p`` setting a
    perturbation's p by ``(rule, label)``. §8's arms not run and refused are ``not_run_arms``
    (the error-list arm, given no archive, by default) and ``refused_arms`` (none by default), as
    the driver keeps them (``PreparedPhase3.not_run_arms`` and ``refused_arms``).

    The carrying rule's Test B is the one the record's ``locus`` was read from: given a locus, it
    is :func:`locus_block`'s, whose own numbers §7.6 reads as that locus, as the driver's are;
    without one, a Test B on noise whose total is negative (§7.6 would read it neither).
    Under the central rule ``test_b_locus_c`` is the same block, as the driver writes it.

    §7.4's ``signed_shift`` is, by default, as the driver writes it: an excess-direction block
    (:func:`signed_shift_block`) where Test A rejects (:data:`TEST_A_REJECTS`) and ``None`` where it
    does not; given, it is that block or ``None`` whatever the zones.
    """
    if signed_shift == "as the driver writes it":
        signed_shift = (
            signed_shift_block("excess", B=config.B, rule=carrier)
            if zones[0] in TEST_A_REJECTS
            else None
        )
    test_b = _test_b_block(1)
    base = _test_b_block(2) if locus is None else locus_block(locus)
    carrying = {"rule": carrier, **base, **(carrying_locus or {})}
    test_a_decision = {
        "p": 0.5,
        "carrier": carrier,
        "central_p": 0.25,
        "period_pair_p": period_p,
        "statistic": 1e-5,
        "floor": config.effect_threshold,
        "interval": [-1e-5, 2e-5],
        **(decision or {}),
    }
    headline = (900, 5, "linear")
    if grid_p is not None and headline in grid_p:
        test_a_decision["central_p"] = grid_p[headline]
    grid = grid_cells({headline: test_a_decision["central_p"], **(grid_p or {})})
    test_d, period_test_d = window_robustness_blocks(
        central_p=float(test_a_decision["central_p"]),
        carrier=carrier,
        window_robust=window_robust,
        period_events=len(period_events),
        c_phi=config.c_phi,
        p_values=test_d_p,
    )
    if lag_excess is not None:
        carrying["lag_excess"] = dict(lag_excess)
    if lag_covariance is not None:
        carrying["lag_excess_covariance"] = lag_covariance
    report = gate_report(gate)
    rows = arms if arms is not None else [_arm_row("out_of_bound_excluded", test) for test in "ABC"]
    egg_strata = strata(headline_p=test_a_decision["central_p"])
    rows = [*rows, *(asdict(row) for row in egg_strata.rows())]
    return {
        "span": {"first_day": "2000-01-01", "last_day": "2015-12-31"},
        "config": asdict(config),
        "zones": dict(zip("ABC", zones, strict=True)),
        "verdict": verdict,
        "window_robust": window_robust,
        "test_a_decision": test_a_decision,
        "period_rule": {
            "events": len(period_events),
            "event_ids": list(period_events),
            "tiles": 8 * len(period_events),
            "left": {},
            "statistic_keep": period_statistic if period_half == "keep" else 0.0,
            "statistic_flip": period_statistic if period_half == "flip" else 0.0,
            "p_keep": period_p,
            "p_flip": period_p,
            "p_pair": period_p,
            "carrying_half": period_half,
            "statistic_whole": period_statistic,
            "p_whole": period_p,
            "level_statistics": [0.0] * 5,
            "level_p_unadjusted": [0.5] * 5,
            "test_b_p": 0.5,
            "interval": list(period_interval),
            "interval_rule": "permutation_shift (amendment 2026-11-25, third entry)",
            "test_d": period_test_d,
        },
        "locus": locus,
        "test_a_grid": grid,
        "test_a_interval": [-1e-5, 2e-5],
        "test_b": test_b,
        "test_b_locus_c": (
            {k: v for k, v in carrying.items() if k != "rule"}
            if carrier == "central"
            else _test_b_block(2)
        ),
        "test_b_carrying_locus": carrying,
        "test_c": {
            "auc": 0.5,
            "interval": [0.45, 0.55],
            "interval_rule": "permutation_shift (amendment 2026-11-19)",
            "chance_consistent": True,
            "label_permutation_p": 0.5,
            "per_level_auc": [0.5] * 5,
            "period": {
                "auc": 0.5,
                "interval": [0.45, 0.55],
                "label_permutation_p": 0.5,
                "per_level_auc": [0.5] * 5,
            },
            "decision": {
                "p": 1.0,
                "carrier": "central",
                "auc": 0.5,
                "floor": config.auc_floor,
                "interval": [0.45, 0.55],
            },
        },
        "tau_rung": {
            "tau": 15,
            "test_a": {
                "T_seconds": 900,
                "depth": 5,
                "kernel": "linear",
                "mmd_squared": 0.0,
                "p_value": 0.5,
            },
            "test_b": {
                **_test_b_block(3),
                "tau": 15,
                "lag_excess": "read at tau_s = 3 only",
                "lag_excess_covariance": "read at tau_s = 3 only",
            },
        },
        "test_d": test_d,
        "test_b_locus_rule": carrier,
        "gate": driver._gate_block(report, carrier),
        "signed_shift": None if signed_shift is None else dict(signed_shift),
        "echo": {},
        "null_stratum": None,
        "exclusions": {},
        "window_sharing": {
            "read_once": [],
            "partial_overlaps": [],
            "period_tiles": {"read_once": [], "partial_overlaps": []},
        },
        "arms": {
            "count": len(rows),
            "rows": rows,
            "not_run": {"error_list": driver.NOT_RUN_ERROR_LIST}
            if not_run_arms is None
            else dict(not_run_arms),
            "refused": {arm: dict(why) for arm, why in (refused_arms or {}).items()},
        },
        "active_egg_strata": egg_strata.record(),
    }


#: The strata's events, each with its headline window's active-egg count: 2 and 3 enter no
#: stratum; 4 and 14 are [4, 15); 15 and 39 are [15, 40); 40 alone is 40 or more, too few to run.
STRATA_EGGS: tuple[tuple[int, int], ...] = (
    (101, 2),
    (102, 3),
    (103, 4),
    (104, 14),
    (105, 15),
    (106, 39),
    (107, 40),
)


def strata(*, headline_p: float) -> ActiveEggStrata:
    """§8's active-egg strata on :data:`STRATA_EGGS`: two run, one too small, two under 4.

    The two run have distinct statistics and p's, one under 0.05, so a reader that took one for
    the other, or read a stratum beside the wrong p, is seen.
    """
    return ActiveEggStrata(
        rule="central",
        tau=3,
        active_eggs=STRATA_EGGS,
        below_4=(101, 102),
        strata=(
            Stratum(4, 15, (103, 104), 20, (STRATA_STREAM, 0), 2e-6, 0.03, None),
            Stratum(15, 40, (105, 106), 19, (STRATA_STREAM, 1), -1e-6, 0.7, None),
            Stratum(40, None, (107,), 10, (STRATA_STREAM, 2), None, None, STRATUM_TOO_FEW),
        ),
        headline_p=headline_p,
    )


def _arm_row(arm: str, test: str) -> dict[str, Any]:
    from gcpsig.supervised.phase3.reports import ArmRow, arms_reading

    return asdict(
        ArmRow(
            arm=arm,
            test=test,
            statistic=1e-6,
            p_value=0.4,
            n_events=14,
            n_baselines=140,
            headline_p=0.5,
            reading=arms_reading(0.4, 0.5),
        )
    )


def era_decision(directory: Path, *, failing: Sequence[str] = ()) -> dict[str, Any]:
    """The era decision a real run records (``era_check``), as the era check's hold releases it.

    :func:`gcpsig.controls.era_freeze.admit_era_verdict`'s own record, on a verdict written as
    the era check's ``compose`` writes one (:func:`tests.controls.era_records.write_era_verdict`)
    on the freeze it commits, with ``failing`` its failing epochs (none: the match not adopted),
    written under ``directory``. Its commit is the era test's (``HEAD``): the record names none.
    """
    freeze = er.freeze_bytes()
    verdict = er.write_era_verdict(
        directory / "era_check.json", freeze, git_commit=HEAD, failing=failing
    )
    return admit_era_verdict(
        verdict,
        freeze_bytes_committed=freeze,
        git_head=HEAD,
        processed_dir=directory / "no_archive",
        c_phi=0.5,
        epoch_count=er.EPOCH_COUNT,
    ).record


def write_phase3_record(
    body: dict[str, Any],
    path: Path,
    *,
    config: Phase3Config,
    commit: str,
    phase1_seen: dict[str, Any],
    cleaning: Mapping[str, Any],
    manifest: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    era_check: Mapping[str, Any],
) -> Path:
    """Write ``body`` as the record step writes a real run's, through the driver's writer.

    ``cleaning`` is what the run read of each archive, by arm, as the script records it
    (``phase1_cleaning``: :func:`gcpsig.acquisition.phase1_run.read_released_cleaning`'s return
    for each archive given, ``None`` for an arm given none); ``era_check`` the era decision its
    era hold released it on (:func:`era_decision`).
    """
    with monkeypatch.context() as mp:
        mp.setattr(verdict_module, "import_manifest", lambda: copy.deepcopy(manifest))
        rec.write_phase3_record(
            {
                **body,
                "synthetic_stand_in": False,
                "phase1_verdict": {**phase1_seen, "git_commit": commit},
                "phase1_cleaning": copy.deepcopy(dict(cleaning)),
                "registry": {
                    "path": "/data/raw/pred_formal.html",
                    "sha256": REGISTRY_SNAPSHOT_SHA256,
                },
                "era_check": copy.deepcopy(dict(era_check)),
            },
            path,
            config=config,
        )
    return path


def phase5_exploratory_blocks(central: Phase5Result) -> dict[str, Any]:
    """A central block's D² and 1/IPR, in the form the Phase-5 driver's owner gave (2026-12-04).

    Built from the run's own :class:`~gcpsig.network.phase5.Phase5Result`, so the numbers are the
    run's; :func:`with_phase5_exploratory` holds the form to the driver's once the driver writes
    it.
    """
    moment, diagnostics = central.second_moment, central.diagnostics
    test = moment.result
    return {
        "second_moment": {
            "p": None if test is None else float(test.p_value),
            "statistic": None if test is None else float(test.observed),
            "event_mean": None if moment.event_mean is None else float(moment.event_mean),
            "baseline_mean": None if moment.baseline_mean is None else float(moment.baseline_mean),
            "not_run": moment.not_run,
            "event_pairs_left_out": [int(n) for n in moment.event_pairs_left_out],
            "baseline_pairs_left_out": [int(n) for n in moment.baseline_pairs_left_out],
            "event_windows_left_out": int(moment.event_windows_left_out),
            "baseline_windows_left_out": int(moment.baseline_windows_left_out),
        },
        "diagnostics": {
            "event_inverse_participation": float(diagnostics.event_inverse_participation),
            "baseline_inverse_participation": float(diagnostics.baseline_inverse_participation),
        },
    }


def with_phase5_exploratory(doc: dict[str, Any], run: Phase5Run) -> dict[str, Any]:
    """The driver's record with every central block's D² and 1/IPR, from the run that wrote it.

    Until the driver writes them (its owner's change after the Phase-5 hoist) they are added here.
    Once it does, each block it wrote must equal the one built here, key for key and bit for bit:
    a form that drifted from the composer's reader fails here rather than at lock. A central
    reading recorded not run computed neither, and has none (amendment 2026-12-07, second entry).
    """
    out = copy.deepcopy(doc)
    pairs = [(out["primary"]["central"], run.primary.central_result)]
    pairs += [(out["arms"][name]["central"], arm.central_result) for name, arm in run.arms.items()]
    for central, result in pairs:
        if result is None:
            assert central["not_run"], central
            continue
        for key, block in phase5_exploratory_blocks(result).items():
            if key in central:
                assert central[key] == block, (key, central[key], block)
            central[key] = block
    return out


def realised_phase5(
    doc: dict[str, Any],
    *,
    config: dict[str, Any],
    commit: str,
    phase1_seen: dict[str, Any],
    cleaning: Mapping[str, Any],
    manifest: dict[str, Any],
    era_check: Mapping[str, Any],
) -> dict[str, Any]:
    """A dry run's Phase-5 record with the fields a real run writes set as it writes them.

    ``span`` and ``registry`` are the script's (``scripts/study1_phase5_run.py``), in the form the
    driver's owner gave on 2026-12-04, the same as Phase 3's script writes them; ``cleaning`` is
    what the run read of each archive, by arm (``phase1_cleaning``, as Phase 3's).
    """
    out = copy.deepcopy(doc)
    out["synthetic_stand_in"] = False
    out["phase1_verdict"] = {**phase1_seen, "git_commit": commit}
    out["phase1_cleaning"] = copy.deepcopy(dict(cleaning))
    out["span"] = {"first_day": "2000-01-01", "last_day": "2015-12-31"}
    out["registry"] = {"path": "/data/raw/pred_formal.html", "sha256": REGISTRY_SNAPSHOT_SHA256}
    out["era_check"] = copy.deepcopy(dict(era_check))
    out["provenance"]["config"] = copy.deepcopy(config)
    out["provenance"]["import_manifest"] = copy.deepcopy(manifest)
    return out


def write_json(path: Path, doc: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True))
    return path


def shape(value: Any) -> Any:
    """A document's shape: its keys, nested; a list by its first element; a leaf as ``"leaf"``.

    ``None`` stands for any shape, since a field the driver leaves empty on one run (a signed shift
    when Test A does not reject) is filled on another.
    """
    if value is None:
        return None
    if isinstance(value, dict):
        return {key: shape(v) for key, v in value.items()}
    if isinstance(value, list):
        return [shape(value[0])] if value and isinstance(value[0], (dict, list)) else "list"
    return "leaf"


def shapes_agree(a: Any, b: Any) -> bool:
    """Whether two shapes agree, ``None`` agreeing with anything."""
    if a is None or b is None:
        return True
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(shapes_agree(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return all(shapes_agree(x, y) for x, y in zip(a, b, strict=False))
    # A list of leaves, or an empty one, beside a list of records: a list either way.
    if (a == "list" and isinstance(b, list)) or (b == "list" and isinstance(a, list)):
        return True
    return bool(a == b)


# ----------------------------------------------------------------- §7.8's supplementaries' record


def _supplementary_window(k: int, seed: int) -> Window:
    """A 900-s window of four binomial eggs, every second valid, ``k`` hours into 2005-03-04."""
    sums = BinomialNullGenerator().generate(900, 4, seed=seed + k)
    start = datetime(2005, 3, 4, tzinfo=UTC) + timedelta(hours=k)
    trials = np.asarray(sums, dtype=np.float32)
    return Window(start, 900, (1, 2, 3, 4), trials, np.ones(trials.shape, dtype=bool))


def lagged_period_half(
    period_event_ids: Sequence[int], *, null_draws: int, seed: int = 7
) -> LaggedPeriodResult:
    """A1's period half on synthetic tiles: a block a period-rule event, six schedules each.

    Block b holds ``1 + b % 2`` tiles a schedule, so the blocks' weights differ. Each tile's triple
    is :func:`gcpsig.network.lagged.lag_augmented_triple` at ``null_draws`` on one of twelve
    synthetic windows, reused across blocks in a fixed pattern (each costs half a second at §6.7's
    draws); the reading is :func:`gcpsig.network.lagged.lagged_period_reading`'s.
    """
    pool = [
        lag_augmented_triple(_supplementary_window(200 + k, seed), null_draws=null_draws)
        for k in range(12)
    ]
    blocks = [
        np.stack(
            [np.stack([pool[(b + 3 * j + 5 * i) % 12] for i in range(1 + b % 2)]) for j in range(6)]
        )
        for b in range(len(period_event_ids))
    ]
    return lagged_period_reading(blocks, event_ids=tuple(period_event_ids), null_draws=null_draws)


def supplementaries_run(
    event_ids: Sequence[int],
    *,
    period_event_ids: Sequence[int],
    c_phi: float,
    null_draws: int,
    seed: int = 7,
) -> SupplementariesRun:
    """The three supplementaries' results, each by its own function on synthetic windows.

    One 900-s window an event in ``event_ids`` and two baselines each. A1 reads them at
    ``null_draws`` (:func:`gcpsig.network.lagged.run_lagged_correlation`, K's count when it is
    §6.7's), and its period half a block for each of ``period_event_ids``
    (:func:`lagged_period_half`); A2 scans them
    (:func:`gcpsig.supervised.supplementary.run_sub_window_scan`), and C1 decomposes the central
    contrast of their mean sub-path signatures, Test A's feature
    (:func:`gcpsig.supervised.supplementary.per_event_contributions`). The carrying reading is the
    central rule's, and no Phase-5 record is read, until the record is written
    (:func:`write_supplementaries_record`), which also keeps the period half or records it not run
    as the Phase-5 record's carrier decides.
    """
    events = [_supplementary_window(k, seed) for k in range(len(event_ids))]
    baselines = [_supplementary_window(100 + k, seed) for k in range(2 * len(event_ids))]
    owners = [event_ids[k // 2] for k in range(len(baselines))]
    lagged = run_lagged_correlation(events, baselines, null_draws=null_draws)

    def feature(window: Window) -> npt.NDArray[np.float64]:
        rows = subpath_signatures(window)
        assert rows is not None
        return np.asarray(rows.mean(axis=0), dtype=np.float64)

    contrast = StratumContrast(
        name="central",
        event_ids=tuple(event_ids),
        baseline_event_ids=tuple(owners),
        events=np.vstack([feature(w) for w in events]),
        baselines=np.vstack([feature(w) for w in baselines]),
    )
    carrying = CarryingReading("central", "keep", (), 0.0, "", "")
    return SupplementariesRun(
        carrying=carrying,
        per_event=per_event_contributions(contrast, c_phi=c_phi),
        scan=run_sub_window_scan(
            events,
            baselines,
            event_ids=tuple(event_ids),
            baseline_event_ids=tuple(owners),
            c_phi=c_phi,
        ),
        scan_event_ids=tuple(event_ids),
        lagged=LaggedReading(
            lagged,
            tuple(event_ids),
            len(baselines),
            None,
            LaggedPeriodReading(
                lagged_period_half(period_event_ids, null_draws=null_draws, seed=seed), None
            ),
        ),
        phase5=None,
    )


def write_supplementaries_record(
    run: SupplementariesRun,
    path: Path,
    *,
    config: Phase3Config,
    phase5_config: Phase5Config,
    phase3: Path,
    phase5: Path | None,
    commit: str,
    phase1_seen: dict[str, Any],
    cleaning: Mapping[str, Any],
    manifest: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    era_check: Mapping[str, Any],
) -> Path:
    """Write ``run`` as the supplementaries' driver writes a real run's, through its own writer.

    The body is :func:`gcpsig.supervised.supplementaries_run.supplementaries_body`'s, with the
    fields ``scripts/study1_supplementaries_run.py`` adds set as a real run sets them: its kind,
    the Phase-1 verdict its hold released it on, the main set's span and the pinned registry; the
    carrying reading is the Phase-3 record's at ``phase3``, read as the driver reads it. The
    Phase-5 record at ``phase5`` (``None``: none given) is read as the driver reads it
    (``sr._phase5_carrier``, with its sha256), and A1's period half is kept where its carrier is
    the period reading and otherwise recorded not run with the driver's reason
    (:func:`gcpsig.supervised.supplementaries_run.period_half_not_run`).
    """
    doc = json.loads(phase3.read_text(encoding="utf-8"))
    carrying = CarryingReading(
        carrier=doc["test_a_decision"]["carrier"],
        carrying_half=doc["period_rule"]["carrying_half"],
        period_event_ids=tuple(doc["period_rule"]["event_ids"]),
        statistic=float(doc["test_a_decision"]["statistic"]),
        path=str(phase3.resolve()),
        sha256=hashlib.sha256(phase3.read_bytes()).hexdigest(),
    )
    carrier5 = None
    if phase5 is not None:
        doc5 = json.loads(phase5.read_text(encoding="utf-8"))
        carrier5 = sr._phase5_carrier(
            doc5,
            path=str(phase5.resolve()),
            sha256=hashlib.sha256(phase5.read_bytes()).hexdigest(),
        )
    why = sr.period_half_not_run(carrier5)
    period = run.lagged.period if why is None else LaggedPeriodReading(None, why)
    run = replace(
        run, carrying=carrying, phase5=carrier5, lagged=replace(run.lagged, period=period)
    )
    body = {
        **sr.supplementaries_body(run, config=config, phase5_config=phase5_config),
        "synthetic_stand_in": False,
        "phase1_verdict": {**phase1_seen, "git_commit": commit},
        "phase1_cleaning": copy.deepcopy(dict(cleaning)),
        "span": {"first_day": "2000-01-01", "last_day": "2015-12-31"},
        "registry": {"path": "/data/raw/pred_formal.html", "sha256": REGISTRY_SNAPSHOT_SHA256},
        "era_check": copy.deepcopy(dict(era_check)),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with monkeypatch.context() as mp:
        mp.setattr(verdict_module, "import_manifest", lambda: copy.deepcopy(manifest))
        sr.write_supplementaries_record(body, path, config=config, phase5_config=phase5_config)
    return path


#: §6.9.1–§6.9.4's verdicts a battery evaluation reads by default: nothing supported.
QUIET_BATTERY: dict[str, str] = dict.fromkeys(br.SECTIONS, "not_supported")

#: Six units' regressors for §6.9.2's fit, out of order, so the least-exposed unit (unit 2, at 4.0)
#: is not the first; x̄ = 5.5.
RESIDUAL_X: dict[int, float] = {1: 6.5, 2: 4.0, 3: 5.0, 4: 7.0, 5: 4.5, 6: 6.0}
#: Small deviations from a line, uncorrelated with it in sign.
RESIDUAL_NOISE: dict[int, float] = {1: 0.002, 2: -0.002, 3: -0.001, 4: 0.001, 5: 0.002, 6: -0.002}


def residual_block(deltas: Mapping[int, float]) -> dict[str, Any]:
    """§7.7's residual block as the battery record writes it, on §6.9.2's fit of ``deltas``.

    The units are :data:`RESIDUAL_X`'s, each with one event and one baseline window, regressed at
    §6.9.2's 100 km radius by the real test
    (:func:`gcpsig.alternatives.population_density.run_population_density_test`, its minimums set
    low enough for six units) and written by the record's writer
    (:func:`~gcpsig.alternatives.population_density.residual_entry`), through JSON as the record
    holds it. The block's numbers are the estimator's; the readings the tests expect of them are
    §7.7's, read by hand from the interval and Δ̄ each test asserts first.
    """
    effects = {
        unit: pd_.EggEffect(egg_id=unit, delta=deltas[unit], event_windows=1, baseline_windows=1)
        for unit in RESIDUAL_X
    }
    result = pd_.run_population_density_test(
        effects, {pd_.RADIUS_KM: dict(RESIDUAL_X)}, min_events=1, min_eggs=3
    )
    block: dict[str, Any] = json.loads(json.dumps(pd_.residual_entry(result)))
    return block


def residual_line(a: float, b: float, *, noise: bool = True) -> dict[str, Any]:
    """:func:`residual_block` on Δ = a + b·x, with :data:`RESIDUAL_NOISE` unless told otherwise."""
    return residual_block(
        {u: a + b * x + (RESIDUAL_NOISE[u] if noise else 0.0) for u, x in RESIDUAL_X.items()}
    )


def battery_evaluation(
    verdicts: Mapping[str, str] | None = None,
    *,
    at_fallback: Mapping[str, str] | None = None,
    residual: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The battery evaluation's verdicts at both levels, as
    :func:`gcpsig.alternatives.battery_eval.evaluate_central` records them (``levels`` keyed by
    ``str`` of each level), with statistics beside them: ``verdicts`` at α over
    :data:`QUIET_BATTERY`, and the same at α/4 but for ``at_fallback``.

    ``population_residual`` is §7.7's residual block (amendment 2026-12-06, fifth entry):
    ``residual``, or by default one reading no residual shown (Δ = −0.4 + 0.1·x, which meets zero
    at the least-exposed unit). ``population_slope`` is its fit's β̂, as
    :func:`~gcpsig.alternatives.battery_eval.evaluate_central` states it (``None`` where the block
    has none). The period form is :func:`period_battery_evaluation`'s, the producer's own."""
    at = {**QUIET_BATTERY, **(verdicts or {})}
    block = dict(residual_line(-0.4, 0.1) if residual is None else residual)
    return {
        "levels": {"0.05": dict(at), "0.0125": {**at, **(at_fallback or {})}},
        "device_family_mmd2": {"Orion": 1e-4},
        "population_slope": block["beta"],
        "population_residual": block,
        "event_category_mmd2": {},
        "timing_p": 0.01,
    }


#: The battery's minimums with §6.9.2's set low enough for six units of one event each.
PERIOD_BATTERY_MINIMUMS: dict[str, int] = {
    **PROVISIONAL_MINIMUMS,
    "events_per_egg": 1,
    "contributing_eggs": 3,
}


def period_battery_evaluation(
    monkeypatch: pytest.MonkeyPatch,
    verdicts: Mapping[str, str] | None = None,
    *,
    deltas: Mapping[int, float] | None = None,
) -> dict[str, Any]:
    """The period battery's evaluation, :func:`gcpsig.alternatives.battery_eval.evaluate_period`'s
    own record on a small accumulator, so the period form is the producer's and not typed here.

    Eight blocks of one position, each the event's tile and its five shadows
    (:class:`gcpsig.alternatives.period_battery.PeriodAccumulator`), every egg a unit at a site of
    its own. §6.9.2's per-egg mean squares are ``deltas`` on the event's tile and zero on its
    shadows, its regressor :data:`RESIDUAL_X`, so its fit, its slope and §7.7's residual block are
    the real test's on those units (by default Δ = −0.4 + 0.1·x with :data:`RESIDUAL_NOISE`, no
    residual shown). §6.9.1's and §6.9.3's verdicts are set, ``verdicts`` over
    :data:`QUIET_BATTERY` at both levels, and §6.9.4 reads ``consistent`` at p = 0.01 where
    ``verdicts`` says so and ``not_supported`` at p = 0.5 otherwise: their bootstraps and
    permutations are not what this reads, and what their Reporting keeps of them is stood in
    empty (no stratum's MMD², no pair) or at zero (§6.9.4's per-metric results). §6.9.2's verdict
    is its fit's.
    """
    at = {**QUIET_BATTERY, **(verdicts or {})}
    units = dict(
        {u: -0.4 + 0.1 * x + RESIDUAL_NOISE[u] for u, x in RESIDUAL_X.items()}
        if deltas is None
        else deltas
    )

    def site(egg: int) -> tuple[int, float, float]:
        return (egg, 0.0, 0.0)

    families = ("Mindsong", "Orion")
    acc = pb.PeriodAccumulator(families=families, site_of=lambda egg, when: site(egg))
    rng = np.random.default_rng(5)
    width = sum(4**n for n in range(1, 6))
    start = datetime(2005, 1, 1, tzinfo=UTC)
    for block in range(8):
        acc.add_block(
            block,
            [
                [
                    pb.TileReading(
                        start=start + timedelta(days=block, minutes=15 * j),
                        network=rng.standard_normal(width),
                        network_read=True,
                        family={f: rng.standard_normal(width) for f in families},
                        failed={},
                        squares=dict(units) if j == 0 else dict.fromkeys(units, 0.0),
                        metrics=rng.random(3),
                    )
                    for j in range(6)
                ]
            ],
        )
    control = {"§6.9.1": at["device_family"], "§6.9.3": at["event_category"]}
    timing = at["timing_archive"] == "consistent"
    with monkeypatch.context() as mp:
        mp.setattr(
            pb,
            "run_period_stratified_test",
            lambda strata, n, *, control_id, **kw: SimpleNamespace(
                verdict=control[control_id],
                contributing_events={},
                mmd2={},
                mmd2_interval={},
                unreadable={},
                pairs=(),
            ),
        )
        mp.setattr(
            pb,
            "run_period_timing_test",
            lambda *a, n_permutations, **kw: SimpleNamespace(
                rejected=timing,
                joint_p=0.01 if timing else 0.5,
                joint_statistic=0.25 if timing else 0.0,
                per_metric_p=(0.5, 0.5, 0.5),
                per_metric_statistic=(0.0, 0.0, 0.0),
                event_metric_means=(0.0, 0.0, 0.0),
                shadow_metric_means=(0.0, 0.0, 0.0),
                n_permutations=n_permutations,
                silent_counts=kw.get("silent_counts"),
            ),
        )
        record = be.evaluate_period(
            acc,
            coding={k: CATEGORIES[k % 3] for k in range(8)},
            log_population={pd_.RADIUS_KM: {site(u): x for u, x in RESIDUAL_X.items()}},
            c_phi=0.5,
            boot_seed=3,
            timing_seed=4,
            half="keep",
            depth=5,
            n_boot=50,
            b_timing=50,
            minimums=PERIOD_BATTERY_MINIMUMS,
        )
    evaluation: dict[str, Any] = json.loads(json.dumps(record))
    return evaluation


#: §6.9.5's weekday/weekend contrast the default record states: its MMD² difference, then its
#: weekday and weekend MMD². One contrast under both schemes, as
#: :func:`gcpsig.alternatives.day_of_week.run_day_of_week_analysis` computes it whatever the scheme
#: (dyadic, so they read back exactly).
BATTERY_DAY_OF_WEEK: tuple[float, float, float] = (0.5, 0.75, 0.25)
#: Each scheme's strata the default record states, by name (typed as the producer writes them),
#: each with its MMD²: the weekday/weekend scheme's are the contrast's two values, as the producer's
#: are; the seven-way's are odd 32nds, each distinct from every other value the record states.
BATTERY_STRATA: dict[str, dict[str, float]] = {
    "weekday_weekend": {"weekday": 0.75, "weekend": 0.25},
    "seven_way": {
        "Mon": 1 / 32,
        "Tue": 3 / 32,
        "Wed": 5 / 32,
        "Thu": 7 / 32,
        "Fri": 9 / 32,
        "Sat": 11 / 32,
        "Sun": 13 / 32,
    },
}
#: §6.9.6's band-share differences the default record states, by band.
BATTERY_BAND_SHARES: dict[str, float] = {"low": 0.0625, "mid": -0.1875, "high": 0.125}


def battery_exploratory(
    *, day_of_week_refused: str | None = None, spectral_band_refused: str | None = None
) -> dict[str, Any]:
    """§6.9.5's and §6.9.6's entries as :func:`gcpsig.alternatives.battery_run.exploratory_entries`
    writes them, each producer's result by ``dataclasses.asdict``, at
    :data:`BATTERY_DAY_OF_WEEK`, :data:`BATTERY_STRATA` and :data:`BATTERY_BAND_SHARES`; a section
    given a refusal carries the reason and no result, as the writer writes one its function
    refuses."""

    def day_of_week(scheme: str) -> dict[str, Any]:
        contrast, weekday, weekend = BATTERY_DAY_OF_WEEK
        return asdict(
            DayOfWeekResult(
                scheme=scheme,
                strata=tuple(
                    StratumEffect(name, 4, value, value - 0.5, value + 0.5)
                    for name, value in BATTERY_STRATA[scheme].items()
                ),
                weekday_mmd_squared=weekday,
                weekend_mmd_squared=weekend,
                weekday_weekend_difference=contrast,
                n_baseline_windows=40,
                config_echo={"scheme": scheme, "depth": 5, "n_boot": 10_000},
            )
        )

    spectral = SpectralBandResult(
        bands=tuple(
            BandComparison(
                name=name,
                f_low=0.001 * i,
                f_high=0.001 * (i + 1),
                event_mean_share=0.25 + share,
                baseline_mean_share=0.25,
                share_difference=share,
                share_ci95_low=share - 0.0625,
                share_ci95_high=share + 0.0625,
                event_mean_power=2.0,
                baseline_mean_power=1.5,
                power_difference=0.5,
            )
            for i, (name, share) in enumerate(BATTERY_BAND_SHARES.items())
        ),
        n_event_windows=10,
        n_baseline_windows=40,
        config_echo={"n_boot": 10_000},
    )
    reading = br.EXPLORATORY_READING
    return {
        "§6.9.5": (
            {"reading": reading, "refused": day_of_week_refused}
            if day_of_week_refused is not None
            else {
                "reading": reading,
                "refused": None,
                "schemes": {s: day_of_week(s) for s in br.DAY_OF_WEEK_SCHEMES},
                "composition": None,
                "composition_unread": "no coding was read",
            }
        ),
        "§6.9.6": (
            {"reading": reading, "refused": spectral_band_refused}
            if spectral_band_refused is not None
            else {"reading": reading, "refused": None, "result": asdict(spectral)}
        ),
    }


def _mask_result(verdict: MaskFamily) -> mf.MaskFamilyResult:
    fires = verdict is not MaskFamily.NOT_SUPPORTED
    return mf.MaskFamilyResult(
        statistic=0.01,
        p_value=0.004 if fires else 0.4,
        alpha=mf.ALPHA,
        n_permutations=10_000,
        magnitude_fires=fires,
        sign_tier=mf.SIGN_TIER_GATED,
        verdict=verdict,
        classes={},
        statistic_interval=(0.0, 0.02),
        n_events=12,
        exploratory_reason=None,
    )


#: The composer world's auxiliary manifest at R (``configs/auxiliary_manifest.yaml`` in its scratch
#: repository): every dataset frozen, so a record that checked each against it fails none.
AUXILIARY_FROZEN: dict[str, str] = {
    name: hashlib.sha256(f"the world's {name}".encode()).hexdigest() for name in aux.DATASETS
}


def auxiliary_manifest_text() -> str:
    """Return :data:`AUXILIARY_FROZEN` as the manifest file holds it."""
    return "".join(f"{name}: {digest}\n" for name, digest in AUXILIARY_FROZEN.items())


def auxiliary_checks() -> dict[str, dict[str, Any]]:
    """Return each dataset's check as the battery driver records it, against
    :data:`AUXILIARY_FROZEN`: each file's bytes the frozen file's (:func:`aux.check`)."""
    return {
        name: asdict(aux.Checked(f"/data/aux/{name}", digest, digest, None))
        for name, digest in AUXILIARY_FROZEN.items()
    }


def write_battery_record(
    path: Path,
    *,
    registered: RegisteredValues,
    phase3: Path,
    phase5: Path,
    commit: str,
    phase1_seen: dict[str, Any],
    cleaning: Mapping[str, Any],
    manifest: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    era_check: Mapping[str, Any],
    evaluation: Mapping[str, Any] | None = None,
    mask: MaskFamily | None = MaskFamily.NOT_SUPPORTED,
    auxiliary_failures: Mapping[str, str] | None = None,
    exploratory: Mapping[str, Any] | None = None,
) -> Path:
    """Write a battery record as ``scripts/study1_battery_run.py`` writes a real run's, through the
    record's own writers (:func:`~gcpsig.alternatives.battery_run.battery_body`,
    :func:`~gcpsig.alternatives.battery_run.mask_family_entry`,
    :func:`~gcpsig.alternatives.battery_run.write_battery_record`).

    The primary entries are ``evaluation``'s (:func:`battery_evaluation`'s quiet one by default) at
    K's levels, K's demotions and ``auxiliary_failures``' applied by the record's rule. §6.9.9's
    entry is its writer's on a test returning ``mask`` (``None``: its statistic undefined), or its
    no-reading entry where the Phase-5 record names no carrier (amendment 2026-12-10, second entry).
    The carrying readings are the Phase-3 and Phase-5 records' at ``phase3`` and ``phase5``, named
    by sha256, as the driver reads them; the fields the driver adds are set as a real run sets them.
    §6.9.5's and §6.9.6's entries are ``exploratory`` (:func:`battery_exploratory`'s by default).
    """
    failures = dict(auxiliary_failures or {})
    battery = registered.battery
    doc3 = json.loads(phase3.read_text(encoding="utf-8"))
    carrying = sr._carrying(
        doc3, path=str(phase3.resolve()), sha256=hashlib.sha256(phase3.read_bytes()).hexdigest()
    )
    doc5 = json.loads(phase5.read_text(encoding="utf-8"))

    def run_mask(*_args: Any, **_kwargs: Any) -> mf.MaskFamilyResult:
        if mask is None:
            raise ValueError("no event holds a read pair of one class")
        return _mask_result(mask)

    with monkeypatch.context() as mp:
        mp.setattr(mf, "run_mask_family_test", run_mask)
        mask_entry = br.mask_family_entry(
            mf.PairExcesses((), 0),
            surviving_tests=battery.surviving_tests,
            seed=1,
            exploratory_reason=None,
            auxiliary=br.mask_auxiliary(failures),
            # Phase 5's carrier, as the driver hands it: None where neither reading ran (amendment
            # 2026-12-10, second entry).
            phase5_carrier=doc5["primary"]["reading"]["carrier"],
        )
    body = {
        **br.battery_body(
            dict(evaluation or battery_evaluation()),
            carrier=carrying.carrier,
            carrying_half=carrying.carrying_half,
            phase3_record={
                "path": carrying.path,
                "sha256": carrying.sha256,
                "carrier": carrying.carrier,
                "carrying_half": carrying.carrying_half,
            },
            phase5_record={
                "path": str(phase5.resolve()),
                "sha256": hashlib.sha256(phase5.read_bytes()).hexdigest(),
                "carrier": doc5["primary"]["reading"]["carrier"],
            },
            mask_family=mask_entry,
            exploratory=battery_exploratory() if exploratory is None else dict(exploratory),
            registered=br.registered_echo(registered),
            inputs={
                "auxiliary": auxiliary_checks(),
                "auxiliary_failures": failures,
                "coding_note": None,
                "kappa": None,
            },
            auxiliary=aux.demotions(failures),
        ),
        "synthetic_stand_in": False,
        "phase1_verdict": {**phase1_seen, "git_commit": commit},
        "phase1_cleaning": copy.deepcopy(dict(cleaning)),
        "span": {"first_day": "2000-01-01", "last_day": "2015-12-31"},
        "registry": {"path": "/data/raw/pred_formal.html", "sha256": REGISTRY_SNAPSHOT_SHA256},
        "era_check": copy.deepcopy(dict(era_check)),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with monkeypatch.context() as mp:
        mp.setattr(verdict_module, "import_manifest", lambda: copy.deepcopy(manifest))
        br.write_battery_record(body, path, root_seed=1, exploratory_reason=None)
    return path
