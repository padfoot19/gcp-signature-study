r"""§6.8.1 on its real substrate: Test A's and Phase 5's underlying p-values on pseudorandom clones.

§6.8.1 (amendment 2026-11-10, fifth entry) runs Test A on a pseudorandom clone of the tuning-span
archive, one clone a replicate, on the tuning set's registered event windows against their §4.5
baselines drawn for that replicate. Since the period rule (amendment 2026-11-25) Test A's p
combines two rules, and the period rule's p two halves, each by twice the smaller p, so neither is
uniform under the null; the arm reads the three underlying p-values, each by the K–S test and the
Type-I rate conjunct at α/3 (amendment 2026-11-26, fourth entry). The Phase-5 arm reads Phase 5's
two readings' p-values the same way at α/2. This module is both arms' replicate and their verdicts.

- :func:`pseudorandom_replicate` draws one clone (:func:`gcpsig.controls.pseudorandom_clone.
  clone_archive`), cleans it as the archive is cleaned (:func:`gcpsig.acquisition.clean.
  clean_archive`, §4.2's error list), indexes it, and runs Test A on the tuning set at the
  headline configuration under both rules: the central window against its matched baselines,
  and the period rule's blocks, its shadows weeks of the tuning set. Then Phase 5 under both
  rules (§6.7): the central M_b joint headline on the event windows against Phase 5's own
  baselines, which prefer an exact active-egg-set match, and the period reading on the period
  rule's tiles, each window's triple read against its own null (amendment 2026-11-27). It returns
  each underlying p and their combinations, and the D⁽²⁾ p, which §6.8.1 reports and gates
  nothing on.
- :func:`split_level_arm` reads the arm: each named stream by
  :func:`gcpsig.controls.runners.uniformity.null_stream_rule` at α over the streams, the K–S
  test and the conjunct alike, failing if any stream fails, with the combined p's rejection rate
  reported. :func:`read_test_a_arm` and :func:`read_phase5_arm` read the two arms, kept apart
  because their failures differ: the Test-A arm's blocks lock-in, the Phase-5 arm's demotes
  Outcomes 1, 4, 6 and 8 (§6.8.1, §10).

The driver that runs the 200 replicates and writes the verdict the lock-in gate reads is
``scripts/study1_pseudorandom_control.py``; the gate re-derives both arms from the stored
replicates (:func:`gcpsig.controls.runners.null_control_verdict.null_control_verdict_failures`).
Nothing here reads an archive file but the directory it is given.

References
----------
- ``docs/pre_registration.md`` §6.8.1, §6.8.2, §5.3, §6.1, §6.7, §10.
- ``docs/amendments.md`` 2026-11-10 (fifth entry); 2026-11-26 (fourth entry); 2026-11-27.
"""

from __future__ import annotations

import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final, Protocol

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.clean import DEFAULT_ROTTEN_EGG_SPEC, clean_archive
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import RNG_SEED, TUNING_SET
from gcpsig.controls.pseudorandom_clone import clone_archive
from gcpsig.controls.runners.null_stream import (
    TYPE_I_RATE_LEVEL,
    NullStreamVerdict,
    null_stream_rule,
)
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.matching import match_contrast
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.mmd.permutation import require_prereg_permutations
from gcpsig.network.inputs import central_windows, period_triples
from gcpsig.network.period import period_phase5_test
from gcpsig.network.phase5 import NULL_DRAWS, run_phase5
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised.period_rule import combined_p
from gcpsig.supervised.phase3.features import contrast_features
from gcpsig.supervised.phase3.period import period_reading, prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_DEPTH, HEADLINE_KERNEL, HEADLINE_T
from gcpsig.supervised.test_a import run_test_a_on_features

#: The arm's family level, split over its streams.
ARM_ALPHA: Final[float] = 0.05
#: The seed coordinates of a replicate's matching and central Test A, beside the clone's own; the
#: period rule draws on production's seed rule (:func:`gcpsig.supervised.phase3.period.
#: period_reading`), the same permutations for every replicate, each replicate's data its own.
MATCH_STREAM: Final[int] = 6_811
TEST_A_STREAM: Final[int] = 6_812
#: Phase 5's baselines are its own draw (§6.7's exact-set preference), and its central test's
#: permutations its own; the period reading draws on production's seed rule, as Test A's does.
PHASE5_MATCH_STREAM: Final[int] = 6_813
PHASE5_STREAM: Final[int] = 6_814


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
    #: Phase 5's central M_b joint headline p and its period reading's; Phase 5's decision p,
    #: twice the smaller (§6.7); and the exploratory D⁽²⁾ p, reported and gating nothing.
    p5_central_p: float
    p5_period_p: float
    p5_combined_p: float
    p5_d2_p: float
    #: Phase 5's central contrast: its events, baselines, and the events whose baselines fell
    #: back from the exact active-egg set to §4.5's ±2 count.
    p5_n_events: int
    p5_n_baselines: int
    p5_fell_back: int
    #: What the period rule's read-once pass took out, each position with the blocks that read its
    #: tiles first, and the pairs of blocks whose kept tiles partly overlap (:meth:`gcpsig.
    #: supervised.phase3.period.PeriodBlocks.sharing_record`; amendment 2026-12-09, seventh entry).
    #: Empty in a record written before it, which read every shared tile in both blocks.
    period_tiles: Mapping[str, Sequence[Mapping[str, Any]]] = field(default_factory=dict)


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
    phase5_null_draws: int | None = NULL_DRAWS,
) -> SubstrateReplicate:
    """Run one §6.8.1 replicate: a tuning-span clone, cleaned, and Test A and Phase 5 on both rules.

    ``work_dir`` takes the clone and its cleaned archive, removed afterwards unless
    ``keep_files``. ``rotten_egg_spec`` is :func:`gcpsig.acquisition.clean.clean_archive`'s: the
    §4.2 list by default, ``None`` for no masking. ``phase5_null_draws`` is §6.7's draws a
    window (:func:`gcpsig.network.phase5.run_phase5`).

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered B, or ``phase5_null_draws`` below
        §6.7's, without a reason.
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
        p5_matches = match_contrast(
            [(w.t_start, w.duration_seconds) for w in admitted.formal],
            tau=SUBPATH_TAU_HEADLINE,
            index=index,
            first_day=first_day,
            last_day=last_day,
            registry=registry,
            rng=np.random.default_rng(_seed(PHASE5_MATCH_STREAM, replicate)),
            prefer_exact_active_set=True,
        )
        central5 = central_windows(
            processed,
            [(w, m) for w, m in zip(admitted.formal, p5_matches, strict=True) if m.baselines],
        )
        phase5 = run_phase5(
            central5.events,
            central5.baselines,
            B=n_permutations,
            seed=_seed(PHASE5_STREAM, replicate),
            exploratory_reason=exploratory_reason,
            active_set_shortfall_reason=central5.shortfall_reason(),
            null_draws=phase5_null_draws,
            baseline_events=central5.baseline_events,
        )
        phase5_period = period_phase5_test(
            period_triples(
                processed,
                blocks,
                null_draws=phase5_null_draws,
                exploratory_reason=exploratory_reason,
            ),
            n_permutations=n_permutations,
            exploratory_reason=exploratory_reason,
        )
    finally:
        if not keep_files:
            shutil.rmtree(clone_dir, ignore_errors=True)
            shutil.rmtree(processed, ignore_errors=True)
    decision, _ = combined_p(central.p_value, period.p_pair)
    p5_decision, _ = combined_p(phase5.joint_headline.p_value, phase5_period.p)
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
        p5_central_p=float(phase5.joint_headline.p_value),
        p5_period_p=float(phase5_period.p),
        p5_combined_p=float(p5_decision),
        p5_d2_p=float(phase5.second_moment.ran().p_value),
        p5_n_events=len(central5.events),
        p5_n_baselines=len(central5.baselines),
        p5_fell_back=len(central5.fell_back),
        period_tiles=blocks.sharing_record(),
    )


class ArmStreams(Protocol):
    """A replicate the arms read: §6.8.1's and §6.8.2's name their streams alike."""

    @property
    def central_p(self) -> float:
        """Test A's central-window p-value."""
        ...

    @property
    def keep_p(self) -> float:
        """The period rule's sign-keeping half's p-value."""
        ...

    @property
    def flip_p(self) -> float:
        """The period rule's sign-flipping half's p-value."""
        ...

    @property
    def combined_p(self) -> float:
        """Test A's combined p-value, reported."""
        ...

    @property
    def p5_central_p(self) -> float:
        """Phase 5's central joint headline p-value."""
        ...

    @property
    def p5_period_p(self) -> float:
        """Phase 5's period reading's p-value."""
        ...

    @property
    def p5_combined_p(self) -> float:
        """Phase 5's combined p-value, reported."""
        ...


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


def read_phase5_arm(replicates: Sequence[ArmStreams]) -> ArmVerdict:
    """Read §6.8.1's Phase-5 arm from its replicates, its two readings' p at α/2.

    The central M_b joint headline's p and the period reading's (amendment 2026-11-26, fourth
    entry). A failure demotes Outcomes 1, 4, 6 and 8 (§10); D⁽²⁾'s stream is reported beside it
    and gates nothing (§12.1).
    """
    return split_level_arm(
        {
            "central": [r.p5_central_p for r in replicates],
            "period": [r.p5_period_p for r in replicates],
        },
        combined=[r.p5_combined_p for r in replicates],
    )


def read_test_a_arm(replicates: Sequence[ArmStreams]) -> ArmVerdict:
    """Read §6.8.1's Test-A arm from its replicates (amendment 2026-11-26, fourth entry)."""
    return split_level_arm(
        {
            "central": [r.central_p for r in replicates],
            "keep": [r.keep_p for r in replicates],
            "flip": [r.flip_p for r in replicates],
        },
        combined=[r.combined_p for r in replicates],
    )


def lock_in_echo(*, c_phi: float) -> dict[str, Any]:
    """Return §6.8.1's lock-in verdict echo: the run's construction, at the registered values."""
    from gcpsig.mmd.permutation import B_PREREG

    return {
        "synthetic_stand_in": False,
        "c_phi": float(c_phi),
        "seed": int(RNG_SEED),
        "streams": {
            "match": MATCH_STREAM,
            "test_a": TEST_A_STREAM,
            "phase5_match": PHASE5_MATCH_STREAM,
            "phase5": PHASE5_STREAM,
        },
        "B": int(B_PREREG),
        "depth": int(HEADLINE_DEPTH),
        "T_seconds": int(HEADLINE_T),
        "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
        "phase5_null_draws": int(NULL_DRAWS),
    }
