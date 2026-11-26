r"""§6.8.1 on its real substrate: Test A's underlying p-values on pseudorandom clones of the tuning set.

§6.8.1 (amendment 2026-11-10, fifth entry) runs Test A on a pseudorandom clone of the tuning-span
archive, one clone a replicate, on the tuning set's registered event windows against their §4.5
baselines drawn for that replicate. Since the period rule (amendment 2026-11-25) Test A's p
combines two rules, and the period rule's p two halves, each by twice the smaller p, so neither is
uniform under the null; the arm reads the three underlying p-values, each by the K–S test and the
Type-I rate conjunct at α/3 (amendment 2026-11-26, fourth entry). This module is that arm's
replicate and its verdict.

- :func:`pseudorandom_replicate` draws one clone (:func:`gcpsig.controls.pseudorandom_clone.
  clone_archive`), cleans it as the archive is cleaned (:func:`gcpsig.acquisition.clean.
  clean_archive`, §4.2's error list), indexes it, and runs Test A on the tuning set at the
  headline configuration under both rules: the central window against its matched baselines,
  and the period rule's blocks, its shadows weeks of the tuning set. It returns the central p,
  the two halves' p, the pair and the combined decision p.
- :func:`split_level_arm` reads the arm: each named stream by
  :func:`gcpsig.controls.runners.uniformity.null_stream_rule` at α over the streams, the K–S
  test and the conjunct alike, failing if any stream fails, with the combined p's rejection rate
  reported.

**Not built here, stated.** The Phase-5 arm on the real substrate: Phase 5 has no run on an
archive yet, for either rule, while §6.7's coverage handling is measured
(``docs/phase5_diagnostics.md`` 2026-11-26); and the driver that runs 200 replicates and writes the
verdict the lock-in gate reads. Nothing here reads an archive file but the directory it is given.

References
----------
- ``docs/pre_registration.md`` §6.8.1, §6.8.2, §5.3, §6.1.
- ``docs/amendments.md`` 2026-11-10 (fifth entry); 2026-11-26 (fourth entry).
"""

from __future__ import annotations

import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.clean import DEFAULT_ROTTEN_EGG_SPEC, clean_archive
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import RNG_SEED, TUNING_SET
from gcpsig.controls.pseudorandom_clone import clone_archive
from gcpsig.controls.runners.uniformity import (
    TYPE_I_RATE_LEVEL,
    NullStreamVerdict,
    null_stream_rule,
)
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.matching import match_contrast
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.period_rule import combined_p
from gcpsig.supervised.phase3.features import contrast_features
from gcpsig.supervised.phase3.period import period_reading, prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_DEPTH, HEADLINE_KERNEL, HEADLINE_T
from gcpsig.supervised.test_a import run_test_a_on_features

#: Test A's three underlying streams, in the arm's order.
TEST_A_STREAMS: Final[tuple[str, ...]] = ("central", "keep", "flip")
#: The arm's family level, split over its streams.
ARM_ALPHA: Final[float] = 0.05
#: The seed coordinates of a replicate's matching and central Test A, beside the clone's own; the
#: period rule draws on production's seed rule (:func:`gcpsig.supervised.phase3.period.
#: period_reading`), the same permutations for every replicate, each replicate's data its own.
MATCH_STREAM: Final[int] = 6_811
TEST_A_STREAM: Final[int] = 6_812


@dataclass(frozen=True)
class SubstrateReplicate:
    """One clone's Test A on the tuning set: the three underlying p-values and their combinations."""

    replicate: int
    central_p: float
    keep_p: float
    flip_p: float
    #: The period rule's p, twice the smaller half's; and Test A's, twice the smaller rule's.
    pair_p: float
    combined_p: float
    #: The central contrast's events and baselines, and the period rule's blocks.
    n_events: int
    n_baselines: int
    n_blocks: int
    #: The clone's own report: its trials' mean and χ² against Binomial(200, ½) (§6.8.1).
    clone: Mapping[str, Any]


def _seed(*parts: int) -> int:
    return int(np.random.SeedSequence([RNG_SEED, *parts]).generate_state(1)[0])


def pseudorandom_replicate(
    raw_dir: Path | str,
    work_dir: Path | str,
    registry: EventRegistry,
    *,
    replicate: int,
    c_phi: float,
    n_permutations: int,
    first_day: date = TUNING_SET[0],
    last_day: date = TUNING_SET[1],
    rotten_egg_spec: Path | str | None = DEFAULT_ROTTEN_EGG_SPEC,
    exploratory_reason: str | None = None,
    keep_files: bool = False,
) -> SubstrateReplicate:
    """Run one §6.8.1 replicate: a clone of the tuning span, cleaned, and Test A on both rules.

    ``work_dir`` takes the clone and its cleaned archive, removed afterwards unless
    ``keep_files``. ``rotten_egg_spec`` is :func:`gcpsig.acquisition.clean.clean_archive`'s: the
    §4.2 list by default, ``None`` for no masking.

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered B without a reason.
    ValueError
        As the clone, the cleaning, the admission or Test A raise; or if ``work_dir`` holds this
        replicate's directories already.
    """
    require_prereg_permutations(
        n_permutations,
        context="§6.8.1 on its real substrate, one replicate",
        exploratory_reason=exploratory_reason,
    )
    work = Path(work_dir)
    clone_dir, processed = work / f"clone_{replicate:04d}", work / f"processed_{replicate:04d}"
    if clone_dir.exists() or processed.exists():
        raise ValueError(f"replicate {replicate}'s directories already exist under {work}")
    try:
        report = clone_archive(
            raw_dir, clone_dir, first_day=first_day, last_day=last_day, replicate=replicate
        )
        clean_archive(clone_dir, processed, rotten_egg_spec=rotten_egg_spec)
        index = build_archive_index(processed, first_day, last_day)
        windows = plan_event_windows(registry, durations=LOCKED_DURATIONS).of("tuning", HEADLINE_T)
        admitted = admit_windows(windows, index, tau=SUBPATH_TAU_HEADLINE)
        matches = match_contrast(
            [(w.t_start, w.duration_seconds) for w in admitted.formal],
            tau=SUBPATH_TAU_HEADLINE,
            index=index,
            first_day=first_day,
            last_day=last_day,
            registry=registry,
            rng=np.random.default_rng(_seed(MATCH_STREAM, replicate)),
        )
        kept = [(w, m) for w, m in zip(admitted.formal, matches, strict=True) if m.baselines]
        contrast = contrast_features(processed, kept, tau=SUBPATH_TAU_HEADLINE)
        events, baselines = contrast.at_depth(HEADLINE_DEPTH)
        central = run_test_a_on_features(
            events,
            baselines,
            depth=HEADLINE_DEPTH,
            T_seconds=HEADLINE_T,
            c_phi=c_phi,
            kernel=HEADLINE_KERNEL,
            B=n_permutations,
            seed=_seed(TEST_A_STREAM, replicate),
            exploratory_reason=exploratory_reason,
        )
        blocks = prepare_period_blocks(
            processed,
            registry,
            [w.event_id for w in windows],
            index=index,
            first_day=first_day,
            last_day=last_day,
            tau=SUBPATH_TAU_HEADLINE,
            sample_set="tuning",
        )
        period = period_reading(
            blocks,
            c_phi=c_phi,
            n_permutations=n_permutations,
            exploratory_reason=exploratory_reason,
        )
    finally:
        if not keep_files:
            shutil.rmtree(clone_dir, ignore_errors=True)
            shutil.rmtree(processed, ignore_errors=True)
    decision, _ = combined_p(central.p_value, period.p_pair)
    return SubstrateReplicate(
        replicate=replicate,
        central_p=float(central.p_value),
        keep_p=float(period.p_keep),
        flip_p=float(period.p_flip),
        pair_p=float(period.p_pair),
        combined_p=float(decision),
        n_events=len(contrast.event_ids),
        n_baselines=len(contrast.baseline_event_ids),
        n_blocks=period.n_blocks,
        clone={"mean": report.mean, "chi2": report.chi2, "files": len(report.files)},
    )


@dataclass(frozen=True)
class ArmVerdict:
    """An arm read on its underlying streams at a split level (amendment 2026-11-26, fourth entry)."""

    level: float
    streams: Mapping[str, NullStreamVerdict]
    passed: bool
    #: The combined decision p's rejection rate at 0.05, reported and not tested.
    combined_rejection_rate: float | None


def split_level_arm(
    streams: Mapping[str, Sequence[float] | npt.NDArray[np.float64]],
    *,
    alpha: float = ARM_ALPHA,
    combined: Sequence[float] | None = None,
) -> ArmVerdict:
    """Read an arm: each stream by the K–S test and the Type-I rate conjunct at α over the streams.

    The arm passes iff every stream passes. ``combined`` is the decision p's stream, whose rate
    below 0.05 is reported.

    Raises
    ------
    ValueError
        If there is no stream, the streams differ in length, or a stream is not p-values
        (:func:`gcpsig.controls.runners.uniformity.null_stream_rule`).
    """
    if not streams:
        raise ValueError("an arm reads at least one stream")
    lengths = {len(v) for v in streams.values()}
    if len(lengths) != 1:
        raise ValueError(f"the streams differ in length: {sorted(lengths)}")
    level = alpha / len(streams)
    read = {
        name: null_stream_rule(np.asarray(v, dtype=np.float64), alpha=level, rate_alpha=level)
        for name, v in streams.items()
    }
    rate = (
        None
        if combined is None
        else float(np.mean(np.asarray(combined, dtype=np.float64) < TYPE_I_RATE_LEVEL))
    )
    return ArmVerdict(
        level=level,
        streams=read,
        passed=all(v.passed for v in read.values()),
        combined_rejection_rate=rate,
    )


def read_test_a_arm(replicates: Sequence[SubstrateReplicate]) -> ArmVerdict:
    """Read §6.8.1's Test-A arm from its replicates (amendment 2026-11-26, fourth entry)."""
    return split_level_arm(
        {
            "central": [r.central_p for r in replicates],
            "keep": [r.keep_p for r in replicates],
            "flip": [r.flip_p for r in replicates],
        },
        combined=[r.combined_p for r in replicates],
    )
