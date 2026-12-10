r"""The §7.6 / §7.8-C2 follow-up measurement: four reported rates in one run, fixed before any replicate.

Why this exists
---------------
Four synthetic measurements are owed, each reported and gating nothing, and the registry asks for
them in one follow-up run (``docs/commitment_registry.yaml``):

1. **The conditional specificity** (``s1-level-locus-conditional-specificity``; amendment
   2026-10-01, second entry, K4). The persistence verification (Atlas 1008810[]) read generator
   (ii) at ρ* = 4.11 × 10⁻⁴ as directional on 4 of 198 live replicates and the sign-mixed push at
   the matching size on 2 of 157, counting every live replicate, while §7.6 is read only after Test
   A rejects. The rate among the replicates where Test A rejects is owed, so every central record
   here carries Test A's p (linear kernel, B = 10,000) beside Test B's §7.6 reading at c = 0.5 and
   τ_s = 3.
2. **The random-sign push** (``s1-level-locus-random-sign-push``; third entry, C2). The verification's
   sign-mixed cell split its events exactly half up, half down, whose odd part has expectation
   −‖a‖²/(n − 1): the most favourable case. Here each event window's sign is an independent fair
   coin (:func:`random_sign_push_trial_sums`), at the netvar-matched size.
3. **The removed population** (``s1-lag-reading-removed-population``; third entry, C1). The lag
   verification (1009207[]) counted persistence share ≥ 0.5 over every replicate and recorded no
   base region. Here the seven push-like cells (the lag plan's FLAT cells) are re-run with the base
   region recorded, and the §7.8-C2 reading is counted among the replicates the conjunct removes:
   the 2026-08-24 correlation region holds and the persistence share is ≥ 0.5
   (:func:`removed_by_the_conjunct`).
4. **The lag reading under the period rule** (``s1-lag-structure-reading``; the owner's decision of
   2026-12-04). When the period rule carries Test A, the lag reading reads the period rule's Test
   B, one row a schedule, whose shadows the covariance treats as independent rows; it was verified
   only on the central Test B. Here the sixteen cells of 1009207[] are read through the period
   rule's construction on the main-set calendar (:func:`measure_period`), and their rates are read
   as that verification read them centrally.

The arms
--------
*Central* (:func:`measure_central`). The verifications' construction, unchanged but for the seed:
30 eggs, 900-s windows, 467 event and 4,670 baseline windows (§6.8.7's M, the main-set windows
Test A reads, since the owner's decision of 2026-12-08, item 20 (a), and 465 from amendment
2026-11-30, third entry, through ``level_locus_verification.N_EVENT``), the §5.1 feature at τ_s = 3
and L = 5, Test B through its own entry point at c = 0.5 (B = 100: nothing read here depends on
its permutations), and the §7.6 locus and §7.8-C2 lag reading through the adopted functions. Test
A is the event-set engine's (one level permutation at B = 10,000 on the replicate's fourth child,
:func:`~gcpsig.controls.runners.level_locus_verification.level_permutation`), read at every c of
§9.1's grid, so the conditional rate can be read at whichever c §9.1 selects.

*Period* (:func:`measure_period`). The period rule's §7.6 input on the pinned main-set calendar: the
464 events the rule admits (#223 is left, amendment 2026-11-25, item 2), each with its §5.3 tiles
(:func:`~gcpsig.controls.runners.period_floors.event_tiles`, 23,235 in all) and five shadow
schedules of the same tile count. That is every tile, the rule as it stood before amendment
2026-12-09 (seventh entry)'s read-once pass (17,958 tiles of 414 events there since,
:func:`~gcpsig.controls.runners.period_floors.read_once_tiles`); the run recorded in
``docs/phase6_diagnostics.md`` read it, and the geometry is kept as measured, so its plans and
records still read together. Every event tile is a 900-s window of the cell's own generator; every
shadow tile is the binomial null. For a sign-mixed cell the sign is the event's, all of its tiles
sharing it, half the events up and half down in event order, as the central cell splits its windows.
Each schedule's tiles are summed by production (:func:`gcpsig.supervised.period_rule. block_sums`)
and Test B reads each schedule's mean tile feature at c = 0.5 and τ_s = 3, as
:func:`gcpsig.supervised.phase3.period.period_locus_result` reads it (:func:`period_test_b`, which
differs from it only in drawing its permutations from this run's seed).

Seeds and tasks
---------------
A replicate's root is ``[SEED, the arm's code, blake2b(label), replicate]``
(:func:`replicate_seed_sequence`): :data:`SEED` is this measurement's own, fixed here before any
replicate (amendment 2026-10-08), and no other module draws from it. A task is one replicate of one
cell: task ``k`` is replicate ``k mod N_SIM`` of cell ``measurement_plan()[k // N_SIM]``
(:func:`task_of`); the central cells come first.

What this does not establish
----------------------------
It is a synthetic-injection measurement and reads no archive file; the calendar it reads is the
registry's, not the RNG's. It gates nothing, and nothing it reports moves a cut or a region: a rate
outside what §7.6 or §7.8-C2 says is a disclosure for the owner, not a re-cut
(``docs/preregistration_design_notes.md`` 2026-12-05, second entry).

References
----------
- ``docs/pre_registration.md`` §7.6 (the directional region's verification and identity
  paragraphs), §7.8-C2, §5.3, §6.8.7, §9.1–§9.2.
- ``docs/amendments.md`` 2026-09-19 (second entry), 2026-10-01 (second and third entries),
  2026-11-25, 2026-11-30 (third entry).
- ``docs/phase6_diagnostics.md`` 2026-09-18 (both entries) and 2026-09-19: the recorded runs.
- ``docs/phase6_diagnostics.md`` 2026-12-08: this measurement's run and its reading (seed
  2026120501, commit ``0e29b54``, Atlas ``1053927[]`` and ``1053928[]``, six tasks re-run as
  ``1054540``, summary ``1055547``), read against the design note; it moves nothing.
- Clopper, C. J. and Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated
  in the case of the binomial. *Biometrika* 26(4), 404–413.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt
from scipy.stats import beta

from gcpsig.acquisition._gcp_format import TRIAL_THEORETICAL_VARIANCE
from gcpsig.controls.runners import lag_structure_verification as lag
from gcpsig.controls.runners import level_locus_persistence_verification as persistence
from gcpsig.controls.runners import level_locus_verification as directional
from gcpsig.controls.runners import period_reading
from gcpsig.controls.runners.power_sweep import DEFAULT_ALPHA_REJECTION, _generate_window_trial_sums
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.signature import LOCKED_PHI_C_GRID
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.lag_structure import LagStructure
from gcpsig.supervised.level_locus import (
    LEVEL_LOCUS_C,
    LEVEL_LOCUS_DEPTH,
    PERSISTENCE_SHARE_MAX,
    LevelLocus,
    classify_level_locus,
    in_directional_region,
)
from gcpsig.supervised.phase3.period import PERIOD_DEPTH
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
Arm = Literal["central", "period"]
Measurement = Literal[
    "conditional_specificity", "random_sign_push", "removed_population", "period_lag_reading"
]

#: The summary's id: a dated measurement's, never a control's, so the lock-in gate refuses it.
MEASUREMENT_ID: Final[str] = "§7.6 / §7.8-C2 follow-up measurement (dated, 2026-12-05)"
#: The summary's file name.
SUMMARY_FILE: Final[str] = "followup_summary.json"
#: This measurement's seed, fixed here before any replicate (amendment 2026-10-08); distinct from
#: the three verifications' 2026091703, 2026091704 and 2026091805 and from ``RNG_SEED``.
SEED: Final[int] = 2026120501
#: Each arm's word in a replicate's root.
ARM_CODE: Final[Mapping[str, int]] = {"central": 1, "period": 2}

#: Replicates a cell: the three verifications' 200 (``lag_structure_verification.N_SIM``). An open
#: fork for the owner (``docs/preregistration_design_notes.md`` 2026-12-05, second entry): 200
#: bounds a 2% rate to roughly [0.6%, 5%].
N_SIM: Final[int] = lag.N_SIM
#: The central arm's geometry: the verifications', §6.8.7's M and ten baselines an event: 467
#: since the owner's decision of 2026-12-08 (item 20 (a)); the dated run drew 465.
N_EVENT: Final[int] = directional.N_EVENT
N_BASELINE: Final[int] = directional.N_BASELINE
N_EGGS: Final[int] = directional.N_EGGS
T_SECONDS: Final[int] = directional.T_SECONDS
#: Test-B permutations, as the verifications ran: every share, the odd and persistence shares, the
#: lag excesses and their covariance come from the observed samples, which no permutation enters.
B_SHARES: Final[int] = lag.B_SHARES
EXPLORATORY_REASON: Final[str] = (
    "§7.6 / §7.8-C2 follow-up measurement: the shares, the odd and persistence shares and the lag "
    "excesses are read from the observed samples only, which no permutation draw enters"
)
#: Test A is read at every c of §9.1's grid, from one level permutation at B = 10,000.
TEST_A_C_GRID: Final[tuple[float, ...]] = tuple(LOCKED_PHI_C_GRID)
#: The c the conditional rate is headlined at: §9.1's provisional selection
#: (``scripts/study1_period_reading.py``'s ``PROVISIONAL``). An open fork until K locks c.
HEADLINE_TEST_A_C: Final[float] = 0.5
#: Test A rejects where its p is below α = 0.05, §6.1's, as the event-set engine reads a power.
ALPHA: Final[float] = float(DEFAULT_ALPHA_REJECTION)
#: Reported beside: where the central rule carries the combined decision (§5.3 item 6, twice the
#: smaller of the central p and the period pair), the decision rejects only below α/2 on the
#: central p. Which of the two the conditional rate is read at is an open fork.
CENTRAL_CARRYING_ALPHA: Final[float] = ALPHA / 2
#: The two Test-A rejection thresholds the conditional rate is read at, the headline first.
REJECTION_ALPHAS: Final[tuple[float, float]] = (ALPHA, CENTRAL_CARRYING_ALPHA)
#: The two-sided confidence of every reported interval.
CONFIDENCE: Final[float] = 0.95

#: The new cell: the netvar-matched push, each event window's sign an independent fair coin.
RANDOM_SIGN_LABEL: Final[str] = "random_sign_push_netvar_matched"
#: The conditional-specificity cells, by the lag plan's labels (both the persistence plan's):
#: generator (ii) at ρ* and the sign-mixed push at the size matched to it.
CONDITIONAL_LABELS: Final[tuple[str, str]] = (
    "coherence_rho_star",
    "mixed_push_rho_star_equivalent",
)
#: The sign-mixed generators: an event's tiles share its sign under the period rule.
_SIGNED_GENERATORS: Final[frozenset[str]] = frozenset({"mixed_push", "coherence_plus_mixed_push"})


def removed_population_labels() -> tuple[str, ...]:
    """Return the seven push-like cells: the lag plan's FLAT cells, in its order."""
    return tuple(c.label for c in lag.verification_plan() if c.expect is lag.Expect.FLAT)


@dataclass(frozen=True)
class Cell:
    """One cell of the measurement: an arm, a label, and the measurements that read it."""

    arm: Arm
    label: str
    measurements: tuple[Measurement, ...]

    @property
    def key(self) -> str:
        """The cell's name in records and the summary: ``<arm>:<label>``."""
        return f"{self.arm}:{self.label}"


def measurement_plan() -> tuple[Cell, ...]:
    """Return the cells, in task order: the central arm's nine, then the period arm's sixteen."""
    removed = set(removed_population_labels())
    central: list[Cell] = []
    for cell in lag.verification_plan():
        tags: list[Measurement] = []
        if cell.label in CONDITIONAL_LABELS:
            tags.append("conditional_specificity")
        if cell.label in removed:
            tags.append("removed_population")
        if tags:
            central.append(Cell("central", cell.label, tuple(tags)))
    central.append(Cell("central", RANDOM_SIGN_LABEL, ("random_sign_push",)))
    period = [Cell("period", c.label, ("period_lag_reading",)) for c in lag.verification_plan()]
    return (*central, *period)


def n_tasks() -> int:
    """Return the run's task count: every cell's :data:`N_SIM` replicates."""
    return len(measurement_plan()) * N_SIM


def task_of(task: int) -> tuple[Cell, int]:
    """Return task ``task``'s cell and replicate.

    Raises
    ------
    ValueError
        If ``task`` is not an int in ``[0, n_tasks())``.
    """
    if type(task) is not int or not 0 <= task < n_tasks():
        raise ValueError(f"a task is an int in [0, {n_tasks()}); got {task!r}")
    return measurement_plan()[task // N_SIM], task % N_SIM


def task_index(key: str, replicate: int) -> int:
    """Return the task of cell ``key``'s replicate ``replicate``: :func:`task_of`'s inverse.

    Raises
    ------
    ValueError
        If no cell has the key, or the replicate is not in ``[0, N_SIM)``.
    """
    keys = [cell.key for cell in measurement_plan()]
    if key not in keys or type(replicate) is not int or not 0 <= replicate < N_SIM:
        raise ValueError(f"no task is cell {key!r}'s replicate {replicate!r}")
    return keys.index(key) * N_SIM + replicate


def label_word(label: str) -> int:
    """Return the 32-bit word a label enters a seed as: ``blake2b`` of it, never ``hash()``."""
    return int.from_bytes(hashlib.blake2b(label.encode(), digest_size=4).digest(), "big")


def replicate_seed_sequence(cell: Cell, replicate: int) -> np.random.SeedSequence:
    """Return one replicate's root: :data:`SEED`, the arm's code, the label's word, the index."""
    return np.random.SeedSequence([SEED, ARM_CODE[cell.arm], label_word(cell.label), replicate])


def _seed_of(seq: np.random.SeedSequence) -> int:
    return int(seq.generate_state(1, dtype=np.uint32)[0])


def lag_cell(label: str) -> lag.Cell:
    """Return the lag plan's cell of this label.

    Raises
    ------
    KeyError
        If the lag plan has no such cell.
    """
    matches = [c for c in lag.verification_plan() if c.label == label]
    if len(matches) != 1:
        raise KeyError(f"the lag plan has {len(matches)} cells labelled {label!r}")
    return matches[0]


# ---------------------------------------------------------------------------
# Draws
# ---------------------------------------------------------------------------


def random_sign_push_trial_sums(
    *, delta: float, n_windows: int, seed_seq: np.random.SeedSequence
) -> tuple[F32, npt.NDArray[np.int8]]:
    """Draw ``(T, n_windows, N)`` push windows whose signs are independent fair coins.

    Each window's sign is drawn first, on the seed's first child; the windows pushed up are
    generator (i) at ``+delta`` on the second child, those pushed down at ``-delta`` on the third
    (:func:`~gcpsig.controls.runners.level_locus_verification.trial_sums_for`), each placed at its
    own window. Returns the trial sums and the signs.
    """
    sign_seq, up_seq, down_seq = seed_seq.spawn(3)
    signs = np.where(np.random.default_rng(sign_seq).integers(0, 2, n_windows) == 1, 1, -1)
    signs = signs.astype(np.int8)
    out = np.empty((T_SECONDS, n_windows, N_EGGS), dtype=np.float32)
    for sign, child in ((1, up_seq), (-1, down_seq)):
        where = signs == sign
        if where.any():
            out[:, where, :] = directional.trial_sums_for(
                "push", n_windows=int(where.sum()), seed_seq=child, delta=sign * delta
            )
    return out, signs


def central_event_trial_sums(
    cell: Cell, *, n_windows: int, seed_seq: np.random.SeedSequence
) -> tuple[F32, int | None]:
    """Draw a central cell's event windows; return them and, for the random-sign cell, how many rose.

    A lag-plan cell is drawn by its source plan's own generator
    (:func:`~gcpsig.controls.runners.lag_structure_verification.event_trial_sums`).
    """
    if cell.label == RANDOM_SIGN_LABEL:
        sums, signs = random_sign_push_trial_sums(
            delta=directional.delta_netvar_matched(), n_windows=n_windows, seed_seq=seed_seq
        )
        return sums, int((signs > 0).sum())
    return lag.event_trial_sums(lag_cell(cell.label), n_windows=n_windows, seed_seq=seed_seq), None


def period_signs(source: directional.Cell | persistence.Cell, n_events: int) -> list[int]:
    """Return each event's sign: half up and half down in event order for a sign-mixed cell."""
    if source.generator in _SIGNED_GENERATORS:
        return [int(s) for s in persistence._split_signs(n_events)]
    return [1] * n_events


def period_event_trial_sums(
    label: str, *, n_tiles: int, sign: int, seed_seq: np.random.SeedSequence
) -> F32:
    """Draw ``(T, n_tiles, N)``: an event schedule's tiles, each a window of the cell's generator.

    A sign-mixed cell's tiles all take the event's ``sign``: the mixed push is generator (i) at
    ``sign · δ``, and the blend generator (ii) shifted by ``sign · δ`` SD, the persistence plan's
    construction with the event's sign in place of the window's. Every other cell is its source
    plan's generator unchanged, and takes ``sign = 1``.

    Raises
    ------
    ValueError
        If ``sign`` is not ±1, or is −1 for a cell that has no sign.
    """
    if sign not in (1, -1):
        raise ValueError(f"an event's sign is +1 or -1; got {sign!r}")
    cell = lag_cell(label)
    source = lag.source_cell(cell)
    if source.generator == "mixed_push":
        return directional.trial_sums_for(
            "push", n_windows=n_tiles, seed_seq=seed_seq, delta=sign * source.delta
        )
    if source.generator == "coherence_plus_mixed_push":
        sums = _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=source.rho,
            n_paths=n_tiles,
            T_seconds=T_SECONDS,
            n_eggs_per_window=N_EGGS,
            seed_seq=seed_seq,
        )
        # Generator (ii) emits X = 100 + √50·z unclipped, so adding δ·√50 shifts each z by δ.
        offset = np.float32(sign * source.delta * np.sqrt(TRIAL_THEORETICAL_VARIANCE))
        shifted: F32 = (sums + offset).astype(np.float32)
        return shifted
    if sign != 1:
        raise ValueError(f"{label} has no sign; its events take +1")
    return lag.event_trial_sums(cell, n_windows=n_tiles, seed_seq=seed_seq)


def tile_features(trial_sums: F32) -> F64:
    """Return the §5.1 feature of each window of ``(T, n, N)`` trial sums, a chunk at a time.

    The period reading's bridge (:func:`gcpsig.controls.runners.period_reading.window_features`),
    which bounds a long schedule's memory; the features are the central arm's.
    """
    return period_reading.window_features(np.ascontiguousarray(trial_sums.transpose(1, 0, 2)))


def period_block_sums(
    label: str, tile_counts: Sequence[int], seed_seq: np.random.SeedSequence
) -> pr.BlockSums:
    """Draw every block of a period replicate and return production's sums at c = 1.

    Block ``b`` holds event ``b``'s schedule of ``tile_counts[b]`` tiles and five shadow schedules
    of as many, each on its own child of the event's child of ``seed_seq``, the event's first; each
    schedule's features are summed by :func:`gcpsig.supervised.period_rule.block_sums`.

    Raises
    ------
    ValueError
        If there is no event, or an event has no tile.
    """
    if not tile_counts or min(tile_counts) < 1:
        raise ValueError(f"every event needs a tile; got {list(tile_counts)[:5]}...")
    source = lag.source_cell(lag_cell(label))
    signs = period_signs(source, len(tile_counts))
    groups = pr.feature_groups(PERIOD_DEPTH)
    parts: list[pr.BlockSums] = []
    for n_tiles, sign, event_seq in zip(
        tile_counts, signs, seed_seq.spawn(len(tile_counts)), strict=True
    ):
        own, *shadows = event_seq.spawn(pr.SCHEDULES_PER_BLOCK)
        rows = [
            tile_features(period_event_trial_sums(label, n_tiles=n_tiles, sign=sign, seed_seq=own))
        ]
        rows.extend(
            tile_features(directional.baseline_trial_sums(n_windows=n_tiles, seed_seq=child))
            for child in shadows
        )
        parts.append(pr.block_sums([np.stack(rows)], groups))
    return pr.BlockSums(
        sums=np.concatenate([p.sums for p in parts]),
        squares=np.concatenate([p.squares for p in parts]),
        n_tiles=np.concatenate([p.n_tiles for p in parts]),
    )


def period_test_b(blocks: pr.BlockSums, *, seed: int) -> TestBResult:
    """Return Test B on one row a schedule at c = 0.5 and τ_s = 3, its permutations on ``seed``.

    :func:`gcpsig.supervised.phase3.period.period_locus_result`'s call, with the run's own seed for
    the permutations, which nothing read here depends on (tested equal to it on every quantity the
    record reads).
    """
    means = blocks.schedule_means()
    return run_test_b_on_features(
        means[:, 0, :],
        means[:, 1:, :].reshape(-1, means.shape[2]),
        depth=PERIOD_DEPTH,
        T_seconds=pr.TILE_SECONDS,
        c_phi=LEVEL_LOCUS_C,
        B=B_SHARES,
        seed=seed,
        exploratory_reason=EXPLORATORY_REASON,
        tau=SUBPATH_TAU_HEADLINE,
    )


# ---------------------------------------------------------------------------
# A replicate
# ---------------------------------------------------------------------------

#: The keys every record carries, and the central arm's beside them.
COMMON_KEYS: Final[frozenset[str]] = frozenset(
    {
        "arm",
        "cell",
        "replicate",
        "entropy",
        "n_event",
        "n_baseline",
        "level_share",
        "locus",
        "directional_region",
        "retired_region",
        # lag_structure_verification.lag_fields:
        "reading",
        "lag_excess",
        "lag_se",
        "lag12_corr",
        "lag_decay_ratio",
        "contrast",
        "contrast_se",
        "total",
        "persistence_share",
        "odd_share",
        "correlation_region",
        "level_share_region",
    }
)
CENTRAL_KEYS: Final[frozenset[str]] = COMMON_KEYS | {"n_up", "test_a_p"}
PERIOD_KEYS: Final[frozenset[str]] = COMMON_KEYS | {"n_tiles"}


def _entropy(seq: np.random.SeedSequence) -> list[int]:
    raw = seq.entropy
    return [int(e) for e in raw] if isinstance(raw, Sequence) else [int(raw or 0)]


def reading_fields(res: TestBResult) -> dict[str, Any]:
    """Return what a record reads off its Test B: §7.6's reading, its inputs, and the lag reading.

    The lag reading and the regions are the lag verification's own fields
    (:func:`~gcpsig.controls.runners.lag_structure_verification.lag_fields`); beside them the
    adopted locus, the directional region, the five level shares at c = 0.5 and the 2026-08-24
    region with its cuts frozen
    (:func:`~gcpsig.controls.runners.level_locus_verification.retired_region_2026_08_24`).
    """
    shares = res.level_share
    return {
        "level_share": [shares[n] for n in range(1, LEVEL_LOCUS_DEPTH + 1)],
        "locus": classify_level_locus(res).value,
        "directional_region": in_directional_region(res),
        "retired_region": directional.retired_region_2026_08_24(shares, res.total_mmd_squared),
        **lag.lag_fields(res),
    }


def _test_b(ev: F64, bl: F64, seed: int) -> TestBResult:
    return run_test_b_on_features(
        ev,
        bl,
        depth=LEVEL_LOCUS_DEPTH,
        T_seconds=T_SECONDS,
        c_phi=LEVEL_LOCUS_C,
        B=B_SHARES,
        seed=seed,
        exploratory_reason=EXPLORATORY_REASON,
        tau=SUBPATH_TAU_HEADLINE,
    )


def measure_central(
    cell: Cell, replicate: int, *, n_event: int = N_EVENT, n_baseline: int = N_BASELINE
) -> dict[str, Any]:
    """Draw one central replicate; return its §7.6 and §7.8-C2 readings and Test A's p at every c.

    The replicate's children, in order: the event windows, the baselines, Test B's permutations,
    and Test A's level permutation at B = 10,000. ``n_event`` and ``n_baseline`` are the run's
    unless a test sets them; the record names them.

    Raises
    ------
    ValueError
        If the cell is not a central cell.
    """
    if cell.arm != "central":
        raise ValueError(f"{cell.key} is not a central cell")
    seq = replicate_seed_sequence(cell, replicate)
    event_seq, baseline_seq, test_seq = seq.spawn(3)
    sums, n_up = central_event_trial_sums(cell, n_windows=n_event, seed_seq=event_seq)
    ev = directional.window_features(sums)
    bl = directional.window_features(
        directional.baseline_trial_sums(n_windows=n_baseline, seed_seq=baseline_seq)
    )
    res = _test_b(ev, bl, _seed_of(test_seq))
    level = directional.level_permutation(ev, bl, seq)
    return {
        "arm": cell.arm,
        "cell": cell.label,
        "replicate": replicate,
        "entropy": _entropy(seq),
        "n_event": int(n_event),
        "n_baseline": int(n_baseline),
        "n_up": n_up,
        "test_a_p": [float(level.p_value_at_c(c)) for c in TEST_A_C_GRID],
        **reading_fields(res),
    }


def measure_period(cell: Cell, replicate: int, tile_counts: Sequence[int]) -> dict[str, Any]:
    """Draw one period replicate on the calendar's tile counts; return its readings.

    The replicate's children, in order: the blocks' draws (:func:`period_block_sums`) and Test B's
    permutations (:func:`period_test_b`).

    Raises
    ------
    ValueError
        If the cell is not a period cell, or an event has no tile.
    """
    if cell.arm != "period":
        raise ValueError(f"{cell.key} is not a period cell")
    seq = replicate_seed_sequence(cell, replicate)
    draws_seq, test_seq = seq.spawn(2)
    blocks = period_block_sums(cell.label, tile_counts, draws_seq)
    res = period_test_b(blocks, seed=_seed_of(test_seq))
    n_blocks = len(tile_counts)
    return {
        "arm": cell.arm,
        "cell": cell.label,
        "replicate": replicate,
        "entropy": _entropy(seq),
        "n_event": n_blocks,
        "n_baseline": pr.N_SHADOWS * n_blocks,
        "n_tiles": int(sum(tile_counts)),
        **reading_fields(res),
    }


def run_task(task: int, tile_counts: Sequence[int]) -> dict[str, Any]:
    """Run task ``task``: its cell's arm's replicate, the period arm on ``tile_counts``."""
    cell, replicate = task_of(task)
    if cell.arm == "central":
        return measure_central(cell, replicate)
    return measure_period(cell, replicate, tile_counts)


# ---------------------------------------------------------------------------
# The audit of a record
# ---------------------------------------------------------------------------


def record_failures(record: object, cell: Cell, replicate: int) -> list[str]:
    """Return each way ``record`` is not cell ``cell``'s replicate ``replicate``; empty if none."""
    where = f"{cell.key} replicate {replicate}"
    if not isinstance(record, Mapping):
        return [f"{where}: not an object"]
    keys = CENTRAL_KEYS if cell.arm == "central" else PERIOD_KEYS
    if set(record) != keys:
        return [f"{where}: keys {sorted(set(record) ^ keys)} differ from a {cell.arm} record's"]
    failures = []
    if (record["arm"], record["cell"], record["replicate"]) != (cell.arm, cell.label, replicate):
        failures.append(f"{where}: it is {record['arm']}:{record['cell']} {record['replicate']}")
    if record["entropy"] != [SEED, ARM_CODE[cell.arm], label_word(cell.label), replicate]:
        failures.append(f"{where}: its seed {record['entropy']!r} is not this replicate's")
    if record["reading"] not in {r.value for r in LagStructure}:
        failures.append(f"{where}: {record['reading']!r} is not a lag reading")
    if record["locus"] not in {r.value for r in LevelLocus}:
        failures.append(f"{where}: {record['locus']!r} is not a §7.6 locus")
    if record["retired_region"] not in {"correlation", "directional", "neither"}:
        failures.append(f"{where}: {record['retired_region']!r} is not a 2026-08-24 region")
    if cell.arm == "central":
        ps = record["test_a_p"]
        if not (
            isinstance(ps, list)
            and len(ps) == len(TEST_A_C_GRID)
            and all(isinstance(p, float) and 0.0 < p <= 1.0 for p in ps)
        ):
            failures.append(f"{where}: test_a_p is not {len(TEST_A_C_GRID)} p-values")
    return failures


# ---------------------------------------------------------------------------
# The reading rule
# ---------------------------------------------------------------------------


def clopper_pearson(k: int, n: int, confidence: float = CONFIDENCE) -> tuple[float, float] | None:
    """Return the two-sided Clopper–Pearson interval of ``k`` in ``n``; ``None`` when ``n`` is 0.

    Raises
    ------
    ValueError
        If not ``0 <= k <= n``.
    """
    if not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n; got {k} of {n}")
    if n == 0:
        return None
    tail = (1.0 - confidence) / 2.0
    low = 0.0 if k == 0 else float(beta.ppf(tail, k, n - k + 1))
    high = 1.0 if k == n else float(beta.ppf(1.0 - tail, k + 1, n - k))
    return low, high


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": k / n if n else None, "interval": clopper_pearson(k, n)}


def removed_by_the_conjunct(record: Mapping[str, Any]) -> bool:
    """Return whether §7.6's persistence conjunct removes the replicate from the correlation locus.

    The 2026-08-24 correlation region holds (its cuts frozen, as the registry's statement reads
    it) and the persistence share is at least 0.5 (amendment 2026-10-01, third entry, C1).
    """
    return bool(
        record["retired_region"] == "correlation"
        and record["persistence_share"] >= PERSISTENCE_SHARE_MAX
    )


def _directional(record: Mapping[str, Any]) -> bool:
    return bool(record["locus"] == LevelLocus.DIRECTIONAL.value)


def conditional_rates(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return a central cell's directional rate: over its live replicates, and where Test A rejects.

    The unconditional rate is the one 1008810[] recorded (live: a positive total). The conditional
    rate counts, at each c of :data:`TEST_A_C_GRID` and each α of :data:`REJECTION_ALPHAS`, the
    replicates whose Test-A p is below α, and those of them §7.6 reads directional. ``headline`` is
    the one at :data:`HEADLINE_TEST_A_C` and :data:`ALPHA`.
    """
    live = [r for r in records if r["total"] > 0.0]
    by_c = []
    for i, c in enumerate(TEST_A_C_GRID):
        for alpha in REJECTION_ALPHAS:
            rejected = [r for r in records if r["test_a_p"][i] < alpha]
            entry = {
                "c": c,
                "alpha": alpha,
                **_rate(sum(map(_directional, rejected)), len(rejected)),
            }
            by_c.append(entry)
    headline = next(e for e in by_c if e["c"] == HEADLINE_TEST_A_C and e["alpha"] == ALPHA)
    return {
        "n": len(records),
        "n_live": len(live),
        "directional_live": _rate(sum(map(_directional, live)), len(live)),
        "by_c": by_c,
        "headline": headline,
    }


def removed_population(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return a cell's replicates the conjunct removes, and the lag reading among them."""
    removed = [r for r in records if removed_by_the_conjunct(r)]
    readings = {k.value: sum(1 for r in removed if r["reading"] == k.value) for k in LagStructure}
    # Where the live level-share predicate (the adopted tie-break's) and the frozen 2026-08-24
    # region disagree: zero while the cuts are 0.25 / 0.15, as they are at this commit.
    disagree = sum(
        1 for r in records if r["level_share_region"] != (r["retired_region"] == "correlation")
    )
    return {
        "n": len(records),
        "n_persistent": sum(1 for r in records if r["persistence_share"] >= PERSISTENCE_SHARE_MAX),
        "n_removed": len(removed),
        "reading_when_removed": readings,
        "region_predicates_disagree": disagree,
    }


def _quantiles(values: Sequence[float]) -> dict[str, float] | None:
    if not values:
        return None
    arr = np.asarray(values, dtype=np.float64)
    return {q: float(np.quantile(arr, float(q))) for q in ("0", "0.05", "0.5", "0.95", "1")}


def _check_complete(records_by_key: Mapping[str, Sequence[Mapping[str, Any]]]) -> None:
    plan = measurement_plan()
    keys = {cell.key for cell in plan}
    extra, missing = sorted(set(records_by_key) - keys), sorted(keys - set(records_by_key))
    if extra or missing:
        raise ValueError(f"records for cells {extra} not planned; none for {missing}")
    failures: list[str] = []
    for cell in plan:
        records = list(records_by_key[cell.key])
        indices = [r.get("replicate") if isinstance(r, Mapping) else None for r in records]
        if indices != list(range(N_SIM)):
            failures.append(f"{cell.key}: its replicates are not exactly 0 to {N_SIM - 1} in order")
            continue
        for replicate, record in enumerate(records):
            failures.extend(record_failures(record, cell, replicate))
    if failures:
        raise ValueError("the records do not compose: " + "; ".join(failures[:10]))


#: The summary's note: what it is, and what it is not.
SUMMARY_NOTE: Final[str] = (
    "A dated synthetic measurement, fixed before any replicate (docs/preregistration_design_notes.md "
    "2026-12-05, second entry). Every rate is reported and none gates: a rate outside what §7.6 or "
    "§7.8-C2 says is a disclosure for the owner, not a re-cut."
)


@dataclass(frozen=True)
class FollowupSummary:
    """The follow-up measurement's summary, written under :data:`MEASUREMENT_ID`, never a control's."""

    #: :data:`MEASUREMENT_ID`.
    measurement_id: str
    #: :data:`SEED`, recorded with the result.
    seed: int
    #: :data:`N_SIM`.
    n_sim: int
    #: By conditional cell: the directional rate over its live replicates and where Test A rejects
    #: (:func:`conditional_rates`).
    conditional_specificity: dict[str, Any]
    #: The random-sign cell's rates, with its odd-share and rising-window quantiles.
    random_sign_push: dict[str, Any]
    #: By push-like cell, the conjunct's removed population and its lag reading, and pooled.
    removed_population: dict[str, Any]
    #: By lag cell, the period rule's lag reading and locus, and the 1009207[] criteria read on them.
    period_lag_reading: dict[str, Any]
    #: By arm, what its tasks cost (the driver's, from each record's provenance).
    cost: dict[str, Any]
    note: str = SUMMARY_NOTE


def summarise(
    records_by_key: Mapping[str, Sequence[Mapping[str, Any]]], *, cost: dict[str, Any]
) -> FollowupSummary:
    """Read the four measurements off every record, by the rule fixed before any replicate.

    ``records_by_key`` maps each cell's :attr:`Cell.key` to its records in replicate order;
    ``cost`` is recorded beside them.

    Raises
    ------
    ValueError
        If a planned cell is missing, an unplanned one is present, a cell's replicates are not
        exactly ``0 .. N_SIM − 1`` in order, or a record fails :func:`record_failures`.
    """
    _check_complete(records_by_key)
    plan = measurement_plan()

    def of(cell: Cell) -> list[Mapping[str, Any]]:
        return list(records_by_key[cell.key])

    conditional = {
        c.label: conditional_rates(of(c))
        for c in plan
        if "conditional_specificity" in c.measurements
    }
    (random_cell,) = [c for c in plan if "random_sign_push" in c.measurements]
    random_records = of(random_cell)
    random_live = [r for r in random_records if r["total"] > 0.0]
    random_sign = {
        **conditional_rates(random_records),
        "odd_share_quantiles": _quantiles([r["odd_share"] for r in random_live]),
        "n_up_quantiles": _quantiles([float(r["n_up"]) for r in random_records]),
    }
    removed_cells = {
        c.label: removed_population(of(c)) for c in plan if "removed_population" in c.measurements
    }
    n_removed = sum(v["n_removed"] for v in removed_cells.values())
    pooled = {
        k.value: _rate(
            sum(v["reading_when_removed"][k.value] for v in removed_cells.values()), n_removed
        )
        for k in LagStructure
    }
    period_cells = [c for c in plan if "period_lag_reading" in c.measurements]
    period_records = {c.label: of(c) for c in period_cells}
    period = {
        c.label: {
            **lag.summarise_cell(lag_cell(c.label), period_records[c.label]),
            "removed": removed_population(period_records[c.label]),
            "locus": {
                k.value: sum(1 for r in period_records[c.label] if r["locus"] == k.value)
                for k in LevelLocus
            },
        }
        for c in period_cells
    }
    criteria = lag.evaluate(period_records)
    return FollowupSummary(
        measurement_id=MEASUREMENT_ID,
        seed=SEED,
        n_sim=N_SIM,
        conditional_specificity=conditional,
        random_sign_push=random_sign,
        removed_population={"cells": removed_cells, "pooled_when_removed": pooled},
        period_lag_reading={
            "cells": period,
            # The 1009207[] criteria read on the period arm: reported, gating nothing.
            "criteria_as_1009207_read_them": {
                "would_pass": criteria.passed,
                "failures": list(criteria.failures),
            },
        },
        cost=cost,
    )


def plan_echo(
    tile_counts: Sequence[int], *, calendar_sha256: str, left: Mapping[str, str]
) -> dict[str, Any]:
    """Return the construction a plan fixes: the run's constants, its cells and the calendar's tiles."""
    return {
        "measurement_id": MEASUREMENT_ID,
        "seed": SEED,
        "n_sim": N_SIM,
        "n_tasks": n_tasks(),
        "n_event": N_EVENT,
        "n_baseline": N_BASELINE,
        "n_eggs": N_EGGS,
        "T_seconds": T_SECONDS,
        "depth": LEVEL_LOCUS_DEPTH,
        "sub_window_tau": SUBPATH_TAU_HEADLINE,
        "c_locus": LEVEL_LOCUS_C,
        "B_shares": B_SHARES,
        "test_a_c_grid": list(TEST_A_C_GRID),
        "headline_test_a_c": HEADLINE_TEST_A_C,
        "rejection_alphas": list(REJECTION_ALPHAS),
        "cells": [
            {"arm": c.arm, "label": c.label, "measurements": list(c.measurements)}
            for c in measurement_plan()
        ],
        "tile_counts": [int(n) for n in tile_counts],
        "calendar_sha256": calendar_sha256,
        "left": dict(left),
    }


__all__ = [
    "ALPHA",
    "ARM_CODE",
    "CENTRAL_CARRYING_ALPHA",
    "HEADLINE_TEST_A_C",
    "MEASUREMENT_ID",
    "N_SIM",
    "SEED",
    "SUMMARY_FILE",
    "TEST_A_C_GRID",
    "Cell",
    "FollowupSummary",
    "clopper_pearson",
    "conditional_rates",
    "measure_central",
    "measure_period",
    "measurement_plan",
    "period_block_sums",
    "period_event_trial_sums",
    "period_test_b",
    "plan_echo",
    "random_sign_push_trial_sums",
    "removed_by_the_conjunct",
    "removed_population",
    "replicate_seed_sequence",
    "run_task",
    "summarise",
    "task_index",
    "task_of",
]
