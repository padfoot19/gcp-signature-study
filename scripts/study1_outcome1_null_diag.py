r"""The period rule's null excess in the joint Outcome-1 run, diagnosed by four arms (tier B; a measurement).

**Why.** The joint Outcome-1 run's 400 pass (``scripts/study1_outcome1_joint.py``; Vanda 1727944,
composed by 1738399, seed 2026120741) read the period rule's Test A at 37 of 400 at 0.05 in its
null cell (0.0925, Wilson 95% [0.068, 0.125]), its p's not uniform. That cell was the first time
the rule was read with shadows that events share and with events that overlap. The hypothesis,
from the estimator's form and untested: ``study1_period_rule.block_statistics`` removes each tile's
own squared norm once, which is right only when every tile is distinct, so sharing biases the
observed statistic up against its permutation null. The owner chose this diagnosis on 2026-12-11.
Its design, fixed before any replicate, is ``docs/drafts/outcome1_null_period_diagnosis.md``
(Part 2, tier B); this driver implements it and nothing else.

**What a replicate reads.** Replicate r of the joint run: the same plan (its digest
:data:`JOINT_PLAN_DIGEST`), the same archive, the null cell only, the period rule's events only
(``Geometry.period_events``), Test A and Test B only. Every arm reads its statistic on the
permutation draws the joint run used, ``int_seed(5, ci, 1)`` with ``ci`` the null cell's index, as
``study1_parity_tree.run_set`` derives it from the source's ``seq``: the arms are paired by archive
and by permutation.

**The arms.** Events are read in X, shadows in Y; A is the replicate's archive (``JointSource``,
the null plant), F is fresh:

- ``AA``: both kinds of sharing, the joint run as it ran;
- ``AF``: the events' overlap only;
- ``FA``: the shadows' sharing only;
- ``FF``: no second shared between schedules.

**Fresh.** Schedule (kind, e, j) is read from an archive of its own (:class:`KeyedArchive`): the
joint run's generator, each 300-s block's network z and egg noise drawn by its key, the eggs
derived by ``egg_trial_sums`` under the null plant, keyed ``[SEED, tag, replicate, kind, e, j,
block]`` from this diagnosis's seed under tags of its own, so independent of every key the joint
run used. Each block is read at its true place in the archive, with its margins, so a fresh read
has the archive's law and keeps what its schedule shares with itself (adjacent blocks' margins),
and shares no second with any other schedule. The tree's own fresh draws (``TreeSource``,
``period.null_seconds``) are not used: they draw the binomial null, not this archive's Gaussian.

**The reading rule, fixed before any replicate** (the design note's Part 2):

- *D, read first; a run failing one is reported as failed, not read.* D1: arm AA reproduces the
  stored record of every replicate (``row.cells.null.period``): the p's (:data:`P_PARTS`) and
  ``test_b_p`` exactly, on every replicate; the statistic by part to a relative :data:`D1_RTOL`
  where both records were written on Vanda's IN nodes, and reported, not gated, elsewhere
  (:data:`D1_RULE`, the owner's decision of 2026-12-11, after the pilot and before any of the 400
  was read). D2: every replicate's record holds all four arms, each with its p's, ``test_b_p``,
  the pair, the statistics and the permutation summary.
- *R, per arm.* R1: the rejection share at 0.05 and at 0.01 of Test A's whole, its pair reading
  (``parity.pair`` of even and odd) and Test B, each with its 95% Wilson interval; the KS distance
  of the whole's p's from uniform, with its p, and their mean. R2: the paired differences
  r_AA − r_AF, r_AA − r_FA, r_AF − r_FF and r_FA − r_FF of the whole at 0.05, each with a paired
  bootstrap 95% interval over replicates (:data:`BOOTSTRAP` resamples). R3: each arm's whole
  statistic's standardised excess over its own permutation null, (observed − mean of the B
  permuted) / their SD, as its mean over replicates with a bootstrap interval.
- *S, the statements* (the whole at 0.05): S1, "Shared shadows add to the excess" only if
  r_AA − r_AF's interval lies above 0; S2, "Overlapping events add to the excess" only if
  r_AA − r_FA's does; else "Not resolved". S3, "With no seconds shared between schedules the rule
  holds its level" only if r_FF's Wilson interval contains 0.05, "An excess remains with nothing
  shared, so sharing does not explain it all" if it lies above 0.05. Nothing else is stated.

It is a dated measurement: it moves no cut, floor, rule, construction or protocol text.

**Choices the note leaves to the build, stated.** A rejection at a level is p < level, as the
joint run's compose reads its R7 (at B = 10,000 no permutation p equals 0.05 or 0.01, nor does a
pair). R3's SD is the B draws' sample SD (``ddof=1``). One bootstrap draw of replicate indices
serves R2's four differences and R3's four means. S3 states nothing when r_FF's interval lies
wholly below 0.05: the note fixes no wording for it.

**The read-once arm** (``--arms read_once``; the design note's Part 6, fixed 2026-12-12 before any
of its replicates). The harness above predates §5.3's read-once rule (amendment 2026-12-09, seventh
entry). This run writes two arms a replicate: ``AA``, as above, and ``AA_RO``, arm AA with
production's rule applied to the period rule's positions before the statistic. The rule is
production's own call, :func:`gcpsig.supervised.period_rule.read_once`, made as its calendar
caller (``period_floors.read_once_positions``) makes it: on the plan's period schedules, each
event's tiles by ``schedule_tile_starts`` and each shadow moved by its plan week (``moved``), every
position whose tiles lie in the main set (``positions_in_span``), on the schedules alone
(:func:`read_once_pass`). ``AA_RO`` sums the same tile features as ``AA`` over each block's kept
positions only (:func:`schedule_stats_read_once`), weighs a block by its kept tiles
(:func:`kept_plan`), and leaves out a block the pass empties; its permutations are drawn on the
blocks it keeps, under ``AA``'s seed. D1 and D2 are as above, D2 over the two arms. D3: the pass's
counts on the plan are the note's (:data:`D3_EXPECTED`), and every record names the pass's counts and
kept masks (:func:`check_d3`). Read: R1 for both arms, the paired difference r_AA − r_AA_RO
with its bootstrap (:data:`_TAG_BOOT_RO`), R3 for both, the counts, and S4: "With the read-once rule
the period rule holds its level" only if r_AA_RO's Wilson interval (whole, 0.05) contains 0.05, "An
excess remains under read-once" if it lies above 0.05. Nothing else is stated.

**The planted cells under read-once** (``--arms planted_read_once``; the design note's Part 7, fixed
2026-12-12 before any of its replicates). A power reading: arms ``AA`` and ``AA_RO`` as above in
each of the joint run's four planted cells (:data:`PLANTED_CELLS`), their archives the joint run's
own (``JointSource`` with ``joint.plants``), the shadows read once a replicate for every cell, each
cell's permutations under its own ``int_seed(5, ci, 1)`` (:func:`run_planted_arms`). At compose the
read-once period fields (:data:`REPLACED_FIELDS`) replace the stored ones in each planted cell of
the joint run's records, everything else kept, and ``joint.classify_cells`` reads the tree's
verdict and Outcome 1 (:func:`recombine`); a field the stored record lacks is filled twice, failing
and passing (:data:`FILLS`), and a replicate whose two readings differ is short. P1: arm AA
reproduces the stored period reading of every planted cell by D1's host rule. P2: the
recombination is exact, fed the stored fields and fed arm AA's, and the stored classification's
counts are the joint run's composed result (:data:`JOINT_RESULT_SHA256`). P3: the pass is D3's, its
kept masks :data:`P3_KEPT_SHA256`. P4: every record holds every planted cell's both arms. Read
(:func:`read_planted`): the period rule's rejection shares, the tree's verdict share, R2 and
Outcome 1, each without and with read-once, and their paired differences with the bootstrap
:data:`_TAG_BOOT_PLANTED`. It states nothing and decides nothing.

Seed 2026121141, fixed here before any replicate (amendment 2026-10-08), spread by
``SeedSequence([SEED, tag, …])``: :data:`_TAG_FRESH_Z` and :data:`_TAG_FRESH_EPS` key the fresh
archives, :data:`_TAG_BOOT` the bootstrap, :data:`_TAG_BOOT_RO` the read-once run's,
:data:`_TAG_BOOT_PLANTED` the planted run's.

Usage::

    count --plan plan.json
    packs --plan plan.json --records DIR --packs N [--first K]
    task --plan plan.json --joint-records DIR --index r --out DIR
        [--arms read_once|planted_read_once]
    compose --plan plan.json --joint-records DIR --records DIR --out result.json [--first K]
        [--arms read_once|planted_read_once] [--joint-result result.json]

References
----------
- ``docs/drafts/outcome1_null_period_diagnosis.md`` (the design: arms, fresh reads, D, R, S, seed;
  Part 6, the read-once arm, D3 and S4; Part 7, the planted cells under read-once, P1-P4).
- ``docs/pre_registration.md`` §5.3, item 2 ("A tile is read once"; amendment 2026-12-09, seventh
  entry) and ``docs/phase3_diagnostics.md`` 2026-12-09 (second and third entries: the pass's counts
  on the pinned registry and on the pinned calendar).
- ``docs/phase6_diagnostics.md`` 2026-12-12 (the 400 pass read: D1 and D2 hold; S1, S2 and S3 as
  fixed; the harness predates §5.3's read-once rule) and 2026-12-12, third entry (the read-once
  arm's 400 pass read: D1-D3 hold; S4 as fixed, AA_RO 0.0675 at 0.05), and 2026-12-13 (the
  planted cells under read-once, the 400 pass read: P1-P4 hold, 0 short; the period rule's share
  falls in every cell, and Outcome 1 at the spread cells only).
- ``docs/drafts/outcome1_joint_reach_design.md`` Part 1.3 (the sharing the joint run's null cell
  read) and ``scripts/study1_outcome1_joint.py`` (the archive, the source, the plan, the records).
- ``scripts/study1_parity_tree.py`` ``run_set`` (how the period rule is read) and
  ``scripts/study1_period_rule.py`` ``block_statistics`` (the estimator the hypothesis names).
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
  *JASA* 22, 209–212 (R1's intervals, via ``wilson_ci``).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_outcome1_joint as joint
import study1_outcome1_joint_probe as probe
import study1_parity_rule as parity
import study1_parity_tree as ptree
import study1_period_rule as period
import study1_period_tree as stage2
import study1_tree_power as tree

from gcpsig.config import MAIN_SET
from gcpsig.controls.phase4_control_run import MAIN_SET_START
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import (
    cost_of,
    run_provenance,
    source_state,
    start_state,
    unmoved,
)
from gcpsig.controls.runners.event_set_calibration import _c_weights, wilson_ci
from gcpsig.supervised import period_rule as pr

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
Mask = npt.NDArray[np.bool_]
Row = Mapping[str, Any]

#: Fixed here before any replicate, and recorded in every record and the result.
SEED: Final[int] = 2026121141
#: The joint run's plan, as its records name it (``joint.digest``): every record of its 400 pass.
JOINT_PLAN_DIGEST: Final[str] = "f3c6c023da34910d95e6d12bb1a32b3502fe5d6317d83a3fc9bc51ccb72c65fc"
#: (arm, where its events are read, where its shadows are read): A the archive, F fresh.
ARMS: Final[tuple[tuple[str, str, str], ...]] = (
    ("AA", "A", "A"),
    ("AF", "A", "F"),
    ("FA", "F", "A"),
    ("FF", "F", "F"),
)
ARM_NAMES: Final[tuple[str, ...]] = tuple(a[0] for a in ARMS)
#: The period rule's Test-A p's a record holds, as ``parity.read_parity`` names them.
P_PARTS: Final[tuple[str, ...]] = ("whole", "even", "odd", "maxt")
#: The statistic's parts, as ``parity.read_parity`` names them.
STAT_PARTS: Final[tuple[str, ...]] = ptree.PARTS
#: D1's tolerance on the statistic, relative to the larger of the two, where it is gated.
D1_RTOL: Final[float] = 1e-12
#: The hosts D1's statistic is gated between: Vanda's IN nodes, the whole host name. The pilot
#: (Vanda 1738649, 1738775, 1738783 and 1738982, 2026-12-11) found the statistic byte-equal between
#: IN nodes and 3e-10 to 1.1e-8 off against records Atlas wrote, all in the even half, whose
#: coordinates carry a null mean so that its MMD² is a small difference of large kernel sums, and
#: the CPU orders the sum. A CN node is not shown to sum as an IN node does, so it is read as foreign.
STRICT_HOST: Final[re.Pattern[str]] = re.compile(r"IN-\d+")
#: D1 as the owner decided it on 2026-12-11, after the pilot and before any of the 400 was read.
D1_RULE: Final[str] = (
    "Arm AA against the joint run's stored record of every replicate. The p's (whole, even, odd, "
    "maxt) and test_b_p must equal it exactly on every replicate. Each part's statistic must be "
    f"within a relative {D1_RTOL:g} of it where the stored record and the diagnosis record were "
    "both written on Vanda IN nodes (each host matching ^IN-\\d+$); elsewhere the statistic is "
    "reported, not gated: each replicate's host pair and each part's relative and absolute offset. "
    "A statistic missing, or not a finite number, fails on any host. D1 holds when every "
    "replicate read meets both rules."
)
#: R1's levels.
LEVELS: Final[tuple[float, ...]] = (0.05, 0.01)
#: The level the differences and the statements read the whole at.
READ_LEVEL: Final[float] = 0.05
#: R2's paired differences: (first arm, second arm).
DIFFERENCES: Final[tuple[tuple[str, str], ...]] = (
    ("AA", "AF"),
    ("AA", "FA"),
    ("AF", "FF"),
    ("FA", "FF"),
)
BOOTSTRAP: Final[int] = 10_000
#: The statements fixed in the design note (Part 2, S).
NOT_RESOLVED: Final[str] = "Not resolved"
S1_RESOLVED: Final[str] = "Shared shadows add to the excess"
S2_RESOLVED: Final[str] = "Overlapping events add to the excess"
S3_HOLDS: Final[str] = "With no seconds shared between schedules the rule holds its level"
S3_EXCESS: Final[str] = "An excess remains with nothing shared, so sharing does not explain it all"
# Seed tags, under SEED (tier B's own: 21-23, clear of tier A's companion simulation).
_TAG_FRESH_Z: Final[int] = 21
_TAG_FRESH_EPS: Final[int] = 22
_TAG_BOOT: Final[int] = 23
#: The read-once run's bootstrap (the design note's Part 6): a tag of its own, clear of 21-23 and of
#: tier A's 41001-41005.
_TAG_BOOT_RO: Final[int] = 24
#: The read-once arm: arm AA with §5.3's read-once rule applied to the period rule's positions.
RO_ARM: Final[str] = "AA_RO"
#: The planted run's arm set (the design note's Part 7): arms AA and AA_RO in each planted cell.
PLANTED: Final[str] = "planted_read_once"
#: The arms a run writes, by its arm set: tier B's four (Part 2), the read-once run's two (Part 6),
#: and the planted run's two in each of its cells (Part 7).
ARM_SETS: Final[Mapping[str, tuple[str, ...]]] = {
    "four": ARM_NAMES,
    "read_once": ("AA", RO_ARM),
    PLANTED: ("AA", RO_ARM),
}
#: D3's counts of the read-once pass on the joint plan, fixed in the design note's Part 6 before the
#: pilot: the pinned calendar's (``docs/phase3_diagnostics.md`` 2026-12-09, third entry, §9.2's floors'
#: calendar: 464 blocks and 23,235 positions before the rule, 414 and 17,958 after, 50 left as
#: ``tiles_read_once``). The registry's 5,359 of 23,317 and 52 hold #66's and #81's 82 positions,
#: which the calendar does not.
D3_EXPECTED: Final[Mapping[str, int]] = {
    "blocks": 464,
    "positions": 23_235,
    "in_set": 23_235,
    "taken_out": 5_277,
    "kept": 17_958,
    "kept_blocks": 414,
    "emptied": 50,
}
#: S4's statements (the design note's Part 6), on r_AA_RO's Wilson interval at 0.05.
S4_HOLDS: Final[str] = "With the read-once rule the period rule holds its level"
S4_EXCESS: Final[str] = "An excess remains under read-once"
#: The joint run's planted cells, in its ``CELLS`` order.
PLANTED_CELLS: Final[tuple[str, ...]] = tuple(c for c in joint.CELL_NAMES if c != joint.NULL)
#: The planted run's bootstrap (Part 7): a tag of its own, clear of 21-24 and 41001-41005.
_TAG_BOOT_PLANTED: Final[int] = 25
#: P3: the kept masks' sha256 of Part 6's pass, as its 400 pass's result names it (Vanda 1743994,
#: composed 1743996, ``D.D3.pass.kept_sha256``).
P3_KEPT_SHA256: Final[str] = "cf81bb65a3e2180ff6922db6b7596bcb7fb2610831ca4ae162f21fbce06b39cd"
#: P2 (c): the joint run's composed result (Vanda 1738399), by its sha256.
JOINT_RESULT_SHA256: Final[str] = "2830bfa4b7e1f2fd3cb3109555e967fd799b92fed098ae6e3249f1457a0dc7cb"
#: The period fields the read-once reading replaces in a stored row (Part 7); the rest is kept.
REPLACED_FIELDS: Final[tuple[str, ...]] = ("p", "statistic", "groups", "test_b_p")
#: The two fills of a field the stored record lacks (Part 7), each Test D p (``None``: 1/(B + 1)),
#: the period gate's verdict and the period locus.
FILLS: Final[Mapping[str, Mapping[str, Any]]] = {
    "lower": {"p": 1.0, "gate": "triggered", "locus": "neither"},
    "upper": {"p": None, "gate": "survived", "locus": "correlation"},
}
#: The tree's shares the planted run reads, by the joint run's classified rows (Part 7).
TREE_SHARES: Final[tuple[str, ...]] = ("verdict", "R2", "R1")
#: A fresh read's kind, in its key.
KIND_EVENT: Final[int] = 0
KIND_SHADOW: Final[int] = 1


# ---------------------------------------------------------------------------
# Fresh reads
# ---------------------------------------------------------------------------


class KeyedArchive(joint.Archive):
    """The joint run's generator (``joint.Archive``) under keys of its own.

    Block b's null network z is drawn from ``SeedSequence([*z_key, b + KEY_LEAD])`` and its eggs'
    noise from ``SeedSequence([*eps_key, b + KEY_LEAD])``, by the very draws ``joint.Archive``
    makes. Under the joint run's keys (:meth:`of_joint_run`) it is that replicate's archive; under
    :meth:`fresh`'s it is an archive of one schedule's own.
    """

    def __init__(self, rep: int, z_key: Sequence[int], eps_key: Sequence[int]) -> None:
        super().__init__(rep)
        self.z_key = tuple(int(k) for k in z_key)
        self.eps_key = tuple(int(k) for k in eps_key)

    @classmethod
    def of_joint_run(cls, rep: int) -> KeyedArchive:
        """Return replicate ``rep``'s archive under the joint run's own keys."""
        return cls(rep, (joint.SEED, joint._TAG_Z, rep), (joint.SEED, joint._TAG_EPS, rep))

    @classmethod
    def fresh(cls, rep: int, kind: int, e: int, j: int) -> KeyedArchive:
        """Return the archive schedule (``kind``, ``e``, ``j``) of replicate ``rep`` is read from."""
        own = (rep, kind, e, j)
        return cls(rep, (SEED, _TAG_FRESH_Z, *own), (SEED, _TAG_FRESH_EPS, *own))

    def z0(self, first_block: int, n_blocks: int) -> F64:
        """Return the null network z of ``n_blocks`` blocks from ``first_block``, per second."""
        out = np.empty(n_blocks * joint.STRIDE)
        for i in range(n_blocks):
            seq = np.random.SeedSequence([*self.z_key, joint._key(first_block + i)])
            out[i * joint.STRIDE : (i + 1) * joint.STRIDE] = np.random.default_rng(
                seq
            ).standard_normal(joint.STRIDE)
        return out

    def eps(self, first_block: int, n_blocks: int) -> F64:
        """Return the eggs' noise ε of ``n_blocks`` blocks, ``(seconds, eggs)``."""
        out = np.empty((n_blocks * joint.STRIDE, joint.N_EGGS))
        for i in range(n_blocks):
            seq = np.random.SeedSequence([*self.eps_key, joint._key(first_block + i)])
            out[i * joint.STRIDE : (i + 1) * joint.STRIDE] = np.random.default_rng(
                seq
            ).standard_normal((joint.STRIDE, joint.N_EGGS))
        return out


class FreshSource:
    """The fresh reads of one replicate: each schedule from an archive of its own, at its places.

    ``e`` indexes the plan's schedules, as ``JointSource`` does. An event's block is read where
    ``JointSource.event`` reads it, a shadow's where ``JointSource.shadow`` does, each from
    :meth:`KeyedArchive.fresh` of its own (kind, e, j) under the null plant.
    """

    def __init__(self, geometry: joint.Geometry, rep: int) -> None:
        self.geometry, self.rep = geometry, rep
        self.null = joint.Plant([])
        self.max_miss = 0.0
        self.seconds_read = 0

    def _read(self, archive: KeyedArchive, first: int, n: int) -> F32:
        sums, miss = joint.egg_trial_sums(archive, self.null, first, n)
        self.max_miss = max(self.max_miss, miss)
        self.seconds_read += n
        return sums

    def event(self, e: int, k: int) -> F32:
        """Return event ``e``'s block ``k`` from the event's own archive."""
        first, n = self.geometry.blocks[e][k]
        return self._read(KeyedArchive.fresh(self.rep, KIND_EVENT, e, 0), first, n)

    def shadow(self, j: int, e: int, k: int) -> F32:
        """Return block ``k`` moved by the event's j-th shadow week, from that shadow's archive.

        Raises
        ------
        ValueError
            If the schedule has no shadows (the period rule does not read it).
        """
        weeks = self.geometry.shadow_weeks[e]
        if weeks is None:
            raise ValueError(f"schedule {e} has no shadows: the period rule does not read it")
        first, n = self.geometry.blocks[e][k]
        archive = KeyedArchive.fresh(self.rep, KIND_SHADOW, e, j)
        return self._read(archive, first + joint.WEEK * weeks[j], n)


# ---------------------------------------------------------------------------
# The read-once pass (the design note's Part 6)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class ReadOncePass:
    """Production's read-once pass on the joint plan's period schedules, and what it was read on."""

    #: Each period block's event, in the plan's order (``Geometry.period_events``).
    event_ids: tuple[int, ...]
    #: Each block's positions whose every tile lies in the main set (``positions_in_span``).
    in_set: tuple[Mask, ...]
    #: :func:`gcpsig.supervised.period_rule.read_once`'s answer, its ``kept`` in the plan's order.
    once: pr.ReadOnce

    @property
    def kept(self) -> tuple[Mask, ...]:
        """Each block's positions the pass keeps, in the plan's order."""
        return self.once.kept

    def counts(self) -> dict[str, int]:
        """Return the pass's counts: D3 gates those in :data:`D3_EXPECTED` and records the rest."""
        kept, taken = self.once.kept, self.once.taken_out
        return {
            "blocks": len(self.event_ids),
            "positions": sum(int(m.size) for m in self.in_set),
            "in_set": sum(int(m.sum()) for m in self.in_set),
            "taken_out": len(taken),
            "taken_out_for_an_event_tile": sum(1 for t in taken if t.event_tile),
            "taken_out_for_shadow_tiles_only": sum(1 for t in taken if not t.event_tile),
            "taken_out_read_first_by_two": sum(1 for t in taken if len(t.read_by) > 1),
            "taken_out_read_first_by_its_own_block": sum(
                1 for t in taken if t.read_by == (t.event,)
            ),
            "kept": sum(int(k.sum()) for k in kept),
            "kept_blocks": sum(1 for k in kept if k.any()),
            "emptied": sum(
                1 for k, s in zip(kept, self.in_set, strict=True) if s.any() and not k.any()
            ),
            "partial_overlap_pairs": len(self.once.overlaps),
            "partial_overlap_tile_pairs": sum(o.tile_pairs for o in self.once.overlaps),
            "partial_overlap_seconds": sum(o.seconds for o in self.once.overlaps),
        }

    def digest(self) -> str:
        """Return a sha256 of the kept masks, each with its event, in the plan's order."""
        h = hashlib.sha256()
        for event_id, mask in zip(self.event_ids, self.once.kept, strict=True):
            h.update(f"{event_id}:{mask.size}:".encode())
            h.update(np.packbits(np.asarray(mask, dtype=bool)).tobytes())
        return h.hexdigest()

    def record(self) -> dict[str, Any]:
        """Return the pass as a record states it: its counts, the masks' digest, the emptied blocks."""
        emptied = [
            e
            for e, k, s in zip(self.event_ids, self.once.kept, self.in_set, strict=True)
            if s.any() and not k.any()
        ]
        return {**self.counts(), "kept_sha256": self.digest(), "emptied_events": emptied}


def period_schedules(raw: Mapping[str, Any]) -> tuple[tuple[int, ...], list[list[tuple[Any, ...]]]]:
    """Return the period rule's events and each one's six schedules, as production builds them.

    For every schedule the period rule reads (``Geometry.period_events``), in the plan's order: the
    event's tile starts by production's ``schedule_tile_starts`` on its calendar windows (a
    calendar window's end exclusive, the registry's inclusive), then each of its five shadows,
    moved by the plan's week (``moved``), as ``period_floors.read_once_positions`` builds them.

    Raises
    ------
    ValueError
        If an event's tile starts are not where the plan's absolute geometry reads its tiles,
        block by block, or it has no shadow weeks there.
    """
    geometry = joint.read_geometry(raw)
    by_event: dict[int, list[Any]] = {}
    for window in joint.plan_calendar(raw):
        by_event.setdefault(window.event_id, []).append(window)
    one = timedelta(seconds=1)
    ids: list[int] = []
    schedules: list[list[tuple[Any, ...]]] = []
    for e in geometry.period_events:
        event_id = int(raw["schedules"][e]["event_id"])
        windows = sorted(by_event[event_id], key=lambda w: (w.start, w.end))
        starts = pr.schedule_tile_starts([(w.start, w.end - one) for w in windows])
        weeks = geometry.shadow_weeks[e]
        planned = [
            first + joint.MARGIN + joint.TILE * t
            for first, n in geometry.blocks[e]
            for t in range((n - 2 * joint.MARGIN) // joint.TILE)
        ]
        if (
            weeks is None
            or [round((s - MAIN_SET_START).total_seconds()) for s in starts] != planned
        ):
            raise ValueError(f"event {event_id}: its tiles are not where the plan reads them")
        ids.append(event_id)
        schedules.append([tuple(starts), *(pr.moved(starts, k) for k in weeks)])
    return tuple(ids), schedules


def read_once_pass(raw: Mapping[str, Any]) -> ReadOncePass:
    """Return production's read-once pass on the joint plan's period schedules (§5.3, item 2).

    :func:`gcpsig.supervised.period_rule.read_once` on :func:`period_schedules`, the positions read
    those whose every tile lies in the main set (``positions_in_span``), as its calendar caller
    ``period_floors.read_once_positions`` calls it: on the schedules alone, before any trial value.

    References
    ----------
    - Amendment 2026-12-09, seventh entry; ``docs/pre_registration.md`` §5.3, item 2.
    - ``docs/drafts/outcome1_null_period_diagnosis.md`` Part 6 (D3 and its counts).
    """
    ids, schedules = period_schedules(raw)
    first_day, last_day = MAIN_SET
    spans = tuple(pr.positions_in_span(s, first_day, last_day) for s in schedules)
    return ReadOncePass(ids, spans, pr.read_once(ids, schedules, spans))


def _block_masks(schedule: period.Schedule, kept: Mask) -> list[Mask]:
    """Return a schedule's kept mask split by its blocks, the blocks' tiles in order.

    Raises
    ------
    ValueError
        If the mask is not over the schedule's tiles.
    """
    mask = np.asarray(kept, dtype=bool)
    if mask.shape != (schedule.n_tiles,):
        raise ValueError(f"event {schedule.event_id}: a mask over its {schedule.n_tiles} tiles")
    edges = np.cumsum([0, *(b.tiles for b in schedule.blocks)])
    return [mask[a:b] for a, b in pairwise(edges)]


def kept_plan(pplan: stage2.Plan, kept: Sequence[Mask]) -> stage2.Plan:
    """Return ``pplan`` with each block holding the tiles the pass keeps of it.

    ``ptree.period_groups`` reads a schedule's tiles from its blocks (``n_tiles``), and weighs each
    block's tiles by that count to the rule's power; here it is the kept count, as production's
    ``block_sums`` counts the tiles it reads.
    """
    schedules = tuple(
        replace(
            s,
            blocks=tuple(
                replace(b, tiles=int(m.sum()))
                for b, m in zip(s.blocks, _block_masks(s, k), strict=True)
            ),
        )
        for s, k in zip(pplan.schedules, kept, strict=True)
    )
    return replace(pplan, schedules=schedules)


def schedule_stats_read_once(
    plan: stage2.Plan, draw: Callable[[int, int], F32], kept: Sequence[Mask]
) -> tuple[stage2.ScheduleStats, stage2.ScheduleStats]:
    """Return ``ptree.schedule_stats(plan, draw)``, and the same over each schedule's kept tiles.

    One read: every block is drawn and its tiles' features computed once, as
    ``ptree.schedule_stats`` does (``tile_windows``, ``window_features``). The first is that
    function's own sums, squares by group and means, by its own steps; the second sums the same
    features over the rows ``kept[e]`` holds (schedule e's mask over its tiles, its blocks' in
    order), its mean over the kept count, 0 where none is kept (such a block leaves the rule).

    Raises
    ------
    ValueError
        If a mask is not over its schedule's tiles.
    """
    if len(kept) != len(plan.schedules):
        raise ValueError(f"{len(kept)} masks for {len(plan.schedules)} schedules")
    dim = ptree.SLICES[-1][1]
    n = len(plan.schedules)
    sums, squares = np.zeros((n, dim)), np.zeros((n, len(ptree.SLICES)))
    sums_ro, squares_ro = np.zeros((n, dim)), np.zeros((n, len(ptree.SLICES)))
    counts = np.zeros(n)
    for e, schedule in enumerate(plan.schedules):
        mask = np.concatenate(_block_masks(schedule, kept[e]))
        rows = []
        for k, block in enumerate(schedule.blocks):
            windows = stage2.tile_windows(draw(e, k), block.tiles)
            features, _ = tree.window_features(windows, plan.geometry, with_triples=False)
            rows.append(features)
        stacked = np.concatenate(rows)
        sums[e] = stacked.sum(axis=0)
        squares[e] = period.level_squares(stacked[:, ptree.ORDER], ptree.SLICES)
        read = stacked[mask]
        sums_ro[e] = read.sum(axis=0)
        squares_ro[e] = period.level_squares(read[:, ptree.ORDER], ptree.SLICES)
        counts[e] = read.shape[0]
    tiles = np.asarray([s.n_tiles for s in plan.schedules], dtype=np.float64)
    means_ro = np.divide(
        sums_ro, counts[:, None], out=np.zeros_like(sums_ro), where=counts[:, None] > 0
    )
    return (
        stage2.ScheduleStats(sums, squares, sums / tiles[:, None], []),
        stage2.ScheduleStats(sums_ro, squares_ro, means_ro, []),
    )


# ---------------------------------------------------------------------------
# One replicate's four arms
# ---------------------------------------------------------------------------


def read_arm(
    events: stage2.ScheduleStats,
    shadows: Sequence[stage2.ScheduleStats],
    pplan: stage2.Plan,
    *,
    seed: int,
    n_perm: int,
    keep: Mask | None = None,
) -> dict[str, Any]:
    """Return one arm's period reading, as ``run_set`` reads it, with its whole's null summary.

    The p's, statistics and groups are ``ptree.period_reading``'s on ``ptree.period_groups``'
    draws, over the blocks ``keep`` holds (all where it is ``None``, as ``run_set`` reads them).
    The whole's permuted statistics are those ``parity.read_parity`` counts its p on, each group at
    its level's weight; their mean and sample SD are R3's.

    Raises
    ------
    RuntimeError
        If the whole's draws do not give the whole's p back: R3 would not read the null the p read.
    """
    observed, permuted = ptree.period_groups(
        events, shadows, pplan, seed=seed, keep=keep, n_perm=n_perm
    )
    if permuted is None:
        raise RuntimeError("the period groups came back without their permutations")
    reading = ptree.period_reading(observed, permuted)
    weights = np.repeat(_c_weights(parity.C_PHI, observed.size // 2), 2)
    draws = (np.asarray(permuted, dtype=np.float64) * weights).sum(axis=1)
    whole = float(reading["statistic"]["whole"])
    p_whole = (1.0 + int(np.sum(draws >= whole))) / (draws.size + 1.0)
    if p_whole != float(reading["p"]["whole"]):
        raise RuntimeError(
            f"the whole's draws give p {p_whole}, the reading {reading['p']['whole']}"
        )
    p = {part: float(reading["p"][part]) for part in P_PARTS}
    return {
        "p": p,
        "pair": parity.pair(p["even"], p["odd"]),
        "test_b_p": float(reading["test_b_p"]),
        "statistic": {part: float(reading["statistic"][part]) for part in STAT_PARTS},
        "groups": [float(g) for g in reading["groups"]],
        "null_whole": {
            "mean": float(draws.mean()),
            "sd": float(draws.std(ddof=1)),
            "B": int(draws.size),
        },
    }


def run_arms(
    raw: Mapping[str, Any], rep: int, arm_set: str = "four"
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return replicate ``rep``'s arms of ``arm_set``, and the steps' process seconds and reads.

    Tier B's four (``"four"``): the archive's reads are the joint run's own, its ``JointSource`` at
    the null cell, the period rule's schedules, the plan restricted to them, as ``run_set`` builds
    each; the fresh reads are :class:`FreshSource`'s at the same places. The read-once run's two
    (``"read_once"``) are :func:`run_read_once_arms`'.

    Raises
    ------
    ValueError
        If ``arm_set`` is neither.
    """
    if arm_set == "read_once":
        return run_read_once_arms(raw, rep)
    if arm_set != "four":
        raise ValueError(f"an arm set is one of {sorted(ARM_SETS)}; got {arm_set!r}")
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    source = joint.JointSource(geometry, plan.geometry, rep, joint.plants(joint.plan_calendar(raw)))
    fresh = FreshSource(geometry, rep)
    rows = geometry.period_events
    pplan = replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in rows),
        extents=tuple(plan.extents[e] for e in rows),
    )
    ci = source.index(joint.NULL)
    seed = int(source.seq(5, ci, 1).generate_state(1, dtype=np.uint32)[0])
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = now - clock
        clock = now

    def shadow_of(read: Callable[[int, int, int], F32], j: int) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return read(j, rows[e], k)

        return draw

    def event_of(read: Callable[[int, int], F32]) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return read(rows[e], k)

        return draw

    def archive_event(e: int, k: int) -> F32:
        return source.event(ci, e, k)

    shadows = {
        "A": [
            ptree.schedule_stats(pplan, shadow_of(source.shadow, j)) for j in range(ptree.SHADOWS)
        ]
    }
    lap("archive_shadows")
    events = {"A": ptree.schedule_stats(pplan, event_of(archive_event))}
    lap("archive_events")
    shadows["F"] = [
        ptree.schedule_stats(pplan, shadow_of(fresh.shadow, j)) for j in range(ptree.SHADOWS)
    ]
    lap("fresh_shadows")
    events["F"] = ptree.schedule_stats(pplan, event_of(fresh.event))
    lap("fresh_events")
    arms: dict[str, Any] = {}
    for name, x, y in ARMS:
        arms[name] = read_arm(events[x], shadows[y], pplan, seed=seed, n_perm=plan.geometry.B)
        lap(f"test_{name}")
    reads = {
        "permutation_seed": seed,
        "period_schedules": len(rows),
        "archive_max_miss": source.max_miss,
        "fresh_max_miss": fresh.max_miss,
        "archive_seconds_read": source.seconds_read,
        "fresh_seconds_read": fresh.seconds_read,
    }
    return arms, {"seconds": seconds, "reads": reads}


def run_read_once_arms(raw: Mapping[str, Any], rep: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return replicate ``rep``'s arms AA and AA_RO, and the steps' process seconds and reads.

    Both read the joint run's archive as arm AA of :func:`run_arms` does, on its permutation seed.
    The read-once pass (:func:`read_once_pass`) is made first, on the schedules alone; every tile
    is then read once and its features computed once (:func:`schedule_stats_read_once`). AA sums
    them all, as ``ptree.schedule_stats`` does; AA_RO sums each block's kept positions only, weighs
    a block by its kept tiles (:func:`kept_plan`) and leaves out a block the pass empties, its
    permutations drawn on the blocks it keeps (``ptree.period_groups``' ``keep``).

    Raises
    ------
    RuntimeError
        If the pass's blocks are not the plan's period schedules, in order.
    """
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    source = joint.JointSource(geometry, plan.geometry, rep, joint.plants(joint.plan_calendar(raw)))
    rows = geometry.period_events
    pplan = replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in rows),
        extents=tuple(plan.extents[e] for e in rows),
    )
    ci = source.index(joint.NULL)
    seed = int(source.seq(5, ci, 1).generate_state(1, dtype=np.uint32)[0])
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = now - clock
        clock = now

    passed = read_once_pass(raw)
    if passed.event_ids != tuple(s.event_id for s in pplan.schedules):
        raise RuntimeError("the read-once pass's blocks are not the plan's period schedules")
    lap("read_once_pass")

    def shadow_of(j: int) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return source.shadow(j, rows[e], k)

        return draw

    def archive_event(e: int, k: int) -> F32:
        return source.event(ci, rows[e], k)

    shadows = [
        schedule_stats_read_once(pplan, shadow_of(j), passed.kept) for j in range(ptree.SHADOWS)
    ]
    lap("archive_shadows")
    events = schedule_stats_read_once(pplan, archive_event, passed.kept)
    lap("archive_events")
    n_perm = plan.geometry.B
    arms: dict[str, Any] = {
        "AA": read_arm(events[0], [s[0] for s in shadows], pplan, seed=seed, n_perm=n_perm)
    }
    lap("test_AA")
    # A block the pass empties leaves the rule. With none emptied every block is read, by AA's own
    # path: a mask of all blocks reads the same values through a copy, and the kernels' sums can
    # then round otherwise (measured: 1e-16 in a group on this file's tests' plan).
    keep = np.asarray([k.any() for k in passed.kept], dtype=bool)
    arms[RO_ARM] = read_arm(
        events[1],
        [s[1] for s in shadows],
        kept_plan(pplan, passed.kept),
        seed=seed,
        n_perm=n_perm,
        keep=None if keep.all() else keep,
    )
    lap(f"test_{RO_ARM}")
    reads = {
        "permutation_seed": seed,
        "period_schedules": len(rows),
        "archive_max_miss": source.max_miss,
        "archive_seconds_read": source.seconds_read,
        "read_once": passed.record(),
    }
    return arms, {"seconds": seconds, "reads": reads}


def run_planted_arms(raw: Mapping[str, Any], rep: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return replicate ``rep``'s arms AA and AA_RO in each planted cell, and the steps' seconds and reads.

    The design note's Part 7. The archive is the joint run's own: its ``JointSource`` on the plan,
    with the cells' plants (``joint.plants``), so a cell's events are ``source.event`` at its index
    in ``CELLS`` and the shadows ``source.shadow``, in the null archive, as ``ptree.run_set`` reads
    them. The read-once pass (:func:`read_once_pass`) is made once, on the schedules alone; the
    shadows are read once and their features computed once for every cell, and each cell's events
    once (:func:`schedule_stats_read_once`). In each cell AA and AA_RO read as
    :func:`run_read_once_arms` reads them, on the cell's own permutation seed, ``int_seed(5, ci,
    1)`` as ``run_set`` derives it.

    Raises
    ------
    RuntimeError
        If the pass's blocks are not the plan's period schedules, in order.
    """
    plan = joint.tree_plan(raw)
    geometry = joint.read_geometry(raw)
    source = joint.JointSource(geometry, plan.geometry, rep, joint.plants(joint.plan_calendar(raw)))
    rows = geometry.period_events
    pplan = replace(
        plan,
        schedules=tuple(plan.schedules[e] for e in rows),
        extents=tuple(plan.extents[e] for e in rows),
    )
    clock = time.process_time()
    seconds: dict[str, float] = {}

    def lap(key: str) -> None:
        nonlocal clock
        now = time.process_time()
        seconds[key] = now - clock
        clock = now

    passed = read_once_pass(raw)
    if passed.event_ids != tuple(s.event_id for s in pplan.schedules):
        raise RuntimeError("the read-once pass's blocks are not the plan's period schedules")
    lap("read_once_pass")

    def shadow_of(j: int) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return source.shadow(j, rows[e], k)

        return draw

    def event_of(ci: int) -> Callable[[int, int], F32]:
        def draw(e: int, k: int) -> F32:
            return source.event(ci, rows[e], k)

        return draw

    shadows = [
        schedule_stats_read_once(pplan, shadow_of(j), passed.kept) for j in range(ptree.SHADOWS)
    ]
    lap("archive_shadows")
    n_perm = plan.geometry.B
    ro_plan = kept_plan(pplan, passed.kept)
    # As run_read_once_arms: with no block emptied every block is read, by AA's own path.
    keep = np.asarray([k.any() for k in passed.kept], dtype=bool)
    cells: dict[str, Any] = {}
    seeds: dict[str, int] = {}
    for name in PLANTED_CELLS:
        ci = source.index(name)
        seed = int(source.seq(5, ci, 1).generate_state(1, dtype=np.uint32)[0])
        events = schedule_stats_read_once(pplan, event_of(ci), passed.kept)
        lap(f"events_{name}")
        cells[name] = {
            "AA": read_arm(events[0], [s[0] for s in shadows], pplan, seed=seed, n_perm=n_perm),
            RO_ARM: read_arm(
                events[1],
                [s[1] for s in shadows],
                ro_plan,
                seed=seed,
                n_perm=n_perm,
                keep=None if keep.all() else keep,
            ),
        }
        lap(f"tests_{name}")
        seeds[name] = seed
    reads = {
        "permutation_seeds": seeds,
        "period_schedules": len(rows),
        "archive_max_miss": source.max_miss,
        "archive_seconds_read": source.seconds_read,
        "read_once": passed.record(),
    }
    return cells, {"seconds": seconds, "reads": reads}


# ---------------------------------------------------------------------------
# D1: arm AA against the joint run's stored record
# ---------------------------------------------------------------------------


def _number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _mapping(row: Row, key: str) -> Row:
    value = row.get(key)
    return value if isinstance(value, Mapping) else {}


def _offset(a: object, b: object) -> float:
    """Return |a − b| relative to the larger, ``inf`` unless both are finite numbers."""
    if not (
        isinstance(a, (int, float))
        and isinstance(b, (int, float))
        and not isinstance(a, bool)
        and not isinstance(b, bool)
        and math.isfinite(a)
        and math.isfinite(b)
    ):
        return math.inf
    return 0.0 if a == b else abs(a - b) / max(abs(a), abs(b))


def stored_period(
    joint_records: Path, raw: Mapping[str, Any], rep: int, cell: str = joint.NULL
) -> Row:
    """Return the joint run's stored period reading of replicate ``rep``'s ``cell``, the null's by default.

    Raises
    ------
    ValueError
        If the record is missing, was written under another plan, or does not hold the replicate's
        period reading of the cell.
    """
    path = joint_records / f"{joint.task_name('p3', rep)}.json"
    if not path.exists():
        raise ValueError(f"the joint run has no record {path.name}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("plan_sha256") != joint.digest(raw):
        raise ValueError(f"{path.name} was written under another plan")
    row = doc.get("row")
    if doc.get("kind") != "p3" or not isinstance(row, dict) or row.get("replicate") != rep:
        raise ValueError(f"{path.name} does not hold replicate {rep}'s Phase 3")
    try:
        period = row["cells"][cell]["period"]
    except (KeyError, TypeError) as missing:
        raise ValueError(f"{path.name} holds no {cell}-cell period reading") from missing
    if not isinstance(period, dict):
        raise ValueError(f"{path.name} holds no {cell}-cell period reading")
    return period


def d1_misses(arm: Row, stored: Row) -> tuple[list[str], float]:
    """Return the fields arm AA misses the stored reading in, and the statistic's largest offset.

    The p's (:data:`P_PARTS`) and ``test_b_p`` must be equal numbers; each part's statistic within
    :data:`D1_RTOL` of the stored one, relative to the larger. A field missing on either side is a
    miss; the offset is ``inf`` where a statistic is not a number.
    """
    misses: list[str] = []
    arm_p, stored_p = _mapping(arm, "p"), _mapping(stored, "p")
    exact = [(f"p.{part}", arm_p.get(part), stored_p.get(part)) for part in P_PARTS]
    exact.append(("test_b_p", arm.get("test_b_p"), stored.get("test_b_p")))
    for name, a, b in exact:
        if not (_number(a) and _number(b) and a == b):
            misses.append(name)
    largest = 0.0
    arm_s, stored_s = _mapping(arm, "statistic"), _mapping(stored, "statistic")
    for part in STAT_PARTS:
        offset = _offset(arm_s.get(part), stored_s.get(part))
        if not offset <= D1_RTOL:
            misses.append(f"statistic.{part}")
        largest = max(largest, offset)
    return misses, largest


# ---------------------------------------------------------------------------
# The task
# ---------------------------------------------------------------------------


def record_name(rep: int) -> str:
    """Return replicate ``rep``'s record file name."""
    return f"r{rep:04d}.json"


def _drivers() -> tuple[Path, ...]:
    return (
        Path(__file__),
        *(Path(str(m.__file__)) for m in (joint, probe, ptree, parity, stage2, period, tree)),
    )


def run_task(
    raw: Mapping[str, Any], joint_records: Path, rep: int, out: Path, arm_set: str = "four"
) -> Path | None:
    """Run replicate ``rep``'s arms of ``arm_set`` and write its record once; ``None`` if recorded.

    The joint run's stored reading is read first, so a replicate it does not hold computes
    nothing. The record holds the arms, D1 against that reading, each step's process seconds, the
    seed and the provenance (commit, host, wall time, peak memory). A read-once run's record also
    names its arm set, and its reads hold the pass's counts and kept masks' digest (D3); tier B's
    record is as it was.

    Raises
    ------
    ValueError
        If ``rep`` is off the plan, the arm set is not one of :data:`ARM_SETS`, or the joint run's
        record of it is not this plan's (:func:`stored_period`).
    RuntimeError
        If the code to run is not one clean commit, or moved while the task ran.
    """
    n = int(raw["replicates"])
    if not 0 <= rep < n:
        raise ValueError(f"replicate {rep} is outside the plan's {n}")
    if arm_set not in ARM_SETS:
        raise ValueError(f"an arm set is one of {sorted(ARM_SETS)}; got {arm_set!r}")
    if arm_set == PLANTED:
        return run_planted_task(raw, joint_records, rep, out)
    path = out / record_name(rep)
    if path.exists():
        return None
    commits = {start_state(d) for d in _drivers()}
    if len(commits) != 1:
        raise RuntimeError(f"the drivers name commits {sorted(commits)}")
    (commit,) = commits
    stored = stored_period(joint_records, raw, rep)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    arms, steps = run_arms(raw, rep, arm_set)
    misses, largest = d1_misses(arms["AA"], stored)
    record = {
        "measurement": "study1_outcome1_null_diag",
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "joint_seed": joint.SEED,
        "replicate": rep,
        **({} if arm_set == "four" else {"arm_set": arm_set}),
        "arms": arms,
        "d1": {"held": not misses, "misses": misses, "largest_statistic_offset": largest},
        **steps,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    for d in _drivers():
        unmoved(commit, d)
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    return path


def run_planted_task(
    raw: Mapping[str, Any], joint_records: Path, rep: int, out: Path
) -> Path | None:
    """Run replicate ``rep``'s planted cells (Part 7) and write its record once; ``None`` if recorded.

    As :func:`run_task`: the joint run's stored readings of every planted cell are read first, so a
    replicate it does not hold computes nothing. The record names its arm set and holds each
    planted cell's arms (:func:`run_planted_arms`), each cell's arm AA against its stored reading
    by :func:`d1_misses` (P1's strict check, as the task's ``d1`` is; compose reads P1 by host),
    each step's process seconds, the reads (the pass's counts and kept masks' digest, each cell's
    permutation seed), the seed and the provenance.

    Raises
    ------
    ValueError
        If ``rep`` is off the plan, or the joint run's record of it is not this plan's or holds no
        planted cell's period reading (:func:`stored_period`).
    RuntimeError
        If the code to run is not one clean commit, or moved while the task ran.
    """
    n = int(raw["replicates"])
    if not 0 <= rep < n:
        raise ValueError(f"replicate {rep} is outside the plan's {n}")
    path = out / record_name(rep)
    if path.exists():
        return None
    commits = {start_state(d) for d in _drivers()}
    if len(commits) != 1:
        raise RuntimeError(f"the drivers name commits {sorted(commits)}")
    (commit,) = commits
    stored = {name: stored_period(joint_records, raw, rep, name) for name in PLANTED_CELLS}
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    cells, steps = run_planted_arms(raw, rep)
    p1: dict[str, Any] = {}
    for name in PLANTED_CELLS:
        misses, largest = d1_misses(cells[name]["AA"], stored[name])
        p1[name] = {"held": not misses, "misses": misses, "largest_statistic_offset": largest}
    record = {
        "measurement": "study1_outcome1_null_diag",
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "joint_seed": joint.SEED,
        "replicate": rep,
        "arm_set": PLANTED,
        "cells": cells,
        "p1": p1,
        **steps,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=commit
        ),
    }
    for d in _drivers():
        unmoved(commit, d)
    out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(record).encode("utf-8"))
    return path


def due_packs(
    replicates: int, done: set[str], n_packs: int, first: int | None = None
) -> list[list[int]]:
    """Return the replicates not yet recorded, dealt into ``n_packs`` lines.

    ``first`` keeps the replicates below it (a pilot).

    Raises
    ------
    ValueError
        If ``n_packs`` is below one.
    """
    if n_packs < 1:
        raise ValueError(f"a pack count is at least 1; got {n_packs}")
    upto = replicates if first is None else min(first, replicates)
    due = [r for r in range(upto) if record_name(r) not in done]
    return [due[i::n_packs] for i in range(min(n_packs, len(due)))]


# ---------------------------------------------------------------------------
# Reading the records
# ---------------------------------------------------------------------------


def _p_value(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and 0.0 < x <= 1.0


def _finite(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def arm_faults(arm: object) -> list[str]:
    """Return what D2 finds missing or malformed in one arm's reading."""
    if not isinstance(arm, Mapping):
        return ["not a reading"]
    out = []
    p = arm.get("p")
    if not isinstance(p, Mapping) or not all(_p_value(p.get(k)) for k in P_PARTS):
        out.append("p")
    if not _p_value(arm.get("test_b_p")):
        out.append("test_b_p")
    pair = arm.get("pair")
    if not _p_value(pair) or (
        isinstance(p, Mapping)
        and all(_p_value(p.get(k)) for k in ("even", "odd"))
        and pair != parity.pair(float(p["even"]), float(p["odd"]))
    ):
        out.append("pair")
    statistic = arm.get("statistic")
    if not isinstance(statistic, Mapping) or not all(_finite(statistic.get(k)) for k in STAT_PARTS):
        out.append("statistic")
    null = arm.get("null_whole")
    if (
        not isinstance(null, Mapping)
        or not _finite(null.get("mean"))
        or not _finite(null.get("sd"))
        or not float(null["sd"]) > 0.0
    ):
        out.append("null_whole")
    return out


def check_d2(
    docs: Mapping[int, Row], upto: int, names: Sequence[str] = ARM_NAMES
) -> dict[str, Any]:
    """Return D2: every replicate recorded, each with all its arms (``names``) whole."""
    failures = []
    for r in range(upto):
        doc = docs.get(r)
        if doc is None:
            failures.append(f"r{r}: no record")
            continue
        arms = doc.get("arms")
        if not isinstance(arms, Mapping) or set(arms) != set(names):
            failures.append(f"r{r}: arms {sorted(arms) if isinstance(arms, Mapping) else arms}")
            continue
        for name in names:
            faults = arm_faults(arms[name])
            if faults:
                failures.append(f"r{r} {name}: {', '.join(faults)}")
    return {"failures": failures[:20], "n_failures": len(failures), "held": not failures}


def host_class(host: object) -> str:
    """Return the class of the host a record names.

    ``IN`` (:data:`STRICT_HOST`, the whole name), ``CN``, ``cnode`` (Atlas), ``other``, or
    ``unknown`` where the record names no host.
    """
    if not isinstance(host, str):
        return "unknown"
    if STRICT_HOST.fullmatch(host):
        return "IN"
    if re.fullmatch(r"CN-\d+", host):
        return "CN"
    return "cnode" if host.startswith("cnode-") else "other"


def stored_host(joint_records: Path, rep: int) -> object:
    """Return the host the joint run's record of replicate ``rep`` names, ``None`` if none.

    Read after :func:`stored_period` has accepted the record.
    """
    path = joint_records / f"{joint.task_name('p3', rep)}.json"
    provenance = json.loads(path.read_text(encoding="utf-8")).get("provenance")
    return provenance.get("host") if isinstance(provenance, Mapping) else None


def d1_reading(
    arm: Row, stored: Row, *, strict: bool
) -> tuple[list[str], dict[str, dict[str, float | None]]]:
    """Return what D1 gates arm AA on against the stored reading, and each part's offsets.

    The p's and ``test_b_p`` are gated always, by :func:`d1_misses`. The statistic is gated by it
    too where ``strict``; elsewhere only a part missing or not finite on either side is. Each
    part's offsets, relative (to the larger) and absolute, are ``None`` where it is not a number.
    """
    misses, _ = d1_misses(arm, stored)
    arm_s, stored_s = _mapping(arm, "statistic"), _mapping(stored, "statistic")
    offsets: dict[str, dict[str, float | None]] = {}
    missing: list[str] = []
    for part in STAT_PARTS:
        a, b = arm_s.get(part), stored_s.get(part)
        if (
            isinstance(a, (int, float))
            and isinstance(b, (int, float))
            and _finite(a)
            and _finite(b)
        ):
            offsets[part] = {"relative": _offset(a, b), "absolute": abs(a - b)}
        else:
            offsets[part] = {"relative": None, "absolute": None}
            missing.append(f"statistic.{part}")
    gated = [m for m in misses if not m.startswith("statistic.")]
    gated += [m for m in misses if m.startswith("statistic.")] if strict else missing
    return gated, offsets


def _largest(offsets: Mapping[str, Mapping[str, float | None]], kind: str) -> float:
    """Return the largest of the parts' ``kind`` offsets that are numbers, 0 if none is."""
    return max((v for o in offsets.values() if (v := o[kind]) is not None), default=0.0)


def check_d1(
    docs: Mapping[int, Row], upto: int, joint_records: Path, raw: Mapping[str, Any]
) -> dict[str, Any]:
    """Return D1 (:data:`D1_RULE`): arm AA of every replicate against the joint run's stored record.

    The statistic is gated (:func:`d1_reading`) only where both records' hosts are Vanda IN nodes
    (:data:`STRICT_HOST`), the stored one as the joint run's provenance names it and the
    diagnosis's as its own does. Every other replicate's host pair and offsets are reported, and
    each host-class pair's count and largest offsets. The record's own ``d1`` field, the task's
    strict check, is not read.
    """
    checked, failures = 0, []
    reported: list[dict[str, Any]] = []
    classes: dict[str, dict[str, Any]] = {}
    for r in range(upto):
        doc = docs.get(r)
        arms = doc.get("arms") if doc is not None else None
        if doc is None or not isinstance(arms, Mapping) or not isinstance(arms.get("AA"), Mapping):
            failures.append(f"r{r}: no arm AA")
            continue
        try:
            stored = stored_period(joint_records, raw, r)
        except ValueError as refused:
            failures.append(f"r{r}: {refused}")
            continue
        checked += 1
        hosts = (stored_host(joint_records, r), _mapping(doc, "provenance").get("host"))
        pair = "/".join(host_class(h) for h in hosts)
        strict = pair == "IN/IN"
        gated, offsets = d1_reading(arms["AA"], stored, strict=strict)
        tally = classes.setdefault(
            pair, {"gated": strict, "count": 0, "largest_relative": 0.0, "largest_absolute": 0.0}
        )
        tally["count"] += 1
        for kind in ("relative", "absolute"):
            tally[f"largest_{kind}"] = max(tally[f"largest_{kind}"], _largest(offsets, kind))
        if not strict:
            reported.append(
                {
                    "replicate": r,
                    "stored_host": hosts[0],
                    "diagnosis_host": hosts[1],
                    "host_class": pair,
                    "offsets": offsets,
                }
            )
        if gated:
            failures.append(f"r{r} ({pair}): {', '.join(gated)}")
    n_strict = sum(t["count"] for t in classes.values() if t["gated"])
    return {
        "rule": D1_RULE,
        "statistic_rtol": D1_RTOL,
        "checked": checked,
        "statistic_gated": n_strict,
        "statistic_reported": checked - n_strict,
        "by_host_class": dict(sorted(classes.items())),
        "reported": reported,
        "failures": failures,
        "n_failures": len(failures),
        "held": checked == upto and not failures,
    }


def read_docs(
    records: Path, raw: Mapping[str, Any], first: int | None = None, arm_set: str = "four"
) -> tuple[dict[int, Row], int, str | None]:
    """Return the records of the replicates read, how many are read, and the one commit they name.

    ``first`` reads the replicates below it only (a pilot). A record not yet written is left out;
    D2 reads its absence. A record names its arm set, tier B's naming none (``"four"``).

    Raises
    ------
    ValueError
        If a record is off the plan's table, was written under another plan or seed or for another
        arm set, holds another replicate, or the records name more than one commit.
    """
    n = int(raw["replicates"])
    upto = n if first is None else min(first, n)
    names = {record_name(r) for r in range(n)}
    strays = sorted(p.name for p in records.glob("*.json") if p.name not in names)
    if strays:
        raise ValueError(f"records off the table: {strays[:5]}")
    plan_digest = joint.digest(raw)
    docs: dict[int, Row] = {}
    commits: set[object] = set()
    for r in range(upto):
        path = records / record_name(r)
        if not path.exists():
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("plan_sha256") != plan_digest or doc.get("seed") != SEED:
            raise ValueError(f"{path.name} was written under another plan or seed")
        if doc.get("replicate") != r:
            raise ValueError(f"{path.name} does not hold its own replicate")
        if doc.get("arm_set", "four") != arm_set:
            raise ValueError(f"{path.name} was written for another arm set, not {arm_set!r}")
        docs[r] = doc
        commits.add((doc.get("provenance") or {}).get("git_head"))
    if len(commits) > 1 or None in commits:
        raise ValueError(f"the records name commits {sorted(map(str, commits))}, not one")
    return docs, upto, (str(commits.pop()) if commits else None)


def _rate(count: int, n: int) -> dict[str, Any]:
    low, high = wilson_ci(count, n)
    return {"count": count, "n": n, "rate": count / n, "wilson": [low, high]}


def bootstrap_indices(n: int, tag: int = _TAG_BOOT) -> npt.NDArray[np.int64]:
    """Return the paired bootstrap's resamples of ``n`` replicates, from :data:`SEED`'s ``tag``.

    Tier B's under :data:`_TAG_BOOT`, the read-once run's under :data:`_TAG_BOOT_RO`.
    """
    rng = np.random.default_rng(np.random.SeedSequence([SEED, tag]))
    out: npt.NDArray[np.int64] = rng.integers(0, n, size=(BOOTSTRAP, n))
    return out


def _interval(values: F64) -> list[float]:
    return [float(v) for v in np.quantile(values, [0.025, 0.975])]


def s1(interval: Sequence[float]) -> str:
    """Return S1's statement on r_AA − r_AF's interval."""
    return S1_RESOLVED if interval[0] > 0.0 else NOT_RESOLVED


def s2(interval: Sequence[float]) -> str:
    """Return S2's statement on r_AA − r_FA's interval."""
    return S2_RESOLVED if interval[0] > 0.0 else NOT_RESOLVED


def s3(wilson: Sequence[float]) -> str | None:
    """Return S3's statement on r_FF's Wilson interval; ``None`` below 0.05, where none is fixed."""
    low, high = wilson
    if low <= READ_LEVEL <= high:
        return S3_HOLDS
    if low > READ_LEVEL:
        return S3_EXCESS
    return None


def s4(wilson: Sequence[float]) -> str | None:
    """Return S4's statement on r_AA_RO's Wilson interval; ``None`` below 0.05, where none is fixed."""
    low, high = wilson
    if low <= READ_LEVEL <= high:
        return S4_HOLDS
    if low > READ_LEVEL:
        return S4_EXCESS
    return None


def _whole_p(docs: Sequence[Row], arm: str) -> F64:
    return np.asarray([float(d["arms"][arm]["p"]["whole"]) for d in docs])


def r1_of(docs: Sequence[Row], arm: str) -> dict[str, Any]:
    """Return R1 for one arm: the whole, the pair and Test B at each level, the whole's p's."""
    n = len(docs)
    whole = _whole_p(docs, arm)
    pair = np.asarray([float(d["arms"][arm]["pair"]) for d in docs])
    test_b = np.asarray([float(d["arms"][arm]["test_b_p"]) for d in docs])
    ks = stats.kstest(whole, "uniform")
    out: dict[str, Any] = {
        reading: {f"{level}": _rate(int(np.sum(values < level)), n) for level in LEVELS}
        for reading, values in (("whole", whole), ("pair", pair), ("test_b", test_b))
    }
    out["whole_p"] = {
        "ks_distance": float(ks.statistic),
        "ks_p": float(ks.pvalue),
        "mean": float(whole.mean()),
    }
    return out


def excess_of(docs: Sequence[Row], arm: str) -> F64:
    """Return R3's per-replicate standardised excess of one arm's whole statistic."""
    return np.asarray(
        [
            (
                float(d["arms"][arm]["statistic"]["whole"])
                - float(d["arms"][arm]["null_whole"]["mean"])
            )
            / float(d["arms"][arm]["null_whole"]["sd"])
            for d in docs
        ]
    )


def read_arms(docs: Sequence[Row]) -> dict[str, Any]:
    """Return R1-R3 and S1-S3 from the replicates' records, in replicate order."""
    r1 = {a: r1_of(docs, a) for a in ARM_NAMES}
    idx = bootstrap_indices(len(docs))
    rejects = {a: (_whole_p(docs, a) < READ_LEVEL).astype(np.float64) for a in ARM_NAMES}
    r2: dict[str, Any] = {"level": READ_LEVEL, "resamples": BOOTSTRAP}
    for a, b in DIFFERENCES:
        r2[f"{a}-{b}"] = {
            "delta": float(rejects[a].mean() - rejects[b].mean()),
            "bootstrap": _interval(rejects[a][idx].mean(axis=1) - rejects[b][idx].mean(axis=1)),
        }
    r3: dict[str, Any] = {}
    for a in ARM_NAMES:
        excess = excess_of(docs, a)
        r3[a] = {"mean": float(excess.mean()), "bootstrap": _interval(excess[idx].mean(axis=1))}
    level = f"{READ_LEVEL}"
    return {
        "R1": r1,
        "R2": r2,
        "R3": r3,
        "S1": s1(r2["AA-AF"]["bootstrap"]),
        "S2": s2(r2["AA-FA"]["bootstrap"]),
        "S3": s3(r1["FF"]["whole"][level]["wilson"]),
    }


def read_read_once(docs: Sequence[Row]) -> dict[str, Any]:
    """Return the read-once run's readings (the design note's Part 6), in replicate order.

    R1 for AA and AA_RO; the paired difference r_AA − r_AA_RO of the whole at 0.05 with its
    paired bootstrap (:data:`_TAG_BOOT_RO`); R3 for both, on the same resamples; and S4.
    """
    names = ARM_SETS["read_once"]
    r1 = {a: r1_of(docs, a) for a in names}
    idx = bootstrap_indices(len(docs), _TAG_BOOT_RO)
    aa, ro = ((_whole_p(docs, a) < READ_LEVEL).astype(np.float64) for a in names)
    difference = {
        "level": READ_LEVEL,
        "resamples": BOOTSTRAP,
        f"AA-{RO_ARM}": {
            "delta": float(aa.mean() - ro.mean()),
            "bootstrap": _interval(aa[idx].mean(axis=1) - ro[idx].mean(axis=1)),
        },
    }
    r3: dict[str, Any] = {}
    for a in names:
        excess = excess_of(docs, a)
        r3[a] = {"mean": float(excess.mean()), "bootstrap": _interval(excess[idx].mean(axis=1))}
    return {
        "R1": r1,
        "difference": difference,
        "R3": r3,
        "S4": s4(r1[RO_ARM]["whole"][f"{READ_LEVEL}"]["wilson"]),
    }


def check_d3(docs: Mapping[int, Row], upto: int, raw: Mapping[str, Any]) -> dict[str, Any]:
    """Return D3: the read-once pass on the plan is production's, at the design note's counts.

    The pass is made again here, by :func:`read_once_pass` (production's ``read_once`` on the
    plan's schedules). Its counts must equal :data:`D3_EXPECTED`, and every replicate's record must
    name the same pass: its counts, its kept masks' digest and its emptied blocks.
    """
    passed = read_once_pass(raw)
    want = passed.record()
    failures = [
        f"the pass on the plan: {key} {want.get(key)}, the design's {value}"
        for key, value in D3_EXPECTED.items()
        if want.get(key) != value
    ]
    for r in range(upto):
        doc = docs.get(r)
        reads = doc.get("reads") if doc is not None else None
        got = reads.get("read_once") if isinstance(reads, Mapping) else None
        if got != want:
            failures.append(f"r{r}: the record's pass is not the plan's")
    return {
        "expected": dict(D3_EXPECTED),
        "pass": want,
        "failures": failures[:20],
        "n_failures": len(failures),
        "held": not failures,
    }


def cost(docs: Sequence[Row]) -> dict[str, Any]:
    """Return the tasks' wall time and peak memory (``cost_of``) and each step's mean process seconds."""
    steps: dict[str, list[float]] = {}
    for doc in docs:
        for k, v in (doc.get("seconds") or {}).items():
            steps.setdefault(k, []).append(float(v))
    return {
        **cost_of([doc.get("provenance") or {} for doc in docs]),
        "by_step_mean_s": {k: float(np.mean(v)) for k, v in sorted(steps.items())},
    }


def compose(
    records: Path,
    joint_records: Path,
    raw: Mapping[str, Any],
    first: int | None = None,
    arm_set: str = "four",
    joint_result: Path | None = None,
) -> dict[str, Any]:
    """Read the records by the rule fixed above: the D checks first, then the readings if all hold.

    Tier B's four arms: D2 and D1, then R1-R3 and S1-S3. The read-once run's two: D2 (over its
    arms), D1 and D3, then :func:`read_read_once`'s readings and S4. The planted run's:
    :func:`compose_planted`, the only one to read ``joint_result``.

    Raises
    ------
    ValueError
        If the arm set is not one of :data:`ARM_SETS`, the plan is not the joint run's driver's,
        or the records are not this plan's, seed's and arm set's or name more than one commit
        (:func:`read_docs`).
    """
    if arm_set not in ARM_SETS:
        raise ValueError(f"an arm set is one of {sorted(ARM_SETS)}; got {arm_set!r}")
    if arm_set == PLANTED:
        return compose_planted(records, joint_records, raw, first, joint_result)
    joint.check_plan(raw)
    docs, upto, commit = read_docs(records, raw, first, arm_set)
    compose_commit, compose_dirty = source_state(also=(Path(__file__),))
    d = {
        "D2": check_d2(docs, upto, ARM_SETS[arm_set]),
        "D1": check_d1(docs, upto, joint_records, raw),
    }
    if arm_set == "read_once":
        d["D3"] = check_d3(docs, upto, raw)
    ordered = [docs[r] for r in sorted(docs)]
    doc: dict[str, Any] = {
        "measurement": "study1_outcome1_null_diag",
        **({} if arm_set == "four" else {"arm_set": arm_set}),
        "commit": commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "replicates": upto,
        "pilot": first is not None,
        "cost": cost(ordered) if ordered else None,
        "D": d,
    }
    failed = [k for k in ("D1", "D2", "D3") if k in d and not d[k]["held"]]
    if failed:
        return {**doc, "status": "failed", "failed": failed}
    reading = read_arms(ordered) if arm_set == "four" else read_read_once(ordered)
    return {**doc, "status": "read", **reading}


# ---------------------------------------------------------------------------
# The planted cells under read-once: the recombination and its reading (Part 7)
# ---------------------------------------------------------------------------


def replaced_period(stored: Row, reading: Row) -> dict[str, Any]:
    """Return a stored period reading with :data:`REPLACED_FIELDS` taken from ``reading``.

    The rest (the period's ``phase5`` and ``test_c_auc``) is kept as stored. Each replaced field
    must be on both sides, ``p`` and ``statistic`` naming the same parts and ``groups`` as many.

    Raises
    ------
    ValueError
        If a replaced field is missing on either side, or its parts or length differ.
    """
    for key in REPLACED_FIELDS:
        if key not in stored or key not in reading:
            raise ValueError(f"the period field {key!r} is not on both sides")
    for key in ("p", "statistic"):
        a, b = stored[key], reading[key]
        if not isinstance(a, Mapping) or not isinstance(b, Mapping) or set(a) != set(b):
            raise ValueError(f"the period field {key!r} names other parts on the two sides")
    if len(stored["groups"]) != len(reading["groups"]):
        raise ValueError("the period groups are of two lengths")
    out = copy.deepcopy(dict(stored))
    for key in REPLACED_FIELDS:
        out[key] = copy.deepcopy(reading[key])
    return out


def filled(cell: Row, fill: str, n_perm: int, labels: Sequence[str]) -> dict[str, Any]:
    """Return a planted cell's row with each step the joint run did not compute filled.

    Part 7: Test D's p's where the record holds no Test D (its central p's too, at each of
    ``labels``, §6.4's perturbations) or no period p's at a perturbation, the period gate at each
    part, and the period locus, each at :data:`FILLS`' ``fill`` (a Test D p of ``None`` there is
    1/(B + 1)). Every field the record holds is kept.

    Raises
    ------
    ValueError
        If ``fill`` is not one of :data:`FILLS`.
    """
    if fill not in FILLS:
        raise ValueError(f"a fill is one of {sorted(FILLS)}; got {fill!r}")
    values = FILLS[fill]
    p = 1.0 / (n_perm + 1.0) if values["p"] is None else float(values["p"])
    out = copy.deepcopy(dict(cell))
    if out["test_d"] is None:
        out["test_d"] = {
            label: {"central": p, "period": dict.fromkeys(ptree.PARTS, p)} for label in labels
        }
    else:
        for moved in out["test_d"].values():
            if moved["period"] is None:
                moved["period"] = dict.fromkeys(ptree.PARTS, p)
    if "period" not in out["gate"]:
        out["gate"]["period"] = {part: {"verdict": values["gate"]} for part in ptree.PARTS}
    if "period" not in out["locus"]:
        out["locus"]["period"] = {"locus": values["locus"]}
    return out


def recombine(
    p3: Sequence[Row], readings: Sequence[Mapping[str, Row]], fill: str, n_perm: int
) -> list[dict[str, Any]]:
    """Return the stored Phase-3 rows with each planted cell's period fields replaced and filled.

    ``readings[i]`` holds replicate i's period reading of each planted cell, whose
    :data:`REPLACED_FIELDS` replace the stored ones (:func:`replaced_period`); each planted cell's
    missing steps are then filled at ``fill`` (:func:`filled`). The null cell, every other field
    and the rows' order are kept, so ``joint.classify_cells`` reads the rows as it reads the stored
    ones.

    Raises
    ------
    ValueError
        If there is not one reading a row, or a reading does not fit its stored one.
    """
    if len(readings) != len(p3):
        raise ValueError(f"{len(readings)} readings for {len(p3)} rows")
    labels = tuple(stage2.perturbations())
    rows: list[dict[str, Any]] = []
    for row, reading in zip(p3, readings, strict=True):
        cells = dict(row["cells"])
        for name in PLANTED_CELLS:
            cell = copy.deepcopy(dict(cells[name]))
            cell["period"] = replaced_period(cell["period"], reading[name])
            cells[name] = filled(cell, fill, n_perm, labels)
        rows.append({**row, "cells": cells})
    return rows


def _classify(rows: Sequence[Row], p4: Sequence[Row]) -> dict[str, list[dict[str, Any]]]:
    """Return ``joint.classify_cells``' reading, a field it asks for and no row holds a ``ValueError``."""
    try:
        return joint.classify_cells(rows, p4)
    except KeyError as missing:
        raise ValueError(f"the reading asked for a field no row holds: {missing!r}") from missing


def classification_misses(
    want: Mapping[str, Sequence[Row]],
    got: Mapping[str, Sequence[Row]],
    cells: Sequence[str],
    label: str,
) -> list[str]:
    """Return every replicate and cell whose classified row differs, with the fields that do."""
    out = []
    for name in cells:
        for r, (a, b) in enumerate(zip(want[name], got[name], strict=True)):
            if a != b:
                keys = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
                out.append(f"{label} r{r} {name}: {', '.join(keys)}")
    return out


def check_p1(
    docs: Mapping[int, Row], upto: int, joint_records: Path, raw: Mapping[str, Any]
) -> dict[str, Any]:
    """Return P1: each planted cell's arm AA against the joint run's stored period reading of it.

    D1's rule (:data:`D1_RULE`) cell by cell: :func:`d1_reading`, the statistic gated only where
    both records' hosts are Vanda IN nodes (:data:`STRICT_HOST`), and reported elsewhere with its
    host pair. The record's own ``p1`` field, the task's strict check, is not read.
    """
    checked, failures = 0, []
    reported: list[dict[str, Any]] = []
    classes: dict[str, dict[str, Any]] = {}
    for r in range(upto):
        doc = docs.get(r)
        cells = doc.get("cells") if doc is not None else None
        if doc is None or not isinstance(cells, Mapping):
            failures.append(f"r{r}: no cells")
            continue
        hosts = (stored_host(joint_records, r), _mapping(doc, "provenance").get("host"))
        pair = "/".join(host_class(h) for h in hosts)
        strict = pair == "IN/IN"
        for name in PLANTED_CELLS:
            arm = _mapping(cells, name).get("AA")
            if not isinstance(arm, Mapping):
                failures.append(f"r{r} {name}: no arm AA")
                continue
            try:
                stored = stored_period(joint_records, raw, r, name)
            except ValueError as refused:
                failures.append(f"r{r} {name}: {refused}")
                continue
            checked += 1
            gated, offsets = d1_reading(arm, stored, strict=strict)
            tally = classes.setdefault(
                pair,
                {"gated": strict, "count": 0, "largest_relative": 0.0, "largest_absolute": 0.0},
            )
            tally["count"] += 1
            for kind in ("relative", "absolute"):
                tally[f"largest_{kind}"] = max(tally[f"largest_{kind}"], _largest(offsets, kind))
            if not strict:
                reported.append(
                    {
                        "replicate": r,
                        "cell": name,
                        "stored_host": hosts[0],
                        "diagnosis_host": hosts[1],
                        "host_class": pair,
                        "offsets": offsets,
                    }
                )
            if gated:
                failures.append(f"r{r} {name} ({pair}): {', '.join(gated)}")
    n_strict = sum(t["count"] for t in classes.values() if t["gated"])
    return {
        "rule": D1_RULE,
        "statistic_rtol": D1_RTOL,
        "checked": checked,
        "statistic_gated": n_strict,
        "statistic_reported": checked - n_strict,
        "by_host_class": dict(sorted(classes.items())),
        "reported": reported,
        "failures": failures[:20],
        "n_failures": len(failures),
        "held": checked == upto * len(PLANTED_CELLS) and not failures,
    }


def check_p2(
    docs: Mapping[int, Row],
    upto: int,
    p3: Sequence[Row],
    p4: Sequence[Row],
    raw: Mapping[str, Any],
    joint_result: Path | None,
    *,
    pilot: bool,
) -> dict[str, Any]:
    """Return P2: the recombination (:func:`recombine`) is exact.

    (a) Fed the stored period fields, both fills' rows read by ``joint.classify_cells`` give every
    replicate's every cell exactly as the stored rows do. (b) The same, fed each planted cell's arm
    AA. (c) Not at a pilot: the stored classification's R1 and R2 counts and R5, by
    ``joint.read_cells``, are the joint run's composed result's, the file named by its sha256
    (:data:`JOINT_RESULT_SHA256`).
    """
    n_perm = int(raw["geometry"]["B"])
    failures: list[str] = []
    if [int(row["replicate"]) for row in p3] != list(range(upto)):
        failures.append("the joint run's rows are not replicates 0 to the last read, in order")
        return {"failures": failures, "n_failures": 1, "held": False}
    stored = joint.classify_cells(p3, p4)
    fields = [{name: row["cells"][name]["period"] for name in PLANTED_CELLS} for row in p3]
    aa: list[Mapping[str, Row]] = []
    for r in range(upto):
        held = _mapping(docs.get(r) or {}, "cells")
        arms: dict[str, Row] = {}
        for name in PLANTED_CELLS:
            arm = _mapping(held, name).get("AA")
            if isinstance(arm, Mapping):
                arms[name] = arm
        if len(arms) != len(PLANTED_CELLS):
            failures.append(f"(b) r{r}: no arm AA in every planted cell")
            break
        aa.append(arms)
    fed: list[tuple[str, Sequence[Mapping[str, Row]] | None, tuple[str, ...]]] = [
        ("(a)", fields, joint.CELL_NAMES),
        ("(b)", aa if len(aa) == upto else None, PLANTED_CELLS),
    ]
    for label, readings, names in fed:
        if readings is None:
            continue
        for fill in FILLS:
            try:
                again = _classify(recombine(p3, readings, fill, n_perm), p4)
            except ValueError as refused:
                failures.append(f"{label} {fill}: {refused}")
                continue
            failures += classification_misses(stored, again, names, f"{label} {fill}")
    counts: dict[str, Any] = {"read": not pilot}
    if not pilot:
        if joint_result is None:
            failures.append("(c) no joint result to read")
        else:
            blob = joint_result.read_bytes()
            sha = hashlib.sha256(blob).hexdigest()
            counts["sha256"] = sha
            if sha != JOINT_RESULT_SHA256:
                failures.append(f"(c) the joint result is {sha}, not {JOINT_RESULT_SHA256}")
            else:
                theirs = json.loads(blob)["cells"]
                ours = joint.read_cells(stored)
                for name in joint.CELL_NAMES:
                    for key in ("R1", "R2"):
                        if ours[name][key]["count"] != theirs[name][key]["count"]:
                            failures.append(f"(c) {name} {key}: {ours[name][key]['count']}")
                    if ours[name]["R5"] != theirs[name]["R5"]:
                        failures.append(f"(c) {name} R5: {ours[name]['R5']}")
    return {
        "counts": counts,
        "failures": failures[:20],
        "n_failures": len(failures),
        "held": not failures,
    }


def check_p3(docs: Mapping[int, Row], upto: int, raw: Mapping[str, Any]) -> dict[str, Any]:
    """Return P3: the pass is D3's (:func:`check_d3`), its kept masks :data:`P3_KEPT_SHA256`."""
    d3 = check_d3(docs, upto, raw)
    sha = d3["pass"]["kept_sha256"]
    extra = [] if sha == P3_KEPT_SHA256 else [f"the pass's kept masks are {sha}"]
    n_failures = int(d3["n_failures"]) + len(extra)
    return {
        **d3,
        "kept_sha256_expected": P3_KEPT_SHA256,
        "failures": (extra + list(d3["failures"]))[:20],
        "n_failures": n_failures,
        "held": n_failures == 0,
    }


def check_p4(docs: Mapping[int, Row], upto: int) -> dict[str, Any]:
    """Return P4: every replicate recorded, each planted cell holding both arms whole (:func:`arm_faults`)."""
    names = ARM_SETS[PLANTED]
    failures = []
    for r in range(upto):
        doc = docs.get(r)
        if doc is None:
            failures.append(f"r{r}: no record")
            continue
        cells = doc.get("cells")
        if not isinstance(cells, Mapping) or set(cells) != set(PLANTED_CELLS):
            failures.append(f"r{r}: cells {sorted(cells) if isinstance(cells, Mapping) else cells}")
            continue
        for name in PLANTED_CELLS:
            arms = cells[name]
            if not isinstance(arms, Mapping) or set(arms) != set(names):
                failures.append(
                    f"r{r} {name}: arms {sorted(arms) if isinstance(arms, Mapping) else arms}"
                )
                continue
            for arm in names:
                faults = arm_faults(arms[arm])
                if faults:
                    failures.append(f"r{r} {name} {arm}: {', '.join(faults)}")
    return {"failures": failures[:20], "n_failures": len(failures), "held": not failures}


def _period_flags(docs: Sequence[Row], cell: str, arm: str) -> dict[str, F64]:
    """Return one arm's rejections in one cell, by reading and level, replicate by replicate."""
    readings = [d["cells"][cell][arm] for d in docs]
    values = {
        "whole": np.asarray([float(a["p"]["whole"]) for a in readings]),
        "pair": np.asarray([float(a["pair"]) for a in readings]),
        "test_b": np.asarray([float(a["test_b_p"]) for a in readings]),
    }
    return {
        f"{key}.{level}": (v < level).astype(np.float64)
        for key, v in values.items()
        for level in LEVELS
    }


def _tree_flags(rows: Sequence[Row]) -> dict[str, F64]:
    """Return the tree's shares' indicators from ``joint.classify_cells``' rows of one cell.

    ``verdict``, a positive §7.2 verdict (``stage2.POSITIVE``); ``R2``, every Phase-3/5 conjunct
    met (the row's ``candidate``); ``R1``, Outcome 1.
    """
    return {
        "verdict": np.asarray([r["verdict"] in stage2.POSITIVE for r in rows], dtype=np.float64),
        "R2": np.asarray([bool(r["candidate"]) for r in rows], dtype=np.float64),
        "R1": np.asarray([r["outcome"] == "outcome_1" for r in rows], dtype=np.float64),
    }


def _paired(a: F64, b: F64, idx: npt.NDArray[np.int64]) -> dict[str, Any]:
    """Return a − b's share difference and its paired bootstrap 95% interval on ``idx``."""
    return {
        "delta": float(a.mean() - b.mean()),
        "bootstrap": _interval(a[idx].mean(axis=1) - b[idx].mean(axis=1)),
    }


def _beside(rows: Sequence[Row], p3: Sequence[Row], cell: str) -> dict[str, Any]:
    """Return a cell's base outcomes, first failing conjuncts and Test-A rejections by carrier.

    The carrier is ``ptree.classify``'s: the central rule where its p is no larger than the period
    rule's pair, the combination twice the smaller (``period.combined``) under 0.05.
    """
    outcomes: dict[str, int] = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    carriers = {"central": 0, "period": 0}
    for row in p3:
        c = row["cells"][cell]
        p_c, p_p = float(c["central"]["p"]), ptree.period_p(c["period"], ptree.CANDIDATE)
        if period.combined(p_c, p_p) < ptree.ALPHA:
            carriers["central" if p_c <= p_p else "period"] += 1
    return {
        "outcomes": dict(sorted(outcomes.items())),
        "first_failing": {k: sum(r["failing"] == k for r in rows) for k in joint.CONJUNCTS},
        "test_a_rejections_by_carrier": carriers,
    }


def read_planted(
    docs: Sequence[Row], p3: Sequence[Row], p4: Sequence[Row], raw: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the planted run's readings (Part 7), in replicate order, cell by cell.

    Without read-once: arm AA's period rule, and the tree read by ``joint.classify_cells`` on the
    stored rows. With it: arm AA_RO's, and the tree on the rows :func:`recombine` gives from AA_RO
    at each fill; a replicate whose two fills differ in a tree share is short. The paired
    differences, without − with, share one bootstrap draw (:data:`_TAG_BOOT_PLANTED`).
    """
    n = len(docs)
    n_perm = int(raw["geometry"]["B"])
    stored = _classify(p3, p4)
    ro = [{name: d["cells"][name][RO_ARM] for name in PLANTED_CELLS} for d in docs]
    rows = {fill: recombine(p3, ro, fill, n_perm) for fill in FILLS}
    with_ro = {fill: _classify(rows[fill], p4) for fill in FILLS}
    idx = bootstrap_indices(n, _TAG_BOOT_PLANTED)
    cells: dict[str, Any] = {}
    for name in PLANTED_CELLS:
        flags = {arm: _period_flags(docs, name, arm) for arm in ARM_SETS[PLANTED]}
        without = _tree_flags(stored[name])
        with_fill = {fill: _tree_flags(with_ro[fill][name]) for fill in FILLS}
        short = np.zeros(n, dtype=bool)
        for key in TREE_SHARES:
            short |= with_fill["lower"][key] != with_fill["upper"][key]
        differences: dict[str, Any] = {
            f"period.{key}": _paired(flags["AA"][key], flags[RO_ARM][key], idx)
            for key in flags["AA"]
        }
        for key in TREE_SHARES:
            for fill in FILLS:
                differences[f"{key}.{fill}"] = _paired(without[key], with_fill[fill][key], idx)
        cells[name] = {
            "period": {
                arm: {key: _rate(int(v.sum()), n) for key, v in arm_flags.items()}
                for arm, arm_flags in flags.items()
            },
            "tree": {
                "without": {key: _rate(int(v.sum()), n) for key, v in without.items()},
                "with": {
                    fill: {key: _rate(int(v.sum()), n) for key, v in with_fill[fill].items()}
                    for fill in FILLS
                },
                "short": int(short.sum()),
            },
            "differences": differences,
            "beside": {
                "without": _beside(stored[name], p3, name),
                "with": _beside(with_ro["lower"][name], rows["lower"], name),
            },
        }
    return {
        "bootstrap": {
            "seed": [SEED, _TAG_BOOT_PLANTED],
            "resamples": BOOTSTRAP,
            "difference": "without - with",
        },
        "cells": cells,
    }


def compose_planted(
    records: Path,
    joint_records: Path,
    raw: Mapping[str, Any],
    first: int | None = None,
    joint_result: Path | None = None,
) -> dict[str, Any]:
    """Read the planted run's records by Part 7's rule: P1-P4 first, then the readings if all hold.

    The joint run's records are read by its own ``read_records`` and refused unless its
    ``check_task_code`` passes. A pilot (``first``) reads the checks only, P2 without (c), and no
    share.

    Raises
    ------
    ValueError
        If the plan is not the joint run's driver's, the records are not this plan's, seed's and
        arm set's or name more than one commit (:func:`read_docs`), or the joint run's records are
        incomplete or not its task code's.
    """
    joint.check_plan(raw)
    docs, upto, commit = read_docs(records, raw, first, PLANTED)
    p3, p4, joint_commit = joint.read_records(joint_records, raw, first)
    joint.check_task_code(joint_commit)
    compose_commit, compose_dirty = source_state(also=(Path(__file__),))
    checks = {
        "P1": check_p1(docs, upto, joint_records, raw),
        "P2": check_p2(docs, upto, p3, p4, raw, joint_result, pilot=first is not None),
        "P3": check_p3(docs, upto, raw),
        "P4": check_p4(docs, upto),
    }
    ordered = [docs[r] for r in sorted(docs)]
    doc: dict[str, Any] = {
        "measurement": "study1_outcome1_null_diag",
        "arm_set": PLANTED,
        "commit": commit,
        "compose_commit": compose_commit,
        "compose_dirty": compose_dirty,
        "joint_commit": joint_commit,
        "plan_sha256": joint.digest(raw),
        "seed": SEED,
        "replicates": upto,
        "pilot": first is not None,
        "cost": cost(ordered) if ordered else None,
        "P": checks,
    }
    failed = [k for k, check in checks.items() if not check["held"]]
    if failed:
        return {**doc, "status": "failed", "failed": failed}
    if first is not None:
        return {**doc, "status": "checked"}
    return {**doc, "status": "read", **read_planted(ordered, p3, p4, raw)}


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def check_joint_plan(raw: Mapping[str, Any]) -> None:
    """Refuse a plan that is not the joint run's: its driver's, at :data:`JOINT_PLAN_DIGEST`.

    Raises
    ------
    ValueError
        If it is not.
    """
    joint.check_plan(raw)
    if joint.digest(raw) != JOINT_PLAN_DIGEST:
        raise ValueError(
            f"the plan is {joint.digest(raw)}, not the joint run's {JOINT_PLAN_DIGEST}"
        )


def main() -> int:
    """Count or deal the replicates, run one, or compose the records."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    c = steps.add_parser("count")
    c.add_argument("--plan", type=Path, required=True)
    k = steps.add_parser("packs")
    k.add_argument("--plan", type=Path, required=True)
    k.add_argument("--records", type=Path, required=True)
    k.add_argument("--packs", type=int, required=True)
    k.add_argument("--first", type=int, default=None)
    t = steps.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--joint-records", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--arms", choices=sorted(ARM_SETS), default="four")
    m = steps.add_parser("compose")
    m.add_argument("--plan", type=Path, required=True)
    m.add_argument("--joint-records", type=Path, required=True)
    m.add_argument("--records", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--first", type=int, default=None)
    m.add_argument("--arms", choices=sorted(ARM_SETS), default="four")
    m.add_argument("--joint-result", type=Path, default=None)
    args = parser.parse_args()

    raw = json.loads(args.plan.read_text(encoding="utf-8"))
    try:
        check_joint_plan(raw)
    except ValueError as refused:
        sys.exit(f"refused: {refused}")
    n = int(raw["replicates"])
    if args.step == "count":
        print(n)
        return 0
    if args.step == "packs":
        done = {q.name for q in args.records.glob("*.json")} if args.records.exists() else set()
        for line in due_packs(n, done, args.packs, args.first):
            print(" ".join(map(str, line)))
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        try:
            doc = compose(
                args.records, args.joint_records, raw, args.first, args.arms, args.joint_result
            )
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        write_exclusive(args.out, json.dumps(doc, indent=1).encode("utf-8"))
        print(f"{doc['status']}: {doc['replicates']} replicates at {doc['commit']} -> {args.out}")
        return 0
    try:
        path = run_task(raw, args.joint_records, args.index, args.out, args.arms)
    except (RuntimeError, ValueError) as refused:
        sys.exit(f"refused: {refused}")
    print("already recorded; skipped" if path is None else f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
