r"""§9.4's battery calibration, measured at two geometries before anything is decided.

The owner's decisions of 2026-11-20: build §9.4's injection generators and its harness, run them
on synthetic data at the tuning set's geometry, as §9.4 is written, and at the main set's, and
bring the power of each test and the cost before any amendment. This driver is that harness. It
reads no archive file: every trial is drawn.

**What a replicate is.** One geometry's events, each with its roster of eggs, a category, and up
to ten baseline windows on the same roster, all 900 s, every window carrying the plan's
background and admitted, and the baselines matched, as the archive run would (model choices 4 to 7).
Every egg-window is drawn from the binomial null unless the cell injects it, when it is drawn from
the Gaussian construction of the generator, as the production calibration does
(``gcpsig.controls.synthetic``). The whole primary battery runs on it through the production
functions: §6.9.1 (``device_family.family_contrasts``, the stratified test), §6.9.2
(``population_density``, units an egg at a site, HC3), §6.9.3
(``event_category.category_contrasts``), §6.9.4 (``timing_archive``, B = 10,000), and §7.7's rules
on their verdicts for a base Outcome 1. The stratified tests run in all four bootstrap readings on
the same draws, the text's being the verdict (the owner, 2026-11-20).

**The cells** (the owner's readings of §9.4's injections, 2026-11-20):

- ``null``: nothing injected; the joint false-positive rate is read here.
- ``family:<F>``: generator (iii), each egg of family F in an event window at variance scale
  1 + m, the others null (§6.9.1).
- ``population``: generator (iii), each egg in an event window at variance scale 1 + m·xᵢ, with
  xᵢ its unit's log₁₀ population within 100 km; an egg with no site is not injected (§6.9.2).
- ``category:<c>``: generator (ii) at ρ = m in the event windows of category c (§6.9.3).
- ``missing_cell`` and ``missing_outage``: §6.9.4's two arms in the event windows, each trial
  cell knocked out with probability m, or each egg silent for the window with probability m and
  kept on the roster. They are applied to the ``Window``, so Test A sees them, and §6.9.4 reads
  them through production's ``timing_archive.from_window``.

**Sizing** (§9.4: each injection at the magnitude that reproduces the §9.2 threshold). The
magnitude m is searched so the median over :data:`SIZING_REPLICATES` replicates of the cell's
target statistic equals :data:`THRESHOLD`, at c = :data:`C_PHI`, by the plan's ``sizing`` rule
(:func:`sizing_rule`):

- ``"headline"``, §9.4's since amendment 2026-11-22 (first entry), and what :func:`build_plan`
  writes: the network's statistic for every cell, so each mechanism alone brings the headline
  to the threshold.
- ``"stratum"``, the 2026-11-20 run's, and what a plan without the key reads, so that run
  reproduces as it ran: the family's own Test A MMD² for ``family``, the category's for
  ``category``, the network's for the rest.

The replicates are the same at every m (common random numbers), so the median moves smoothly
with m. A cell whose stratum cannot reach the minimum of contributing events in the geometry is
not sized: the test is underpowered there by construction, and that is recorded.

**Model choices, stated** (none is the protocol's; each is reported with the result):

1. A baseline window carries its event's roster and start time, for the family and site read.
2. Rosters come from the egg-host periods (``gcpsig.alternatives.egghosts``, the snapshot of
   2026-11-20 and its draft mapping): every egg with a period open at the event's start, which
   is an upper bound since end dates are mostly absent. The thinned geometry keeps, for each year,
   a random subset of that year's eggs of the size ``--network-size`` gives (the owner,
   2026-11-20: both geometries as cells).
3. Categories are assigned at random in the proportions :data:`CATEGORY_SPLIT`, fixed per
   geometry: the raters' coding does not exist yet.
4. **Every window carries a background of missingness** (the owner's decision of 2026-12-09,
   option 1): events and baselines, in every cell, each trial cell knocked out with probability
   ``b_cell`` and each egg silent for the window with probability ``b_outage``, kept on its
   roster, by §6.9.4's two arms' own mechanisms (:func:`draw_missing`, :func:`apply_missing`).
   Each window's background is its own, independent of every other's, drawn on its own stream
   (child 2 of the window's seed), so the arm's draws (child 1) and the trials' (child 0) do not
   move with it; an arm applies on top of it, a cell or egg either takes out being out. Outages
   are independent across windows too, though a real outage spans days: §4.5's pool reads
   criterion 4 "in any year of the event's own §4.3 set", so a main-set event's baselines lie on
   other days of its weekday, ±45 days of its day of the year, over 2000 to 2015, almost all in
   other years, where an egg's outage on the event's day says nothing of its state. The rates
   are the plan's (``background``, :func:`plan_model`), stated in every record, and have no
   default: what the archive's own gaps and outages are is not read before lock. The owner's
   gating background is ``(b_cell, b_outage) = (0.01, 0.01)`` for the whole lock-in run, both
   readings (decided 2026-12-09), written by the plan step's ``--background-cell`` and
   ``--background-outage``, which have no default; no value is set in code, and the lock-in
   driver refuses a plan that states none (``study1_battery_lockin.model_failure``).
   With a background, §6.9.4 runs in every cell, the null's included, on what production's
   ``timing_archive.from_window`` reads of each window, and its false positives enter the joint
   rate. *Until 2026-12-09 null windows carried no missingness and real ones did*: outside the
   arms every window's three data-handling metrics were zero, §6.9.4 read not supported by
   construction and was not run (:func:`artefact_free`), the joint rate held no §6.9.4 false
   positive, and the arms' power was measured against baselines with no missing data. A plan
   stating no background and no pool is read as that model, :data:`DESIGN_MODEL`, so every run
   recorded under it reproduces: at background ``(0, 0)`` and no arm, every candidate is
   matched and an event's ten baselines are the design runs' ten, draw for draw.
5. **Each event's baselines are matched by §4.5's data criteria** (the same decision), by
   production's own predicates (:func:`candidate_refusal`, :mod:`gcpsig.eventset.matching`):
   criterion 3 (active eggs within ±2), a complete τ-second sub-path, criterion 5 (coverage within
   a tenth, inclusive, exactly) and criterion 6 (complete-sub-path shares within a twentieth).
   Time of day, weekday and season hold by construction (choice 1). Candidates are drawn one at a
   time on the event's roster, each with its own background, and the first
   :data:`BASELINES_PER_EVENT` the criteria accept are kept, in candidate order: the candidates are
   independent, so that is a uniform draw from those accepted, as §4.5's is from its pool. The
   missing-data nulls are matched the same way, their arm on candidates and events alike.
6. **The pool is each event's own, read from production's matcher** (:func:`candidate_pools`):
   the plan step reads, for every planned window, §4.5's candidates by criteria 1, 2 and 4 on the
   event's own §4.3 set (:func:`gcpsig.eventset.matching.candidate_starts`), free of every
   registered window (:func:`~gcpsig.eventset.matching.registered_occupancy`), and keeps the most
   of them that do not overlap (:func:`~gcpsig.eventset.matching.capacity`). The candidates sit a
   minute apart, so about 24,000 starts hold about 1,800 disjoint windows on a main-set event;
   overlapping candidates share their seconds and their missingness, so the disjoint windows, not
   the starts, are the independent draws the harness models. An event's baselines are the first
   ten its candidates give that the data criteria accept, read until ten are kept or its pool is
   read through, so no event is refused for a pool its archive window holds. The data criteria
   (3, 5, 6, a complete sub-path and the bar) are not counted into the pool: they read a window's
   cells, which the harness draws and reads itself (choice 5), and the archive's are not read
   before lock. On the pinned registry snapshot the main set's 467 events hold 1,708 to 1,845
   (median 1,787) and the tuning set's 41 hold 72 to 231 (``docs/alternatives_diagnostics.md``
   2026-12-09). The capacity is read before the contrast's own baselines join the occupancy, so
   it can exceed what production's draw has left by the few baselines earlier events in the same
   band took.
7. **Admission and a short match, as production has them.** Every window is admitted as the
   archive run admits it before any test reads it (amendment 2026-12-09, fourth entry):
   an event window over §4.2's 30% null bar, or with no complete sub-path, takes its event out
   (``eventset.admission``; ``admit_windows`` sends the first to §4.2's separate stratum, which
   the battery does not read, ``battery_run.headline_events`` reading Test A's matches only), and
   a candidate over the bar is refused like one the criteria refuse. An event short of ten
   baselines keeps those it has and one with none leaves the contrast, as the archive run has it:
   "Fewer than ten are all used and flagged, and none leaves the window unmatched" (§4.5,
   ``eventset.matching``), and ``supervised.phase3.driver._with_baselines`` keeps "the windows with
   at least one baseline; the rest leave the contrast (§4.5, step 5)", whose matches the battery
   reads (``battery_run.headline_events``). Each record counts, per replicate, the events left
   out by each rule, those unmatched and those short, the events drawn and those that kept a full
   ten (``events_full``), and the candidates read and refused by reason (``windows``). The
   ``matching`` step (:func:`matching_shares`) records the same counts at each of a list of
   magnitudes on the power task's own replicates, with no view computed: the share of events that
   keep a full ten is what the outage arm's search top is re-derived from at the gating
   background (the owner's decision of 2026-12-09 on b3), by a rule the lock-in run applies and
   this harness does not set.

Seeds: :data:`SEED`, spread by ``SeedSequence([SEED, geometry, cell, replicate, event, window])``
so a replicate does not depend on the task that holds it, nor on the magnitude.

**The follow-up** (the owner's decisions of 2026-11-21, after the run above; fixed here before
any replicate). On :data:`FOLLOWUP_GEOMETRY`, the geometry §9.4's gates read since amendment
2026-11-21 (second entry), the base plan's geometries kept whole so every seed is the same:

- *The curve* (decision 2): §6.9.1's three family cells and §6.9.3's category cell at each of
  :data:`FOLLOWUP_MULTIPLES` times the sized magnitude, :data:`CURVE_REPLICATES` replicates a
  point, on the base cell's draws. Each replicate also records every pair's Δ and bootstrap
  interval and the injected stratum's own Test A (:func:`target_test_a`, B =
  :data:`TARGET_B`), so the shortfall can be read as the stratum's (its own Test A misses the
  effect too) or the contrast's (it finds it, and the pairs' intervals do not).
- *The missing-data nulls* (decision 3): §6.9.4's two arms, each at :data:`NULL_MISSING_RATES`,
  applied alike to events and baselines with nothing injected, :data:`NULL_MISSING_REPLICATES`
  replicates a rate. A baseline the arm leaves no complete sub-path is left out, as matching
  would; an event, as admission would. (Under a matched model, model choice 5, each event's
  baselines are matched by §4.5's criteria, the arm on its candidates as on it.)

The lines, fixed before replicates:

1. *Common draws.* Every ×1 replicate equals the base run's on every key both carry but the
   processor time (:func:`crn_check`). A failure stops the reading until it is explained.
2. *§6.9.4's level.* On each missing-data null, its rejections pass a one-sided exact binomial
   test against Binomial(n, 0.05) at :data:`LEVEL_TAIL`.
3. *The joint rate with §6.9.4 live.* Each null's rate of a mechanism named, against §9.4's
   target of :data:`JOINT_FP_TARGET`.
4. *The curve.* Reported, with no line: the multiple where power reaches 0.80 by §6.8.7's rule
   for ρ* (:func:`crossing`), or none on the grid; the same for the stratum's own Test A; and
   whether the curve is monotone by §6.8's rule. It is the input to the owner's choice between
   demoting the test and re-sizing its injection.

**The replication** (the owner's decision of 2026-11-22, fixed here before any replicate). At
2,000 resamples §6.9.4 rejected 0.0645 of the outage null at 0.01 against line 2's 0.05, upper
tail 0.002, with no mechanism found (``docs/alternatives_diagnostics.md`` 2026-11-22, second
entry). The three outage nulls run 2,000 more each, at replicate numbers 2,000 to 3,999: new
seeds under the same scheme, independent of the first 2,000, which stand as recorded. The
reading: if the fresh 2,000 of the outage null at 0.01 pass line 2, the excess is read as not
replicated; if they fail it, as replicated, and §6.9.4's level under light outage goes to the
owner as a calibration finding. The other two rates' fresh 2,000 and all three's 4,000 are
reported beside it.

Usage::

    plan     --registry R (--egghosts LOCKED | --snapshot S) --raster G --network-size Y
             --background-cell B --background-outage O --out plan.json
    size     --plan plan.json --geometry g --cell c --out sized/      (one sizing search)
    task     --plan plan.json --sized sized/ --task k --out records/   (one block of replicates)
    compose  --plan plan.json --sized sized/ --records records/ --out battery.json
    followup --plan plan.json --out plan_followup.json               (the follow-up's plan)
    followup --plan plan.json --part nulls --null-replicates 2000 --out plan_nulls.json
    followup --plan plan.json --part nulls --null-replicates 4000 --null-kinds missing_null_outage
             --out plan_outage.json                                   (the replication)
    resize   --plan plan.json --out plan_resize.json    (the cells re-sized on the headline)
    compose  --plan plan_followup.json --sized sized/ --records records/ --base-records base/
             --out followup.json
    matching --plan plan.json --geometry g --cell c --magnitudes m1 m2 … --replicates n
             [--first r] --out matching.json (each magnitude's events kept with ten baselines;
                                              the lock-in's outage ladder, one replicate a file)

References
----------
- ``docs/pre_registration.md`` §9.4, §6.9.1-§6.9.4, §7.7, §9.2 (the threshold), §10.
- ``docs/amendments.md`` 2026-11-20, second to fourth entries (rule 4, the egg-host file and
  §6.9.2's unit, HC3).
- ``docs/alternatives_diagnostics.md`` 2026-11-21 (the record of the run) and
  ``docs/simulation_assumptions_register.md`` R28.
- ``docs/amendments.md`` 2026-11-21, second and third entries (the gating geometry; a slope with
  no interval).
- The owner's decision of 2026-12-09, option 1: background missingness in every window and §4.5's
  matching in the harness, for power and nulls alike, measured in the lock-in run (model choices
  4 to 7); and amendment 2026-12-09, fourth entry (question 19 (a)): every window admitted as
  the archive run admits it, §4.2's null bar included (``docs/drafts/amendments_2026-12-09_D.md``,
  branch ``s1-amend-drafts-final``).
- ``docs/alternatives_diagnostics.md`` 2026-12-09: the pool's derivation, the byte-identity of the
  design runs' model, and the price.
- Amendment 2026-12-09, fifth entry (the per-cell arm's range, (0, 0.08]) and its eleventh entry
(the outage arm's
  central top, computed at lock-in from this harness's matching: :func:`read_outage_ladder`),
  decided 2026-12-09 (``docs/drafts/amendments_2026-12-09_D.md``, branch ``s1-amend-drafts-final``).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import multiprocessing
import resource
import statistics
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import Executor, ProcessPoolExecutor
from dataclasses import dataclass, field, fields
from datetime import UTC, date, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any, Final, Literal, TypeVar

import numpy as np
import numpy.typing as npt

import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.device_family as df
import gcpsig.alternatives.event_category as ec
import gcpsig.alternatives.population_density as pd_
import gcpsig.alternatives.timing_archive as ta
from gcpsig.alternatives import stratified
from gcpsig.alternatives.attribution import (
    Coordinate,
)
from gcpsig.alternatives.egghosts import EggSite
from gcpsig.alternatives.stratified import StratumContrast, stratum_mmd2
from gcpsig.controls.runners._verdict import start_state, unmoved
from gcpsig.controls.runners.event_set_calibration import (
    fast_linear_level_permutation_test,
    wilson_ci,
)
from gcpsig.eventset import admission as adm
from gcpsig.eventset import matching
from gcpsig.eventset.index import WindowCells
from gcpsig.mmd import linear_mmd_squared
from gcpsig.mmd.permutation import _resolve_rng
from gcpsig.paths.features import (
    N_CHANNELS,
    SUBPATH_TAU_HEADLINE,
)
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    feature_form_echo,
    require_feature_form,
)
from gcpsig.paths.signature import HEADLINE_DEPTH, _level_offsets
from gcpsig.paths.window import Window

F64 = npt.NDArray[np.float64]
_T = TypeVar("_T")

SEED: Final[int] = 2026112030
#: The levels a record reads every primary test at: §9.4's α and §7.7's fallback α/4
#: (amendment 2026-11-30, second entry), so the fallback's power and joint rate are read off the
#: same replicates.
LEVELS: Final[tuple[float, float]] = be.LEVELS
T_SECONDS: Final[int] = 900
TAU: Final[int] = SUBPATH_TAU_HEADLINE
DEPTH: Final[int] = HEADLINE_DEPTH
#: §9.1's provisional selection, the c §9.2's threshold was read at (pre_registration §9.1).
C_PHI: Final[float] = 0.5
#: §9.2 (c), provisional pre-lock: the median set-level MMD² at ρ* (pre_registration §9.2).
THRESHOLD: Final[float] = 2.59e-4
#: §9.2 (b), provisional pre-lock.
RHO_STAR: Final[float] = 4.11e-4
BASELINES_PER_EVENT: Final[int] = 10
#: Each geometry's sample set, whose §4.3 span its events' candidates lie in (model choice 6).
GEOMETRY_SETS: Final[Mapping[str, str]] = {
    "tuning": "tuning",
    "main_upper": "main",
    "main_thinned": "main",
}
#: §9.4's gate geometry thins each year's rosters "at random, year by year, to at most 65 eggs, the
#: late-era network size of §6.8.7": the size every main-set year is thinned to, which the battery
#: lock-in holds a real lock's plan to (``scripts/study1_battery_lockin.py``, review round 10, K3).
NETWORK_SIZE: Final[int] = 65
#: The values a step reads, set from the plan it runs under when it starts (:func:`configure`):
#: the calibration's c, §9.2's threshold and the seed every draw is spread from. A design plan
#: holds the constants above, so it runs as it ran; §9.4's lock-in plan
#: (``scripts/study1_battery_lockin.py``) holds the locked values and ``RNG_SEED``.
RUN: dict[str, float] = {"c_phi": C_PHI, "threshold": THRESHOLD, "seed": SEED}
#: The form the §5.1 feature is computed in (amendment 2026-12-10, sixth entry), set from the plan
#: by :func:`configure`. A design plan states none and runs through iisignature, as it ran; §9.4's
#: lock-in plan states the polynomial form (``battery_lockin.FEATURE_FORM``), and every row it
#: writes states the form and the map's digest (:func:`run_block`).
FEATURE: dict[str, str] = {"form": FEATURE_FORM_IISIGNATURE}


def configure(plan: Mapping[str, Any]) -> None:
    """Set :data:`RUN` from ``plan``'s ``c_phi``, ``threshold`` and ``seed``, or the constants.

    The plan's ``outage_top``, the outage arm's central top the lock-in run computed, is set too
    (``OUTAGE``); a plan stating none leaves none. So is its ``feature_form`` (:data:`FEATURE`);
    a plan stating none runs through iisignature.

    Raises
    ------
    ValueError
        If the plan's ``outage_top`` is not a rung of :data:`OUTAGE_LADDER`, or its
        ``feature_form`` is not one of the two.
    """
    FEATURE["form"] = require_feature_form(str(plan.get("feature_form", FEATURE_FORM_IISIGNATURE)))
    RUN["c_phi"] = float(plan.get("c_phi", C_PHI))
    RUN["threshold"] = float(plan.get("threshold", THRESHOLD))
    RUN["seed"] = int(plan.get("seed", SEED))
    top = plan.get("outage_top")
    if top is not None and top not in OUTAGE_LADDER:
        raise ValueError(f"the plan's outage_top {top!r} is not a rung of {OUTAGE_LADDER}")
    OUTAGE["top"] = None if top is None else float(top)


SIZING_REPLICATES: Final[int] = 100
#: The first sizing replicate's number: above every power replicate's.
SIZING_BASE: Final[int] = 1_000_000
#: The search stops within this relative distance of the threshold, or after the steps.
SIZING_TOLERANCE: Final[float] = 0.03
SIZING_STEPS: Final[int] = 14
#: B_bs, §6.9.1's and §6.9.3's paired bootstrap resamples (Appendix A), read where the archive run
#: reads it (:data:`gcpsig.alternatives.battery_run.B_BS`).
N_BOOT: Final[int] = stratified.N_BOOT
B_TIMING: Final[int] = 10_000
#: The permutations of a curve cell's diagnostic: its injected stratum's own Test A.
TARGET_B: Final[int] = 10_000
#: §6.9.3's categories, in proportions: thirds (model choice 3).
CATEGORY_SPLIT: Final[Mapping[str, float]] = dict.fromkeys(ec.CATEGORIES, 1.0 / 3.0)
#: The bootstrap's four readings; the first is the text's, the verdict's.
READINGS: Final[tuple[tuple[str, bool], ...]] = be.READINGS
#: The radii §6.9.2 reports, and the one its verdict and the population injection read.
RADII_KM: Final[tuple[float, ...]] = pd_.ROBUSTNESS_RADII_KM
_TRIAL_MEAN, _TRIAL_SD = 100.0, math.sqrt(50.0)


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EventSpec:
    """One event of a geometry: its roster, each egg's family and site, and its category."""

    event_id: int
    t_start: datetime
    eggs: tuple[int, ...]
    families: tuple[str, ...]
    units: tuple[EggSite | None, ...]
    category: str


@dataclass(frozen=True)
class Geometry:
    """A geometry's events, and each unit's log₁₀ population by radius."""

    name: str
    events: tuple[EventSpec, ...]
    #: Radius (km) → unit → log₁₀ population within it; a unit with nobody within is absent.
    log_population: Mapping[float, Mapping[EggSite, float]]

    def family_of(self) -> df.FamilyOf:
        """§6.9.1's lookup for this geometry: an egg's family at an event's start."""
        table = {
            (egg, e.t_start): family
            for e in self.events
            for egg, family in zip(e.eggs, e.families, strict=True)
        }
        return lambda egg, when: table.get((egg, when), df.OTHER)

    def site_of(self) -> pd_.SiteOf:
        """§6.9.2's lookup for this geometry: an egg's unit at an event's start."""
        table = {
            (egg, e.t_start): unit
            for e in self.events
            for egg, unit in zip(e.eggs, e.units, strict=True)
        }
        return lambda egg, when: table.get((egg, when))


@dataclass(frozen=True)
class Cell:
    """One injection: its kind, the stratum it targets, and a follow-up's scale, if any.

    ``multiple`` scales a sized injection's magnitude (the follow-up's curve, ``~x2``); ``rate``
    is a missing-data null's fixed rate (``~r0.05``). A cell with either draws its base cell's
    numbers, so a curve's points share every draw (common random numbers).
    """

    kind: str
    stratum: str | None = None
    multiple: float | None = None
    rate: float | None = None

    @property
    def base(self) -> Cell:
        """The cell without its scale: the one whose seeds and sized magnitude it reads."""
        return Cell(self.kind, self.stratum)

    @property
    def name(self) -> str:
        """The cell's name, as ``kind``, ``kind:stratum``, and ``~x<k>`` or ``~r<rate>``."""
        out = self.kind if self.stratum is None else f"{self.kind}:{self.stratum}"
        if self.multiple is not None:
            out += f"~x{self.multiple:g}"
        if self.rate is not None:
            out += f"~r{self.rate:g}"
        return out

    @staticmethod
    def parse(name: str) -> Cell:
        """Read a cell's name back."""
        head, _, scale = name.partition("~")
        kind, _, stratum = head.partition(":")
        multiple = float(scale[1:]) if scale.startswith("x") else None
        rate = float(scale[1:]) if scale.startswith("r") else None
        return Cell(kind, stratum or None, multiple, rate)


CELL_KINDS: Final[tuple[str, ...]] = (
    "null",
    "family",
    "population",
    "category",
    "missing_cell",
    "missing_outage",
)
#: The follow-up's missing-data nulls: §6.9.4's two arms at one rate in events and baselines
#: alike, nothing injected (the owner's decision of 2026-11-21). Their seed slots follow the
#: original cells', which keep theirs.
NULL_MISSING_KINDS: Final[tuple[str, ...]] = ("missing_null_cell", "missing_null_outage")
#: Which of §6.9.4's arms each missing-data kind applies.
ARM: Final[Mapping[str, str]] = {
    "missing_cell": "cell",
    "missing_outage": "outage",
    "missing_null_cell": "cell",
    "missing_null_outage": "outage",
}


#: What every baseline's trials are drawn under: the binomial null, whatever the cell.
NULL_CELL: Final[Cell] = Cell("null")


def cells() -> tuple[Cell, ...]:
    """Return every cell: the null, one per family, the population, one category, two arms.

    The categories are split in thirds at random (model choice 3), so they are exchangeable and
    one category's cell stands for all three.
    """
    return (
        Cell("null"),
        *(Cell("family", f) for f in df.FAMILIES),
        Cell("population"),
        Cell("category", "diffuse_onset"),
        Cell("missing_cell"),
        Cell("missing_outage"),
    )


#: §6.9.3's other categories as power cells of their own, for §9.4's lock-in run (amendment
#: 2026-12-04: a power cell per category). The design runs had ``diffuse_onset`` stand for all three.
EXTRA_CATEGORY_CELLS: Final[tuple[Cell, ...]] = tuple(
    Cell("category", c) for c in ec.CATEGORIES if c != "diffuse_onset"
)


def cell_slot(cell: Cell) -> int:
    """Return the seed's cell coordinate: its base cell's place in :func:`cells`.

    A follow-up's missing-data null takes a place after them, and §9.4's extra category cells after
    those, so no original cell's moves.
    """
    names = [
        *(c.name for c in cells()),
        *NULL_MISSING_KINDS,
        *(c.name for c in EXTRA_CATEGORY_CELLS),
    ]
    return names.index(cell.base.name)


def assign_categories(event_ids: Sequence[int], seed: int) -> dict[int, str]:
    """Assign each event a category, in :data:`CATEGORY_SPLIT`'s proportions, at random.

    The counts are the proportions times the events, rounded down, with the remainder given in
    the categories' order.
    """
    n = len(event_ids)
    counts = {c: math.floor(p * n) for c, p in CATEGORY_SPLIT.items()}
    for c in list(CATEGORY_SPLIT)[: n - sum(counts.values())]:
        counts[c] += 1
    labels = [c for c, k in counts.items() for _ in range(k)]
    order = np.random.default_rng(seed).permutation(n)
    return {event_ids[int(i)]: labels[j] for j, i in enumerate(order)}


def thin_rosters(
    rosters: Mapping[int, tuple[int, ...]],
    years: Mapping[int, int],
    sizes: Mapping[int, int],
    seed: int,
) -> dict[int, tuple[int, ...]]:
    """Keep, for each year, a random subset of that year's eggs of the size ``sizes`` gives.

    A year's eggs are those on any of its events' rosters. A year with no size, or with fewer
    eggs than its size, keeps them all. An event keeps the eggs of its roster in its year's
    subset.
    """
    by_year: dict[int, set[int]] = {}
    for event, roster in rosters.items():
        by_year.setdefault(years[event], set()).update(roster)
    rng = np.random.default_rng(seed)
    kept: dict[int, set[int]] = {}
    for year in sorted(by_year):
        eggs = sorted(by_year[year])
        size = sizes.get(year)
        if size is None or size >= len(eggs):
            kept[year] = set(eggs)
        else:
            kept[year] = {eggs[int(i)] for i in rng.choice(len(eggs), size=size, replace=False)}
    return {e: tuple(g for g in roster if g in kept[years[e]]) for e, roster in rosters.items()}


# ---------------------------------------------------------------------------
# The windows' missingness, their admission and the baselines' match
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Background:
    """The missingness every window of a replicate carries, in every cell (model choice 4).

    Each trial cell is knocked out with probability ``cell``, and each egg is silent for the whole
    window with probability ``outage`` and kept on its roster: §6.9.4's two arms' own mechanisms
    (:func:`draw_missing`), drawn on each window's own stream. ``(0, 0)`` draws nothing.

    Raises
    ------
    ValueError
        If a rate is not a float in [0, 1).
    """

    cell: float = 0.0
    outage: float = 0.0

    def __post_init__(self) -> None:
        """Refuse a rate that is not a probability below one."""
        for name in ("cell", "outage"):
            value = getattr(self, name)
            if type(value) is not float or not 0.0 <= value < 1.0:
                raise ValueError(
                    f"the background's {name} rate is a float in [0, 1); got {value!r}"
                )

    @property
    def drawn(self) -> bool:
        """Whether any window carries missingness: ``(0, 0)`` leaves every window complete."""
        return self.cell > 0.0 or self.outage > 0.0

    def to_json(self) -> dict[str, float]:
        """Return the background as a plan and a record state it."""
        return {"cell": self.cell, "outage": self.outage}

    @staticmethod
    def from_json(raw: Any) -> Background:
        """Read a background back: exactly ``cell`` and ``outage``, each a number.

        Raises
        ------
        ValueError
            If ``raw`` is not that, or a rate is out of range.
        """
        if not isinstance(raw, Mapping) or set(raw) != {"cell", "outage"}:
            raise ValueError(f"a background states its cell and outage rates; got {raw!r}")
        rates = []
        for name in ("cell", "outage"):
            value = raw[name]
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError(f"the background's {name} rate is a number; got {value!r}")
            rates.append(float(value))
        return Background(*rates)


#: The design runs' background: none, every window complete.
NO_BACKGROUND: Final[Background] = Background()


@dataclass(frozen=True)
class Model:
    """What a plan's windows are drawn under: their background, and the baselines' candidate pools.

    ``pools`` is ``None`` for the design runs' model (2026-11-20 to 2026-12-08): an event's ten
    baselines are its first ten draws, matched on nothing. Given, it holds each sample set's events'
    pools (:func:`candidate_pools`), and each event's baselines are the first
    :data:`BASELINES_PER_EVENT` of its pool's candidates that §4.5's data criteria accept against
    it (:func:`candidate_refusal`; the owner's decision of 2026-12-09, option 1).
    """

    background: Background = NO_BACKGROUND
    pools: Mapping[str, Mapping[int, int]] | None = None

    def pool(self, geometry: str, event_id: int) -> int:
        """Return an event's pool: the candidates its baselines are read from (model choice 6).

        Raises
        ------
        ValueError
            If the model matches nothing, or holds no pool for the event.
        """
        if self.pools is None:
            raise ValueError("the design runs' model matches no baseline, so it has no pool")
        try:
            return self.pools[GEOMETRY_SETS[geometry]][event_id]
        except KeyError:
            raise ValueError(f"no candidate pool for event {event_id} of {geometry}") from None


#: The design runs' model: no background, ten unmatched baselines. A plan that states neither key
#: reads it, so every recorded run reproduces; §9.4's lock-in refuses such a plan
#: (``scripts/study1_battery_lockin.py``).
DESIGN_MODEL: Final[Model] = Model()


def plan_model(plan: Mapping[str, Any]) -> Model:
    """Return the model a plan's windows are drawn under: ``background`` and ``candidate_pools``.

    A plan stating neither is a design run's, and reads :data:`DESIGN_MODEL`. A plan states both
    or neither: the background without the match would compare event windows with baselines §4.5
    never pairs, and the match without the background would match against complete candidates.
    The pools are each sample set's events' (:func:`candidate_pools`), as JSON writes them: event
    ids as strings.

    Raises
    ------
    ValueError
        If a plan states one key and not the other, the background does not read
        (:meth:`Background.from_json`), or the pools are not each of :data:`GEOMETRY_SETS`' sample
        sets' events' non-negative integer pools.
    """
    stated = ("background" in plan, "candidate_pools" in plan)
    if not any(stated):
        return DESIGN_MODEL
    if not all(stated):
        raise ValueError(
            "a plan states its background and its candidate pools together; this one states "
            + ("only the background" if stated[0] else "only the candidate pools")
        )
    raw = plan["candidate_pools"]
    sets = set(GEOMETRY_SETS.values())
    if not isinstance(raw, Mapping) or set(raw) != sets:
        raise ValueError(f"the candidate pools are the sample sets {sorted(sets)}'; got {raw!r}")
    pools: dict[str, dict[int, int]] = {}
    for name in sorted(sets):
        if not isinstance(raw[name], Mapping):
            raise ValueError(f"the {name} set's pools map event ids to pools; got {raw[name]!r}")
        pools[name] = {}
        for key, n in raw[name].items():
            if type(n) is not int or n < 0:
                raise ValueError(f"event {key}'s pool is a non-negative integer; got {n!r}")
            pools[name][int(key)] = n
    return Model(Background.from_json(plan["background"]), pools)


def model_entries(model: Model) -> dict[str, Any]:
    """Return the keys a plan states its model by; none for the design's."""
    if model.pools is None:
        return {}
    return {
        "background": model.background.to_json(),
        "candidate_pools": {
            name: {str(e): n for e, n in sorted(events.items())}
            for name, events in sorted(model.pools.items())
        },
    }


def record_entries(model: Model) -> dict[str, Any]:
    """Return the keys each record states its model by: the background, the pools by sha256.

    A record names the pools by digest, not whole: they are about 500 numbers, and a lock run
    writes some 60,000 records. None for the design's model, whose rows carry no such key.
    """
    entries = model_entries(model)
    if not entries:
        return {}
    pools = json.dumps(entries["candidate_pools"], sort_keys=True).encode()
    return {
        "background": entries["background"],
        "candidate_pools_sha256": hashlib.sha256(pools).hexdigest(),
    }


Mask = tuple[npt.NDArray[np.bool_], npt.NDArray[np.bool_]]


def draw_missing(
    shape: tuple[int, ...], *, cell: float, outage: float, seq: np.random.SeedSequence
) -> Mask:
    """Draw §6.9.4's two mechanisms on a window's whole roster: its silent eggs, its knocked cells.

    ``shape`` is the window's ``(seconds, roster eggs)``. Each egg is silent with probability
    ``outage`` and each cell knocked out with probability ``cell``; the uniform draws are taken
    whatever the rates, the eggs' first, so a draw does not depend on the rates.
    """
    rng = np.random.default_rng(seq)
    # A tuple size selects numpy's ndarray overload; the scalar form is typed float.
    silent = rng.random((shape[1],)) < outage
    knock = rng.random(shape) < cell
    return silent, knock


def apply_missing(
    window: Window, silent: npt.NDArray[np.bool_], knock: npt.NDArray[np.bool_]
) -> Window:
    """Return a complete window with ``silent``'s eggs and ``knock``'s cells taken out of it.

    A silent egg leaves the window's eggs and stays on its roster, and a knocked cell is null: so
    Test A sees the missingness, and §6.9.4 reads it through production's
    ``timing_archive.from_window``.
    """
    keep = ~silent
    valid = ~knock[:, keep]
    sums = np.where(valid, window.trial_sums[:, keep], np.nan).astype(np.float32)
    return Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=tuple(e for e, k in zip(window.egg_ids, keep, strict=True) if k),
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=window.roster_egg_ids,
    )


def arm_missing(
    shape: tuple[int, ...], cell: Cell, rate: float, seq: np.random.SeedSequence
) -> Mask:
    """Draw ``cell``'s §6.9.4 arm at ``rate`` on a window's whole roster (:func:`draw_missing`)."""
    arm = ARM[cell.kind]
    return draw_missing(
        shape,
        cell=rate if arm == "cell" else 0.0,
        outage=rate if arm == "outage" else 0.0,
        seq=seq,
    )


def window_missing(
    shape: tuple[int, ...],
    cell: Cell,
    magnitude: float,
    *,
    arm_seq: np.random.SeedSequence | None,
    background: Background,
    background_seq: np.random.SeedSequence,
) -> Mask | None:
    """Return a window's missingness: its cell's arm where ``arm_seq`` is given, and the background.

    The arm is drawn as :func:`mask_window` draws it, at ``magnitude``; the background on
    ``background_seq``, its own stream, on the same whole-roster shape, so neither moves the
    other's draws or the trials' (common random numbers). A cell or egg either takes out is out.
    ``None`` where the window carries neither, so it is left complete as it is drawn.
    """
    parts: list[Mask] = []
    if arm_seq is not None:
        parts.append(arm_missing(shape, cell, magnitude, arm_seq))
    if background.drawn:
        parts.append(
            draw_missing(shape, cell=background.cell, outage=background.outage, seq=background_seq)
        )
    if not parts:
        return None
    silent, knock = parts[0]
    for more_silent, more_knock in parts[1:]:
        silent, knock = silent | more_silent, knock | more_knock
    return silent, knock


def window_cells(window: Window) -> WindowCells:
    """Return a window's cells as the archive index reads a window's (``ArchiveIndex.window``).

    Its active eggs are those with a valid trial in it, ascending; its valid cells are counted;
    and a second is reported where an egg reports (:meth:`gcpsig.paths.window.Window.
    reported_seconds`). §4.2's bar, §5.1's sub-path and §4.5's criteria read these.
    """
    valid = window.valid_mask
    reporting: npt.NDArray[np.bool_] = np.asarray(valid.any(axis=0), dtype=bool)
    active = tuple(
        sorted(e for e, any_valid in zip(window.egg_ids, reporting, strict=True) if any_valid)
    )
    return WindowCells(
        duration_seconds=window.duration_seconds,
        active_egg_ids=active,
        valid_cells=int(np.count_nonzero(valid)),
        reported=window.reported_seconds(),
    )


def admission_refusal(window: Window) -> adm.AdmissionRule | None:
    """Return why the archive run's admission leaves a window out, or ``None`` where it keeps it.

    §4.2's null bar, then §5.1's complete sub-path at τ, read on the window's cells by production's
    own predicates (:func:`gcpsig.eventset.admission.exceeds_null_bar`,
    :func:`~gcpsig.eventset.admission.has_complete_subpath`), as ``admit_windows`` reads an event's
    window (amendment 2026-12-09, fourth entry).
    """
    cells = window_cells(window)
    if adm.exceeds_null_bar(cells):
        return "null_fraction"
    if not adm.has_complete_subpath(cells, TAU):
        return "no_complete_subpath"
    return None


@dataclass(frozen=True)
class MatchTarget:
    """What §4.5's data criteria read off the window being matched: its eggs, coverage, shares."""

    eggs: int
    coverage: Fraction
    shares: tuple[Fraction, ...]


def match_target(cells: WindowCells) -> MatchTarget:
    """Return an event window's data criteria, as ``matching.match_window`` reads its target's."""
    return MatchTarget(
        len(cells.active_egg_ids),
        matching.coverage_fraction(cells),
        matching.complete_shares(cells),
    )


#: Why a candidate is refused, in the order :func:`candidate_refusal` reads the reasons.
REFUSALS: Final[tuple[str, ...]] = (
    "null_fraction",
    "criterion_3",
    "no_complete_subpath",
    "criterion_5",
    "criterion_6",
)


def candidate_refusal(target: MatchTarget, cells: WindowCells) -> str | None:
    """Return the first reason a candidate is not one of the event's baselines, or ``None``.

    §4.2's null bar first, as amendment 2026-12-09 (fourth entry) admits a baseline; then
    §4.5's data criteria in :func:`gcpsig.eventset.matching.match_window`'s order, each by its
    predicate there: criterion 3 (active eggs within ±2), a complete τ-second sub-path, criterion 5
    (coverage within a tenth, exactly) and criterion 6 (the complete-sub-path shares within a
    twentieth). The
    criteria of time of day, weekday and season hold by construction, every candidate carrying its
    event's start (model choice 1).
    """
    if adm.exceeds_null_bar(cells):
        return "null_fraction"
    if not matching.active_eggs_match(target.eggs, len(cells.active_egg_ids)):
        return "criterion_3"
    if not matching._has_complete_subpath(cells, TAU):
        return "no_complete_subpath"
    if not matching._coverage_matches(matching.coverage_fraction(cells), target.coverage):
        return "criterion_5"
    if not matching._shares_match(matching.complete_shares(cells), target.shares):
        return "criterion_6"
    return None


def _no_windows() -> dict[str, Any]:
    return {
        "events": 0,
        "events_full": 0,
        "events_null_fraction": 0,
        "events_no_complete_subpath": 0,
        "events_unmatched": 0,
        "events_short": 0,
        "candidates_read": 0,
        "candidates_refused": dict.fromkeys(REFUSALS, 0),
    }


@dataclass
class ReplicateData(be.BatteryData):
    """What a replicate's battery reads, and, under a matched model, how its windows were drawn.

    The battery's data is the shared battery's (:class:`gcpsig.alternatives.battery_eval.
    BatteryData`).
    ``windows`` counts the events drawn and those that kept a full set of ten matched baselines
    (``events_full``: the share an arm's search top is read from, the owner's decision of
    2026-12-09 on b3), the events the admission left out by its rule (§4.2's bar, §5.1's
    sub-path), those no candidate matched (left out, §4.5 step 5) and those short of ten (kept with
    the baselines they have, §4.5), and the candidates read and refused by reason
    (:data:`REFUSALS`).
    """

    windows: dict[str, Any] = field(default_factory=_no_windows)


def new_replicate_data() -> ReplicateData:
    """Return an empty replicate: the shared battery's empty set, and no window counted."""
    base = be.new_battery_data()
    return ReplicateData(**{f.name: getattr(base, f.name) for f in fields(base)})


# ---------------------------------------------------------------------------
# One replicate
# ---------------------------------------------------------------------------


def _seed(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([int(RUN["seed"]), *parts])


def _child(seq: np.random.SeedSequence, index: int) -> np.random.SeedSequence:
    """Return ``seq``'s child ``index`` without advancing it, as ``spawn`` would.

    ``SeedSequence.spawn`` counts the children it has given, so a second call on one object
    draws new ones. This derives the child from the spawn key alone, so a function given the same
    sequence twice draws the same numbers.
    """
    return np.random.SeedSequence(
        seq.entropy, spawn_key=(*seq.spawn_key, index), pool_size=seq.pool_size
    )


def event_trials(
    spec: EventSpec,
    cell: Cell,
    magnitude: float,
    x100: Sequence[float],
    seq: np.random.SeedSequence,
    t_seconds: int = T_SECONDS,
) -> npt.NDArray[np.float32]:
    """Draw an event window's trial sums under the cell's injection at ``magnitude``.

    ``x100`` is each egg's log₁₀ population within 100 km, 0 where it has none. Every stream is
    drawn whatever the magnitude, so a replicate's draws do not depend on it.
    """
    n = len(spec.eggs)
    binomial, gaussian, common = (np.random.default_rng(_child(seq, i)) for i in range(3))
    sums = binomial.binomial(200, 0.5, size=(t_seconds, n)).astype(np.float32)
    eps = gaussian.standard_normal((t_seconds, n))
    shared = common.standard_normal((t_seconds, 1))
    if cell.kind == "family":
        cols = np.asarray([f == cell.stratum for f in spec.families], dtype=bool)
        z = math.sqrt(1.0 + magnitude) * eps[:, cols]
        sums[:, cols] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
    elif cell.kind == "population":
        x = np.asarray(x100, dtype=np.float64)
        cols = x > 0.0
        z = np.sqrt(1.0 + magnitude * x[cols]) * eps[:, cols]
        sums[:, cols] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
    elif cell.kind == "category" and spec.category == cell.stratum:
        z = math.sqrt(magnitude) * shared + math.sqrt(1.0 - magnitude) * eps
        sums[:, :] = (_TRIAL_MEAN + _TRIAL_SD * z).astype(np.float32)
    return sums


def make_window(
    spec: EventSpec, sums: npt.NDArray[np.float32], t_seconds: int = T_SECONDS
) -> Window:
    """Wrap trial sums as the event's all-valid window, its roster the event's."""
    valid = np.ones(sums.shape, dtype=bool)
    return Window(
        t_start=spec.t_start,
        duration_seconds=t_seconds,
        egg_ids=spec.eggs,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=spec.eggs,
    )


def mask_window(window: Window, cell: Cell, rate: float, seq: np.random.SeedSequence) -> Window:
    """Apply §6.9.4's arm to an event window: knocked-out cells, or silent eggs kept on roster.

    The arms are ``timing_archive.inject_event_correlated_missingness``'s, applied to the
    ``Window`` so Test A reads them too. The uniform draws are taken whatever the rate
    (:func:`draw_missing`, :func:`apply_missing`, the mechanisms the background reuses).
    """
    return apply_missing(window, *arm_missing(window.trial_sums.shape, cell, rate, seq))


def simulate(
    geometry: Geometry,
    geometry_slot: int,
    cell: Cell,
    magnitude: float,
    replicate: int,
    *,
    views: frozenset[str] = frozenset({"network", "families", "squares", "artefacts"}),
    t_seconds: int = T_SECONDS,
    min_family_eggs: int = df.MIN_FAMILY_EGGS,
    model: Model = DESIGN_MODEL,
) -> ReplicateData:
    """Draw one replicate under ``model`` and keep what ``views`` names, one event at a time.

    ``min_family_eggs`` is §6.9.1's eggs a family an event, raised by §9.4's ladder (amendment
    2026-11-30, second entry). Window ``w`` of event ``k`` draws on ``SeedSequence([seed,
    geometry, cell, replicate, k, w])``: its trials on its child 0, its arm on child 1 and its
    background on child 2, so neither the arm's draws nor the trials move with the background.
    The event is window 0, and its baselines' candidates windows 1, 2, …: under the design runs'
    model the first ten, matched on nothing; under a matched model, as many as it takes, up to
    the pool (:func:`_matched_baselines`).

    Every window is admitted as the archive run admits it before any test reads it (amendment
    2026-12-09, fourth entry): an event window over §4.2's null bar or with no complete
    sub-path takes its event out (:func:`admission_refusal`), and a baseline so refused is no
    baseline. An event left no baseline has nothing to be contrasted with and leaves too (§4.5,
    step 5); one short of ten keeps the baselines it has (§4.5).
    """
    family_of = geometry.family_of()
    x_map = geometry.log_population.get(100.0, {})
    data = new_replicate_data()
    slot = cell_slot(cell)
    for k, spec in enumerate(geometry.events):
        x100 = [x_map.get(u, 0.0) if u is not None else 0.0 for u in spec.units]

        def seq_of(w: int, k: int = k) -> np.random.SeedSequence:
            return _seed(geometry_slot, slot, replicate, k, w)

        shape = (t_seconds, len(spec.eggs))
        first = seq_of(0)
        event = _draw(
            spec,
            cell,
            magnitude,
            x100,
            first,
            _missing(first, shape, cell, magnitude, cell.kind in ARM, model),
            t_seconds,
        )
        if model.pools is None:
            # The design runs' draw: ten baselines, the event's admission read after them, so
            # their counts are as those runs recorded them.
            drawn = []
            for w in range(1, 1 + BASELINES_PER_EVENT):
                seq = seq_of(w)
                missing = _missing(
                    seq, shape, cell, magnitude, cell.kind in NULL_MISSING_KINDS, model
                )
                drawn.append(_draw(spec, NULL_CELL, 0.0, x100, seq, missing, t_seconds))
            baselines = [b for b in drawn if admission_refusal(b) is None]
            data.baselines_dropped += len(drawn) - len(baselines)
            if admission_refusal(event) is not None or not baselines:
                data.dropped.append(spec.event_id)
                continue
        else:
            data.windows["events"] += 1
            refused = admission_refusal(event)
            if refused is not None:
                # The archive run admits an event's window before it matches it (admit_windows):
                # one over §4.2's bar goes to the null-trial stratum, one with no sub-path out.
                data.dropped.append(spec.event_id)
                data.windows[f"events_{refused}"] += 1
                continue
            baselines = _matched_baselines(
                spec,
                cell,
                magnitude,
                x100,
                seq_of,
                event,
                model,
                t_seconds,
                data.windows,
                pool=model.pool(geometry.name, spec.event_id),
            )
            if not baselines:
                data.dropped.append(spec.event_id)
                data.windows["events_unmatched"] += 1
                continue
            if len(baselines) < BASELINES_PER_EVENT:
                data.windows["events_short"] += 1
            else:
                data.windows["events_full"] += 1
        be.add_event(
            data,
            spec.event_id,
            event,
            baselines,
            family_of,
            tau=TAU,
            depth=DEPTH,
            min_family_eggs=min_family_eggs,
            views=views,
            feature_form=FEATURE["form"],
        )
    return data


def _draw(
    spec: EventSpec,
    trials: Cell,
    magnitude: float,
    x100: Sequence[float],
    seq: np.random.SeedSequence,
    missing: Mask | None,
    t_seconds: int,
) -> Window:
    """Draw one window: its trials, then its missingness taken out of it.

    The trials are drawn under ``trials`` at ``magnitude`` on ``seq``'s child 0, and ``missing``
    taken out (:func:`apply_missing`); the window is left complete where ``missing`` is ``None``.
    """
    sums = event_trials(spec, trials, magnitude, x100, _child(seq, 0), t_seconds)
    window = make_window(spec, sums, t_seconds)
    return window if missing is None else apply_missing(window, *missing)


def _missing(
    seq: np.random.SeedSequence,
    shape: tuple[int, ...],
    cell: Cell,
    magnitude: float,
    arm: bool,
    model: Model,
) -> Mask | None:
    """Return a window's missingness on its own streams: the arm on child 1, the background on 2."""
    return window_missing(
        shape,
        cell,
        magnitude,
        arm_seq=_child(seq, 1) if arm else None,
        background=model.background,
        background_seq=_child(seq, 2),
    )


def _matched_baselines(
    spec: EventSpec,
    cell: Cell,
    magnitude: float,
    x100: Sequence[float],
    seq_of: Callable[[int], np.random.SeedSequence],
    event: Window,
    model: Model,
    t_seconds: int,
    windows: dict[str, Any],
    *,
    pool: int,
) -> list[Window]:
    """Return an event's baselines under a matched model: the first ten candidates it accepts.

    Candidate ``i`` is window ``i`` (1, 2, … up to the event's ``pool``), drawn on the event's
    roster with the background, and a missing-data null's arm, on its own streams. Its missingness
    is drawn first and read against the event (:func:`candidate_refusal`); its trials are drawn only
    once it is accepted, from its own stream, so a candidate's trials are the window's whatever was
    refused before it. The candidates are independent, so taking them in order is a uniform draw
    from those accepted, as §4.5's draw is from its pool. Under background ``(0, 0)`` and no arm
    every candidate is accepted, and the ten are the design runs' ten.
    """
    target = match_target(window_cells(event))
    shape = (t_seconds, len(spec.eggs))
    blank = make_window(spec, np.zeros(shape, dtype=np.float32), t_seconds)
    arm = cell.kind in NULL_MISSING_KINDS
    out: list[Window] = []
    for w in range(1, 1 + pool):
        seq = seq_of(w)
        missing = _missing(seq, shape, cell, magnitude, arm, model)
        cells = window_cells(blank if missing is None else apply_missing(blank, *missing))
        windows["candidates_read"] += 1
        refused = candidate_refusal(target, cells)
        if refused is not None:
            windows["candidates_refused"][refused] += 1
            continue
        out.append(_draw(spec, NULL_CELL, 0.0, x100, seq, missing, t_seconds))
        if len(out) == BASELINES_PER_EVENT:
            break
    return out


def has_subpath(window: Window) -> bool:
    """Whether a window has a complete sub-path, so §5.1 gives it a feature."""
    return be.has_subpath(window, tau=TAU, depth=DEPTH)


def _matrix(rows: Sequence[F64]) -> F64:
    return be.matrix(rows, DEPTH)


def family_strata(data: be.BatteryData) -> list[StratumContrast]:
    """Return each family's contrast from a replicate's gathered rows."""
    return be.family_strata(data, depth=DEPTH)


def network_stratum(data: be.BatteryData) -> StratumContrast:
    """Return the headline contrast as one stratum."""
    return be.network_stratum(data, depth=DEPTH)


def category_strata(data: be.BatteryData, geometry: Geometry) -> list[StratumContrast]:
    """Return each category's contrast from the replicate's network rows."""
    return be.category_strata(data, {e.event_id: e.category for e in geometry.events}, depth=DEPTH)


SIZING_RULES: Final[tuple[str, ...]] = ("stratum", "headline")


def sizing_rule(plan: Mapping[str, Any]) -> str:
    """Return a plan's sizing rule: ``"stratum"`` where it names none, as the 2026-11-20 run's.

    Raises
    ------
    ValueError
        If the plan names a rule that is not one of :data:`SIZING_RULES`.
    """
    rule = str(plan.get("sizing", "stratum"))
    if rule not in SIZING_RULES:
        raise ValueError(f"sizing is one of {SIZING_RULES}; got {rule!r}")
    return rule


def target_statistic(
    data: be.BatteryData, geometry: Geometry, cell: Cell, rule: str = "stratum"
) -> float | None:
    """Return the statistic a cell is sized on, at the run's c, by ``rule`` (:func:`sizing_rule`).

    ``"headline"``: the network's Test A MMD² for every cell. ``"stratum"``: the family's or the
    category's own for those cells, the network's for the rest.
    """
    if rule == "headline":
        stratum = network_stratum(data)
    elif cell.kind == "family":
        stratum = next(s for s in family_strata(data) if s.name == cell.stratum)
    elif cell.kind == "category":
        stratum = next(s for s in category_strata(data, geometry) if s.name == cell.stratum)
    else:
        stratum = network_stratum(data)
    if len(stratum.event_ids) < 2 or stratum.baselines.shape[0] < 2:
        return None
    return stratum_mmd2(stratum, depth=DEPTH, c_phi=RUN["c_phi"])


def artefact_free(data: be.BatteryData) -> bool:
    """Whether no window of a replicate misses a trial, flags one or loses a roster egg."""
    return be.artefact_free(data)


def timing_joint_linear_p(
    events: Sequence[ta.ArtefactWindow],
    baselines: Sequence[ta.ArtefactWindow],
    *,
    seed: int,
    B: int = B_TIMING,  # noqa: N803 — pre-reg symbol
) -> float:
    """Return §6.9.4's verdict-deciding p: its joint linear MMD on the pooled-standardised metrics.

    ``timing_archive.run_timing_archive_test`` decides on this p alone (``rejected`` is its
    ``joint_linear_p < alpha``); its RBF and per-metric tests are reported beside it. Those run
    :func:`gcpsig.mmd.permutation_test`, which rebuilds an n² Gram on every permutation, and at the
    main set's 5,148 windows did not finish 200 permutations in 20 minutes. This computes the same
    statistic from group sums, on the same features, seeds and permutation stream as that run (the
    first of its five child seeds, the stream ``permutation_test`` draws), so its p equals the
    production one up to exact ties, which the tests check against it.
    """
    event = np.array([ta.data_handling_feature(w) for w in events], dtype=np.float64)
    baseline = np.array([ta.data_handling_feature(w) for w in baselines], dtype=np.float64)
    x, y = ta._standardise_pooled(event, baseline)
    n, m = x.shape[0], y.shape[0]
    pooled = np.vstack([x, y])
    observed = float(linear_mmd_squared(x, y))
    rng = _resolve_rng(ta._child_seeds(seed, 5)[0], n, m)
    total, squares = pooled.sum(axis=0), (pooled**2).sum(axis=1)
    squares_total = float(squares.sum())
    indices = np.arange(n + m)
    at_least = 0
    for _ in range(B):
        rng.shuffle(indices)
        chosen = indices[:n]
        sx = pooled[chosen].sum(axis=0)
        qx = float(squares[chosen].sum())
        sy, qy = total - sx, squares_total - qx
        stat = (
            (float(sx @ sx) - qx) / (n * (n - 1))
            + (float(sy @ sy) - qy) / (m * (m - 1))
            - 2.0 * float(sx @ sy) / (n * m)
        )
        at_least += stat >= observed
    return (1 + at_least) / (B + 1)


def _coordinate(verdict: str) -> Coordinate:
    return be.coordinate(verdict)


def target_test_a(stratum: StratumContrast, seed: int, B: int) -> dict[str, float | None]:  # noqa: N803
    """Return a stratum's own Test A: its unbiased linear MMD² at the run's c, and permutation p.

    The engine's level permutation test, which reproduces ``gcpsig.mmd.permutation_test`` on the
    c-scaled features permutation by permutation (``event_set_calibration``). ``None`` where the
    stratum has under two events or baselines.
    """
    if stratum.events.shape[0] < 2 or stratum.baselines.shape[0] < 2:
        return {"p": None, "mmd2": None}
    lev = fast_linear_level_permutation_test(
        stratum.events,
        stratum.baselines,
        offsets=_level_offsets(N_CHANNELS, DEPTH),
        B=B,
        seed=seed,
    )
    c = RUN["c_phi"]
    return {"p": float(lev.p_value_at_c(c)), "mmd2": float(lev.statistic_at_c(c))}


def evaluate(
    data: be.BatteryData,
    geometry: Geometry,
    seed_parts: Sequence[int],
    *,
    target: tuple[str, str] | None = None,
    minimums: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Run the whole primary battery and §7.7's rules on a replicate, and return its record.

    The battery is the shared one (:func:`gcpsig.alternatives.battery_eval.evaluate_central`), so
    §9.4 calibrates the battery the archive runs. ``target`` (a test and a stratum) adds that
    stratum's own Test A to the record, the follow-up's diagnostic of whether a stratified test's
    shortfall is the stratum's or the contrast's. ``minimums`` are §9.4's, the provisional ones
    unless a ladder step raises them (registered.yaml's names; ``eggs_per_family_per_event``
    reaches the draw, :func:`simulate`). §6.9.4 decides on :func:`timing_joint_linear_p`, which
    equals production's ``joint_linear_p``. A replicate on which §6.9.4 cannot be computed
    (:func:`timing_unread`) is recorded with it unread (:func:`mark_unread`), not read as not
    supported; until 2026-12-09 such a replicate raised.
    """
    unread = timing_unread(data)

    def timing(d: be.BatteryData) -> float:
        if unread:
            # Never published: production reads this p into §6.9.4's verdicts, its p and the
            # attribution, and mark_unread replaces each of them below.
            return math.nan
        return timing_joint_linear_p(
            d.artefact_events,
            d.artefact_baselines,
            seed=int(_seed(*seed_parts, 2).generate_state(1)[0]),
        )

    def own(stratum: StratumContrast) -> dict[str, float | None]:
        return target_test_a(stratum, int(_seed(*seed_parts, 3).generate_state(1)[0]), TARGET_B)

    record = be.evaluate_central(
        data,
        coding={e.event_id: e.category for e in geometry.events},
        site_of=geometry.site_of(),
        log_population=geometry.log_population,
        c_phi=RUN["c_phi"],
        boot_seed=int(_seed(*seed_parts, 1).generate_state(1)[0]),
        timing_p=timing,
        depth=DEPTH,
        n_boot=N_BOOT,
        minimums=minimums,
        target=None if target is None else be.Target(target[0], target[1], own),
    )
    return mark_unread(record) if unread else record


#: The fewest windows a side §6.9.4's test reads: the unbiased MMD² needs two, and production's
#: test refuses fewer (``timing_archive.run_timing_archive_test``; the period reading's
#: ``period_battery.run_period_timing_test`` refuses fewer than two blocks alike).
TIMING_MIN_WINDOWS: Final[int] = 2

#: A test's verdict in a replicate where §6.9.4 could not be computed (:func:`mark_unread`).
UNREAD: Final[str] = "unread"


def timing_unread(data: be.BatteryData) -> bool:
    """Whether §6.9.4 cannot be computed on a replicate: fewer than two windows on a side.

    The admission and the matching can leave an event set that small, as the per-cell arm over
    §4.2's bar does (amendment 2026-12-09, fourth entry). The archive run's test refuses such
    a set, and with no window at all production's artefact-free reading would call it not
    supported, a verdict on nothing.
    """
    return min(len(data.artefact_events), len(data.artefact_baselines)) < TIMING_MIN_WINDOWS


def mark_unread(record: dict[str, Any]) -> dict[str, Any]:
    """Return a replicate's record with §6.9.4 unread, and no mechanism read from it.

    §6.9.4's verdict at every level reads :data:`UNREAD`, its p ``None``, and the attribution and
    attributable fraction, which §7.7's rules read off §6.9.4 among the rest, name nothing. The
    other tests keep the verdicts production gave them. ``timing_unread`` marks the row: a power
    replicate so marked did not detect, and a null replicate so marked names no mechanism, so it
    is no false positive (the coordinator's ruling of 2026-12-09: a test that could not be
    computed is not "not supported", which §7.7's attribution reads as quiet).
    """
    record["timing_archive"] = UNREAD
    record["timing_p"] = None
    for at in record["levels"].values():
        at["timing_archive"] = UNREAD
    record["attribution"] = {"rule": None, "outcome": None, "mechanism": None}
    record["attributable_fraction"] = None
    record["timing_unread"] = True
    return record


# ---------------------------------------------------------------------------
# Sizing
# ---------------------------------------------------------------------------

#: Each kind's magnitude: its lower bound, its first guess, and its upper bound. §6.9.4's outage
#: arm has no constant range: its top is computed at lock-in (:func:`magnitude_range`).
#:
#: §6.9.4's per-cell arm stops at 0.08, below the bound §4.5's criterion 5 sets against a complete
#: baseline: an event window matches one only while it is missing at most a tenth of its cells
#: (``matching.COVERAGE_TOLERANCE``, a difference of exactly 0.10 matching). At 0.10 about half the
#: windows would exceed it; at 0.08 a window of :data:`COVERAGE_MIN_EGGS` eggs or more does so with
#: probability below :data:`TAIL_STANDARD` (the exact binomial tail, 7.6 × 10⁻⁷ at 4,500 cells),
#: and the doubling from 0.01 meets it at its fourth point (amendment 2026-12-09, fifth entry; the
#: range was (0, 0.95]).
MAGNITUDE_RANGE: Final[dict[str, tuple[float, float, float]]] = {
    "family": (0.0, 0.01, 4.0),
    "population": (0.0, 0.002, 1.0),
    "category": (0.0, RHO_STAR, 0.5),
    "missing_cell": (0.0, 0.01, 0.08),
}
#: The per-window tail the per-cell arm's top holds a window to: below 10⁻⁶ of exceeding criterion
#: 5's bound (amendment 2026-12-09, fifth entry).
TAIL_STANDARD: Final[float] = 1e-6
#: The fewest eggs a central event window may hold for that tail to hold at the per-cell arm's top:
#: five eggs, 4,500 cells. A real lock refuses a plan with a smaller window
#: (``scripts/study1_battery_lockin.py``, ``geometry_failures``), so a change to criterion 5 or to
#: the geometry cannot leave the range stale (amendment 2026-12-09, fifth entry).
COVERAGE_MIN_EGGS: Final[int] = 5

#: §6.9.4's outage arm on the central reading is searched within (0, top], its top computed in the
#: lock-in run from this harness's own matching at the battery's background (amendment 2026-12-09,
#: eleventh entry, in place of amendment 2026-12-09 (fifth entry)'s 0.00025): the ladder 0.00025 ×
#: 2ᵏ, k = 0 … 11, read upward from amendment 2026-12-09 (fifth entry)'s top
#: (:func:`read_outage_ladder`).
OUTAGE_LADDER: Final[tuple[float, ...]] = tuple(0.00025 * 2**k for k in range(12))
#: A rung holds while the median full-set share is at least this share of the background's own.
OUTAGE_HOLD_SHARE: Final[float] = 0.99
#: The replicates each rung and the background alone are read on, the same draws at every rung.
OUTAGE_LADDER_REPLICATES: Final[int] = 100
#: The sizing search's first guess is the top over this: its doubling reads the top at its fourth
#: point, as the per-cell arm's reads 0.08 from 0.01.
OUTAGE_GUESS_DIVISOR: Final[int] = 8
#: The outage arm's top the plan states (``outage_top``), set from the plan by :func:`configure`;
#: ``None`` for a plan that states none, which cannot size the arm (:func:`magnitude_range`).
OUTAGE: dict[str, float | None] = {"top": None}


def full_share(windows: Mapping[str, Any]) -> float:
    """Return a replicate's share of its event windows that kept a full set of ten baselines."""
    return float(windows["events_full"]) / float(windows["events"])


def read_outage_ladder(
    background: Sequence[float], rungs: Mapping[float, Sequence[float]]
) -> dict[str, Any]:
    """Read amendment 2026-12-09 (eleventh entry)'s ladder upward, and return the outage arm's central top or the rung owed next.

    ``background`` is each replicate's full-set share (:func:`full_share`) at the background alone,
    and ``rungs`` the same at each rung read so far, on the same replicates' draws. A rung holds
    when its median is at least :data:`OUTAGE_HOLD_SHARE` of the background's median. Read upward
    from :data:`OUTAGE_LADDER`'s first rung, the ladder stops at the first rung that does not hold,
    and the top is the rung before it: the first rung if the first fails, the last if none does. A
    share that rises again above a failing rung does not lift the top past it.

    Returns ``top`` (``None`` while a rung below the stop is unread), ``next`` (the first unread
    rung, while the ladder has not stopped), the background's median, and each rung read, with its
    median, the background's median and whether it holds.

    References
    ----------
    Amendment 2026-12-09, eleventh entry (``docs/drafts/amendments_2026-12-09_D.md``, branch
    ``s1-amend-drafts-final``), decided by the owner on 2026-12-09: (b3) in the evening, "nearly
    all" as the relative 99% rule at night.
    """
    floor = float(statistics.median(background))
    read: list[dict[str, Any]] = []
    for k, rung in enumerate(OUTAGE_LADDER):
        if rung not in rungs:
            return {"top": None, "next": rung, "background_median": floor, "rungs": read}
        median = float(statistics.median(rungs[rung]))
        holds = median >= OUTAGE_HOLD_SHARE * floor
        read.append(
            {"magnitude": rung, "median": median, "background_median": floor, "holds": holds}
        )
        if not holds:
            top = OUTAGE_LADDER[k - 1] if k else OUTAGE_LADDER[0]
            return {"top": top, "next": None, "background_median": floor, "rungs": read}
    return {"top": OUTAGE_LADDER[-1], "next": None, "background_median": floor, "rungs": read}


def magnitude_range(kind: str) -> tuple[float, float, float]:
    """Return a kind's lower bound, first guess and upper bound.

    §6.9.4's outage arm reads ``(0, top / 8, top)``, its top the plan's ``outage_top``, which the
    lock-in run computes (:func:`read_outage_ladder`); every other kind reads
    :data:`MAGNITUDE_RANGE`.

    Raises
    ------
    ValueError
        If the outage arm is sized under a plan that states no top.
    """
    if kind == "missing_outage":
        top = OUTAGE["top"]
        if top is None:
            raise ValueError(
                "§6.9.4's outage arm is searched within (0, top], its top computed at lock-in "
                "(amendment draft [D-11]): this plan states no outage_top"
            )
        return (0.0, top / OUTAGE_GUESS_DIVISOR, top)
    return MAGNITUDE_RANGE[kind]


def size(
    median_at: Callable[[float], float | None],
    kind: str,
    *,
    threshold: float | None = None,
    tolerance: float = SIZING_TOLERANCE,
    steps: int = SIZING_STEPS,
) -> dict[str, Any]:
    """Search the magnitude whose median target statistic is the threshold, the run's by default.

    ``median_at`` returns the median at a magnitude, or ``None`` where the stratum cannot be read.
    The search doubles from the kind's first guess until the median passes the threshold, then
    bisects on the logarithm of the magnitude. It reports the path it took, and
    ``"unreachable"`` where even the upper bound's median stays under the threshold.
    """
    if threshold is None:
        threshold = RUN["threshold"]
    low, guess, high = magnitude_range(kind)
    path: list[tuple[float, float | None]] = []

    def at(m: float) -> float | None:
        value = median_at(m)
        path.append((m, value))
        return value

    first = at(guess)
    if first is None:
        return {"status": "unreadable", "magnitude": None, "path": path}
    lo, hi = (low, guess) if first >= threshold else (guess, None)
    m = guess
    while hi is None and len(path) < steps:
        m = min(2.0 * m, high)
        value = at(m)
        if value is not None and value >= threshold:
            hi = m
        elif m >= high:
            return {"status": "unreachable", "magnitude": high, "path": path}
        else:
            lo = m
    if hi is None:
        return {"status": "unreachable", "magnitude": m, "path": path}
    best = min(
        ((p, v) for p, v in path if v is not None), key=lambda pv: abs(pv[1] / threshold - 1)
    )
    while abs(best[1] / threshold - 1.0) > tolerance and len(path) < steps:
        mid = math.sqrt(lo * hi) if lo > 0.0 else hi / 2.0
        value = at(mid)
        if value is None:
            break
        if value >= threshold:
            hi = mid
        else:
            lo = mid
        if abs(value / threshold - 1.0) < abs(best[1] / threshold - 1.0):
            best = (mid, value)
    return {
        "status": "sized" if abs(best[1] / threshold - 1.0) <= tolerance else "closest",
        "magnitude": best[0],
        "median": best[1],
        "path": path,
    }


def sizing_value(
    geometry: Geometry,
    slot: int,
    cell: Cell,
    magnitude: float,
    r: int,
    rule: str = "stratum",
    model: Model = DESIGN_MODEL,
) -> float | None:
    """Return sizing replicate ``r``'s target statistic, its windows drawn under ``model``.

    Sizing replicates are drawn at replicate numbers from :data:`SIZING_BASE`, which no power task
    reaches, so the two never share a draw. (They were numbered -1, -2, … until a test found that
    ``SeedSequence`` refuses a negative entropy.)
    """
    views = frozenset({"families"} if cell.kind == "family" and rule == "stratum" else {"network"})
    data = simulate(geometry, slot, cell, magnitude, SIZING_BASE + r, views=views, model=model)
    return target_statistic(data, geometry, cell, rule)


_WORKER: dict[str, Any] = {}


def _init_worker(
    geometry: Geometry, slot: int, rule: str = "stratum", model: Model = DESIGN_MODEL
) -> None:
    _WORKER["geometry"], _WORKER["slot"], _WORKER["rule"] = geometry, slot, rule
    _WORKER["model"] = model


def _worker_value(job: tuple[str, float, int]) -> float | None:
    name, magnitude, r = job
    return sizing_value(
        _WORKER["geometry"],
        _WORKER["slot"],
        Cell.parse(name),
        magnitude,
        r,
        _WORKER["rule"],
        _WORKER["model"],
    )


def sizing_median(
    geometry: Geometry,
    slot: int,
    cell: Cell,
    magnitude: float,
    n: int,
    executor: Executor | None = None,
    rule: str = "stratum",
    model: Model = DESIGN_MODEL,
) -> float | None:
    """Return the median target statistic over the first ``n`` sizing replicates.

    With ``executor``, a pool whose workers :func:`_init_worker` gave this geometry, rule and
    model, the replicates are drawn in parallel; each is its seed's, so the median is the same
    either way.
    """
    if executor is None:
        values = [sizing_value(geometry, slot, cell, magnitude, r, rule, model) for r in range(n)]
    else:
        values = list(executor.map(_worker_value, [(cell.name, magnitude, r) for r in range(n)]))
    if any(v is None for v in values):
        return None
    return float(statistics.median(v for v in values if v is not None))


def size_cell(
    geometry: Geometry,
    slot: int,
    cell: Cell,
    n: int,
    workers: int,
    rule: str = "stratum",
    model: Model = DESIGN_MODEL,
) -> dict[str, Any]:
    """Run one cell's sizing search by ``rule`` under ``model``, over ``workers`` processes.

    The pool is made once and its workers never recycled (``max_tasks_per_child`` hangs on
    Python 3.11 after workers × N tasks).
    """
    if workers <= 1:
        return size(
            lambda m: sizing_median(geometry, slot, cell, m, n, rule=rule, model=model), cell.kind
        )
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=context,
        initializer=_init_worker,
        initargs=(geometry, slot, rule, model),
    ) as pool:
        return size(
            lambda m: sizing_median(geometry, slot, cell, m, n, pool, rule, model), cell.kind
        )


# ---------------------------------------------------------------------------
# The plan, the tasks and the composition
# ---------------------------------------------------------------------------


def geometry_to_json(g: Geometry) -> dict[str, Any]:
    """Serialise a geometry."""
    return {
        "name": g.name,
        "events": [
            {
                "event_id": e.event_id,
                "t_start": e.t_start.isoformat(),
                "eggs": list(e.eggs),
                "families": list(e.families),
                "units": [None if u is None else list(u) for u in e.units],
                "category": e.category,
            }
            for e in g.events
        ],
        "log_population": {
            f"{r:g}": [[*u, v] for u, v in sorted(m.items())] for r, m in g.log_population.items()
        },
    }


def geometry_from_json(raw: Mapping[str, Any]) -> Geometry:
    """Read a geometry back."""
    events = tuple(
        EventSpec(
            event_id=int(e["event_id"]),
            t_start=datetime.fromisoformat(e["t_start"]),
            eggs=tuple(int(x) for x in e["eggs"]),
            families=tuple(e["families"]),
            units=tuple(
                None if u is None else (int(u[0]), float(u[1]), float(u[2])) for u in e["units"]
            ),
            category=str(e["category"]),
        )
        for e in raw["events"]
    )
    log_population = {
        float(r): {(int(a), float(b), float(c)): float(v) for a, b, c, v in rows}
        for r, rows in raw["log_population"].items()
    }
    return Geometry(name=str(raw["name"]), events=events, log_population=log_population)


def registry_starts(registry: Path) -> dict[str, dict[int, datetime]]:
    """Return each sample set's planned events at the headline T and their starts.

    The tuning set's and the main set's, as the plan reads the registry.

    The one reading of the registry into the geometry's events: :func:`build_plan` builds the
    geometries on it, and the battery lock-in holds a real lock's gate geometry to every main-set
    event it gives (``scripts/study1_battery_lockin.py``, review round 10, K3).
    """
    from gcpsig.acquisition.registry import load_event_registry
    from gcpsig.eventset.plan import plan_event_windows

    plan = plan_event_windows(load_event_registry(registry))
    return {
        "tuning": {w.event_id: w.t_start for w in plan.of("tuning", T_SECONDS)},
        "main": {w.event_id: w.t_start for w in plan.of("main", T_SECONDS)},
    }


def candidate_pools(registry: Path) -> dict[str, dict[int, int]]:
    """Return each planned event's candidate pool, read from production's matcher (model choice 6).

    For each sample set's planned windows at the headline T: §4.5's candidates by criteria 1, 2
    and 4 on the set's span (:func:`gcpsig.eventset.matching.candidate_starts`), those free of
    every registered window (:func:`~gcpsig.eventset.matching.registered_occupancy`), and the most
    of them that do not overlap (:func:`~gcpsig.eventset.matching.capacity`). It reads the
    registry's event metadata only, no archive file. About 16 s on the pinned snapshot.
    """
    from gcpsig.acquisition.registry import load_event_registry
    from gcpsig.config import MAIN_SET, TUNING_SET
    from gcpsig.eventset.plan import plan_event_windows

    events = load_event_registry(registry)
    occupancy = matching.registered_occupancy(events)
    plan = plan_event_windows(events)
    out: dict[str, dict[int, int]] = {}
    sets: tuple[tuple[Literal["tuning", "main"], tuple[date, date]], ...] = (
        ("tuning", TUNING_SET),
        ("main", MAIN_SET),
    )
    for name, (first, last) in sets:
        out[name] = {}
        for w in plan.of(name, T_SECONDS):
            starts = matching.candidate_starts(w.t_start, T_SECONDS, first, last)
            free = [t for t in starts if not occupancy.overlaps(t, t + T_SECONDS)]
            out[name][w.event_id] = matching.capacity(free, T_SECONDS)
    return out


def file_read(path: Path) -> dict[str, str]:
    """Return a file a plan reads, as the plan records it: its path and the sha256 of its bytes."""
    return {
        "path": str(Path(path).resolve()),
        "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
    }


def build_plan(args: argparse.Namespace) -> dict[str, Any]:
    """Read the registry, the egg-host periods and the raster into the geometries.

    ``args.seed`` thins the rosters and splits the categories, and every draw is spread from it;
    without one, the design runs' :data:`SEED`. The periods are the egg-host locked file's
    (``args.egghosts``) or a draft's (``args.snapshot`` under the repository's mapping), read
    through :func:`gcpsig.alternatives.egghosts.read_plan_periods`, and the plan records which as
    ``egghosts``: §9.4's geometry is "from the egg-host locked file", and the battery lock-in holds
    a real lock's plan to the sha256 the auxiliary manifest pins (round 8, S3; until 2026-12-08 the
    plan read the snapshot under the mapping at run time and recorded only the snapshot's sha256,
    so a mapping corrected after the locked file was built moved K's geometry and nothing said so).

    The plan records the registry and the population raster it read, each by path and sha256
    (:func:`file_read`): the battery lock-in holds a real lock's gate geometry to the pinned
    registry's main-set events and the raster to the one the auxiliary manifest freezes (review
    round 10, K3 and K5; until 2026-12-09 the plan named neither).

    The plan states the model its windows are drawn under (:func:`plan_model`): every window's
    background, ``args.background_cell`` and ``args.background_outage``, which have no default,
    and each event's candidate pool, read from production's matcher on the same registry
    (:func:`candidate_pools`; model choices 4 and 6, the owner's decision of 2026-12-09, option 1).
    A plan this step writes is never the design runs' model.
    """
    seed = int(getattr(args, "seed", SEED))
    try:
        background = Background.from_json(
            {"cell": args.background_cell, "outage": args.background_outage}
        )
    except ValueError as refused:
        raise SystemExit(str(refused)) from refused
    import rasterio

    from gcpsig.alternatives import egghosts as eh

    try:
        periods, source = eh.read_plan_periods(
            egghosts=getattr(args, "egghosts", None),
            snapshot=getattr(args, "snapshot", None),
            mapping_path=Path(__file__).resolve().parents[1]
            / "configs"
            / "device_family_mapping.yaml",
        )
    except ValueError as refused:
        raise SystemExit(str(refused)) from refused
    family_of, site_of = eh.family_of(periods), eh.site_of(periods)
    planned = registry_starts(args.registry)
    model = Model(background, candidate_pools(args.registry))
    sizes = (
        {int(k): int(v) for k, v in json.loads(args.network_size).items()}
        if args.network_size
        else {}
    )
    geometries = []
    units: set[EggSite] = set()
    for g_name, sample_set in GEOMETRY_SETS.items():
        starts = planned[sample_set]
        rosters = {
            e: tuple(sorted({p.egg_id for p in periods if p.covers(t)})) for e, t in starts.items()
        }
        if g_name == "main_thinned":
            rosters = thin_rosters(rosters, {e: t.year for e, t in starts.items()}, sizes, seed + 7)
        categories = assign_categories(sorted(starts), seed + 11)
        events = []
        for e in sorted(starts):
            t = starts[e]
            eggs = rosters[e]
            spec_units = tuple(site_of(g, t) for g in eggs)
            units.update(u for u in spec_units if u is not None)
            events.append(
                EventSpec(
                    e, t, eggs, tuple(family_of(g, t) for g in eggs), spec_units, categories[e]
                )
            )
        geometries.append((g_name, tuple(events)))
    log_population: dict[float, dict[EggSite, float]] = {r: {} for r in RADII_KM}
    with rasterio.open(args.raster) as dataset:
        for u in sorted(units):
            for r in RADII_KM:
                pop = pd_.population_within(dataset, u[1], u[2], r)
                if pop > 0.0:
                    log_population[r][u] = math.log10(pop)
    out = {
        "seed": seed,
        "replicates": {"null": args.null_replicates, "power": args.power_replicates},
        "block": args.block,
        "threshold": THRESHOLD,
        "c_phi": C_PHI,
        "network_size": sizes,
        # The egg-host file the geometry read: the locked file by its sha256, which a real lock is
        # held to (scripts/study1_battery_lockin.py), or a draft snapshot under the mapping.
        "egghosts": source,
        # The registry the events were planned from and the raster the log-population table was
        # read from, each by path and sha256, which a real lock is held to (round 10, K3, K5).
        "registry": file_read(args.registry),
        "raster": file_read(args.raster),
        "geometries": [geometry_to_json(Geometry(n, ev, log_population)) for n, ev in geometries],
        "cells": [c.name for c in cells()],
        "sizing": "headline",
        **model_entries(model),
    }
    return out


def tasks(
    plan: Mapping[str, Any],
    replicates: Mapping[str, int] | None = None,
    block: int | None = None,
) -> list[dict[str, Any]]:
    """Return the power tasks: every geometry and cell, its replicates cut into blocks.

    The counts and the block are the plan's unless given.

    Raises
    ------
    ValueError
        If a cell would reach :data:`SIZING_BASE` replicates, where the sizing draws begin.
    """
    replicates = plan["replicates"] if replicates is None else replicates
    block = int(plan["block"]) if block is None else block
    # A follow-up plan names its own counts and geometries; a plan without them runs every cell
    # of every geometry at the null's and the power cells' counts.
    by_cell: Mapping[str, int] = plan.get("replicates_by_cell", {})
    only = plan.get("task_geometries")
    # A ladder step's plan names the minimums every task runs at (amendment 2026-11-30, second
    # entry; scripts/study1_battery_lockin.py); any other runs at the provisional ones.
    minimums: Mapping[str, int] | None = plan.get("minimums")

    def count(c: str) -> int:
        return int(by_cell.get(c, replicates["null"] if c == "null" else replicates["power"]))

    if max(count(c) for c in plan["cells"]) >= SIZING_BASE:
        raise ValueError(f"a cell's replicates reach {SIZING_BASE}, the sizing draws' numbers")
    out = []
    for g in plan["geometries"]:
        if only is not None and g["name"] not in only:
            continue
        for c in plan["cells"]:
            n = count(c)
            for first in range(0, n, block):
                task = {
                    "geometry": g["name"],
                    "cell": c,
                    "first": first,
                    "last": min(first + block, n),
                }
                if minimums is not None:
                    task["minimums"] = dict(minimums)
                out.append(task)
    return out


def cell_magnitude(
    magnitudes: Mapping[str, Any], geometry: str, cell: Cell
) -> tuple[float, str | None]:
    """Return a cell's magnitude and its sizing status.

    A missing-data null's is its rate (status ``"fixed"``); a curve point's is its multiple of
    its base cell's sized magnitude, with the base's status; any other cell's is its own sizing.
    """
    if cell.rate is not None:
        return cell.rate, "fixed"
    sized = magnitudes.get(f"{geometry}|{cell.base.name}", {"magnitude": 0.0, "status": "null"})
    scale = 1.0 if cell.multiple is None else cell.multiple
    return float(sized.get("magnitude") or 0.0) * scale, sized.get("status")


def run_block(
    plan: Mapping[str, Any], magnitudes: Mapping[str, Any], task: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Run one block of replicates and return their records."""
    names = [g["name"] for g in plan["geometries"]]
    slot = names.index(task["geometry"])
    geometry = geometry_from_json(plan["geometries"][slot])
    cell = Cell.parse(task["cell"])
    magnitude, status = cell_magnitude(magnitudes, task["geometry"], cell)
    if cell.kind != "null" and status not in ("sized", "closest", "unreachable", "fixed"):
        return [{"replicate": r, "skipped": status} for r in range(task["first"], task["last"])]
    target = None
    if cell.multiple is not None and cell.stratum is not None:
        target = ("device_family" if cell.kind == "family" else "event_category", cell.stratum)
    minimums = task.get("minimums")
    min_family_eggs = (
        df.MIN_FAMILY_EGGS if minimums is None else int(minimums["eggs_per_family_per_event"])
    )
    model = plan_model(plan)
    out = []
    for r in range(task["first"], task["last"]):
        start = time.process_time()
        data = simulate(
            geometry, slot, cell, magnitude, r, min_family_eggs=min_family_eggs, model=model
        )
        record = evaluate(
            data, geometry, (slot, cell_slot(cell), r), target=target, minimums=minimums
        )
        record |= {
            "replicate": r,
            "cpu_seconds": time.process_time() - start,
            "c_phi": RUN["c_phi"],
        }
        if model.pools is not None:
            # The model the row was drawn under, and how its windows were admitted and matched;
            # a design run's row carries neither, as those runs wrote it.
            record |= {**record_entries(model), "windows": data.windows}
        if "feature_form" in plan:
            # The form the row's features were computed in and the map's digest (amendment
            # 2026-12-10, sixth entry); a design run's row carries neither, as those runs wrote it.
            record |= feature_form_echo(FEATURE["form"], tau=TAU)
        out.append(record)
    return out


def _median(values: Iterable[float | None]) -> float | None:
    """Return the median of the values that are not ``None``; ``None`` if every one is."""
    held = [v for v in values if v is not None]
    return float(statistics.median(held)) if held else None


def _reads(test: str, reading: str) -> Callable[[dict[str, Any]], bool]:
    """Return whether a record's test read ``consistent`` in a bootstrap reading."""

    def read(record: dict[str, Any]) -> bool:
        return bool(record[test][reading] == "consistent")

    return read


def compose(
    plan: Mapping[str, Any],
    magnitudes: Mapping[str, Any],
    records: Mapping[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Return each cell's power for each test, and each geometry's joint false-positive rate.

    A cell's power for a test is the share of its replicates whose verdict reads ``consistent``
    (§6.9.1-§6.9.3 in the text's bootstrap reading, and each other reading beside it); the joint
    false-positive rate is the share of the null cell's replicates in which a rule of §7.7 names
    a mechanism.
    """
    out: dict[str, Any] = {}
    for key, rows in sorted(records.items()):
        rows = [r for r in rows if "skipped" not in r]
        if not rows:
            out[key] = {"replicates": 0, "sizing": magnitudes.get(key)}
            continue
        n = len(rows)

        def share(
            pred: Callable[[dict[str, Any]], bool],
            rows: list[dict[str, Any]] = rows,
            n: int = n,
        ) -> float:
            return sum(pred(r) for r in rows) / n

        entry: dict[str, Any] = {
            "replicates": n,
            "sizing": magnitudes.get(key),
            "consistent": {
                "device_family": {
                    k: share(_reads("device_family", k)) for k in rows[0]["device_family"]
                },
                "event_category": {
                    k: share(_reads("event_category", k)) for k in rows[0]["event_category"]
                },
                "population_density": share(lambda r: r["population_density"] == "consistent"),
                "timing_archive": share(lambda r: r["timing_archive"] == "consistent"),
            },
            "underpowered": {
                "device_family": share(lambda r: r["device_family"]["matched"] == "underpowered"),
                "event_category": share(lambda r: r["event_category"]["matched"] == "underpowered"),
                "population_density": share(lambda r: r["population_density"] == "underpowered"),
            },
            "mechanism_asserted": share(lambda r: r["attribution"]["mechanism"] is not None),
            # A replicate the admission left fewer than two events has no statistic.
            "median_network_mmd2": _median(r["network_mmd2"] for r in rows),
            "cpu_seconds_mean": float(statistics.fmean(r["cpu_seconds"] for r in rows)),
            **_full_share(rows),
            **_unread_share(rows),
        }
        out[key] = entry
    return out


def _unread_share(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the share of replicates §6.9.4 could not read (:func:`mark_unread`), where any is.

    Each is counted as no rejection in its cell's power and as no false positive in its null; the
    share says how many were. A composition with none carries no key, as before 2026-12-09.
    """
    unread = sum(bool(r.get("timing_unread")) for r in rows)
    return {"timing_unread": unread / len(rows)} if unread else {}


def _full_share(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the mean share of events that kept ten matched baselines; none for design rows."""
    if any("windows" not in r for r in rows):
        return {}
    shares = [r["windows"]["events_full"] / r["windows"]["events"] for r in rows]
    return {"events_full_share_mean": float(statistics.fmean(shares))}


# ---------------------------------------------------------------------------
# The follow-up (the owner's decisions of 2026-11-21)
# ---------------------------------------------------------------------------

#: The geometry §9.4's gates read since amendment 2026-11-21 (second entry).
FOLLOWUP_GEOMETRY: Final[str] = "main_thinned"
#: The curve's multiples of each base cell's sized magnitude.
FOLLOWUP_MULTIPLES: Final[tuple[float, ...]] = (1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0)
#: The cells short of 80% at the sizing: §6.9.1's families and §6.9.3's category.
CURVE_BASES: Final[tuple[Cell, ...]] = (
    *(Cell("family", f) for f in df.FAMILIES),
    Cell("category", "diffuse_onset"),
)
CURVE_REPLICATES: Final[int] = 300
#: The missing-data nulls' rates, the same in events and baselines.
NULL_MISSING_RATES: Final[tuple[float, ...]] = (0.01, 0.05, 0.20)
NULL_MISSING_REPLICATES: Final[int] = 1_000
#: The power the curve's crossing is read at, and a step down it tolerates (§6.8 item 3).
CURVE_TARGET: Final[float] = 0.80
MONOTONE_SLACK: Final[float] = 0.05
#: The level line: §6.9.4's rejections against Binomial(n, α) by an upper tail at this level.
LEVEL_TAIL: Final[float] = 0.01
JOINT_FP_TARGET: Final[float] = 0.10
#: §6.1's α, at which a stratum's own Test A is read.
OWN_TEST_A_ALPHA: Final[float] = 0.05


def followup_cells() -> tuple[Cell, ...]:
    """Return the follow-up's cells: each curve base at every multiple, then the nulls."""
    return (
        *(Cell(b.kind, b.stratum, multiple=k) for b in CURVE_BASES for k in FOLLOWUP_MULTIPLES),
        *(Cell(kind, rate=r) for kind in NULL_MISSING_KINDS for r in NULL_MISSING_RATES),
    )


def build_followup_plan(
    base: Mapping[str, Any],
    base_sha256: str,
    *,
    part: str = "all",
    null_replicates: int = NULL_MISSING_REPLICATES,
    null_kinds: Sequence[str] = NULL_MISSING_KINDS,
) -> dict[str, Any]:
    """Return the follow-up's plan: the base plan's geometries, unchanged, and its own cells.

    The geometries are kept whole and in order, since a geometry's place is a seed coordinate;
    ``task_geometries`` limits the tasks to the gating one. ``part`` is ``"all"``, ``"curve"`` or
    ``"nulls"``; the nulls' extension to §9.4's 2,000 (amendment 2026-11-22, second entry) is
    ``part="nulls", null_replicates=2000``, whose first 1,000 are the follow-up's own draws.
    ``null_kinds`` keeps the nulls of those arms only: the replication of 2026-11-22 is
    ``part="nulls", null_replicates=4000, null_kinds=("missing_null_outage",)``.

    Raises
    ------
    ValueError
        If ``part`` is none of the three, or ``null_kinds`` names a kind that is not a null's.
    """
    if part not in ("all", "curve", "nulls"):
        raise ValueError(f"part is 'all', 'curve' or 'nulls'; got {part!r}")
    if not set(null_kinds) <= set(NULL_MISSING_KINDS):
        raise ValueError(f"null kinds are among {NULL_MISSING_KINDS}; got {tuple(null_kinds)}")
    chosen = tuple(
        c
        for c in followup_cells()
        if (part == "all" or (part == "curve") == (c.multiple is not None))
        and (c.multiple is not None or c.kind in null_kinds)
    )
    return {
        **base,
        "cells": [c.name for c in chosen],
        "replicates_by_cell": {
            c.name: CURVE_REPLICATES if c.multiple is not None else null_replicates for c in chosen
        },
        "task_geometries": [FOLLOWUP_GEOMETRY],
        "followup": {
            "base_plan_sha256": base_sha256,
            "multiples": list(FOLLOWUP_MULTIPLES),
            "rates": list(NULL_MISSING_RATES),
            "target_b": TARGET_B,
        },
    }


#: The geometries the re-sized cells run on: the gating one, and the unthinned one reported.
RESIZE_GEOMETRIES: Final[tuple[str, ...]] = ("main_thinned", "main_upper")


def build_resize_plan(base: Mapping[str, Any], base_sha256: str) -> dict[str, Any]:
    """Return the re-run of the cells amendment 2026-11-22 (first entry) re-sized.

    §6.9.1's three family cells and §6.9.3's category cell, sized on the headline statistic and
    run at the base plan's power count, on :data:`RESIZE_GEOMETRIES`. The base plan's geometries
    are kept whole, so each cell draws its 2026-11-20 replicates' numbers at its new magnitude.
    """
    return {
        **base,
        "cells": [c.name for c in CURVE_BASES],
        "sizing": "headline",
        "task_geometries": list(RESIZE_GEOMETRIES),
        "resize": {"base_plan_sha256": base_sha256, "amendment": "2026-11-22, first entry"},
    }


def crossing(points: Sequence[tuple[float, float]], target: float = CURVE_TARGET) -> float | None:
    """Return where a curve reaches ``target``, by §6.8.7's rule for ρ*.

    The first interval whose upper point reaches it, interpolated linearly in log₁₀ of the
    scale; the grid's floor if the first point already does; ``None`` if no point does.
    """
    pts = sorted(points)
    if not pts:
        return None
    if pts[0][1] >= target:
        return pts[0][0]
    for (x0, y0), (x1, y1) in itertools.pairwise(pts):
        if y1 >= target:
            lx0, lx1 = math.log10(x0), math.log10(x1)
            return float(10.0 ** (lx0 + (target - y0) / (y1 - y0) * (lx1 - lx0)))
    return None


def _rate(count: int, n: int) -> dict[str, Any]:
    if n == 0:
        return {"count": 0, "n": 0, "rate": None, "wilson": None}
    return {"count": count, "n": n, "rate": count / n, "wilson": list(wilson_ci(count, n))}


def compose_followup(records: Mapping[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Return the follow-up's curves and the missing-data nulls' level and joint rate."""
    from scipy.stats import binom

    g = FOLLOWUP_GEOMETRY
    curves: dict[str, Any] = {}
    for base in CURVE_BASES:
        test = "device_family" if base.kind == "family" else "event_category"
        points: list[dict[str, Any]] = []
        for k in FOLLOWUP_MULTIPLES:
            name = Cell(base.kind, base.stratum, multiple=k).name
            rows = [r for r in records.get(f"{g}|{name}", []) if "skipped" not in r]
            if not rows:
                continue
            n = len(rows)
            stats = [r[f"{test}_mmd2"][base.stratum] for r in rows]
            own = [r["target"]["p"] for r in rows if r["target"]["p"] is not None]
            pairs = [
                (abs(q[2]), (q[3][1] - q[3][0]) / 2.0)
                for r in rows
                for q in r[f"{test}_pairs"]
                if base.stratum in (q[0], q[1]) and q[3] is not None
            ]
            points.append(
                {
                    "multiple": k,
                    "n": n,
                    "power": _rate(sum(r[test]["matched"] == "consistent" for r in rows), n),
                    "readings": {
                        reading: sum(r[test][reading] == "consistent" for r in rows) / n
                        for reading in rows[0][test]
                    },
                    "median_statistic_over_threshold": float(
                        statistics.median(s for s in stats if s is not None) / RUN["threshold"]
                    ),
                    "own_test_a_power": _rate(sum(p < OWN_TEST_A_ALPHA for p in own), len(own)),
                    "median_abs_delta_over_threshold": float(
                        statistics.median(d for d, _ in pairs) / RUN["threshold"]
                    ),
                    "median_half_width_over_threshold": float(
                        statistics.median(h for _, h in pairs) / RUN["threshold"]
                    ),
                }
            )
        power = [(p["multiple"], p["power"]["rate"]) for p in points]
        own_power = [
            (p["multiple"], p["own_test_a_power"]["rate"])
            for p in points
            if p["own_test_a_power"]["rate"] is not None
        ]
        curves[base.name] = {
            "points": points,
            "k80": crossing(power),
            "own_test_a_k80": crossing(own_power),
            "monotone": all(b[1] >= a[1] - MONOTONE_SLACK for a, b in itertools.pairwise(power)),
        }
    nulls: dict[str, Any] = {}
    for kind in NULL_MISSING_KINDS:
        for rate in NULL_MISSING_RATES:
            name = Cell(kind, rate=rate).name
            rows = [r for r in records.get(f"{g}|{name}", []) if "skipped" not in r]
            if not rows:
                continue
            n = len(rows)
            k = sum(r["timing_archive"] == "consistent" for r in rows)
            upper = float(binom.sf(k - 1, n, ta.DEFAULT_ALPHA))
            named = sum(r["attribution"]["mechanism"] is not None for r in rows)
            nulls[name] = {
                "n": n,
                "timing_archive": _rate(k, n),
                "upper_tail": upper,
                "level_held": upper >= LEVEL_TAIL,
                "joint_false_positive": _rate(named, n),
                "joint_fp_held": named / n <= JOINT_FP_TARGET,
                "mechanisms": {
                    str(m): sum(r["attribution"]["mechanism"] == m for r in rows)
                    for m in sorted({str(r["attribution"]["mechanism"]) for r in rows})
                    if m != "None"
                },
                "consistent": {
                    "device_family": sum(
                        r["device_family"]["matched"] == "consistent" for r in rows
                    )
                    / n,
                    "event_category": sum(
                        r["event_category"]["matched"] == "consistent" for r in rows
                    )
                    / n,
                    "population_density": sum(r["population_density"] == "consistent" for r in rows)
                    / n,
                },
                "events_dropped": sum(r["events_dropped"] for r in rows),
                "baselines_dropped": sum(r["baselines_dropped"] for r in rows),
            }
    return {"curves": curves, "null_missing": nulls}


def crn_check(
    records: Mapping[str, list[dict[str, Any]]], base: Mapping[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    """Compare each curve's ×1 replicates with the base run's, on every key both carry but time.

    The follow-up draws its base cells' numbers, so its ×1 point must reproduce the base run's
    records exactly; the follow-up's added keys (the pairs, the stratum's own Test A, the
    baselines dropped) are not in the base records and are not compared. Nor is the commit a row
    was drawn at, which rows carry since 2026-12-09 (review round 10, I2): it names the code, not
    the draw.
    """
    g = FOLLOWUP_GEOMETRY
    out: dict[str, Any] = {}
    for b in CURVE_BASES:
        new = {
            r["replicate"]: r for r in records.get(f"{g}|{Cell(b.kind, b.stratum, 1.0).name}", [])
        }
        old = {r["replicate"]: r for r in base.get(f"{g}|{b.name}", [])}
        shared = sorted(set(new) & set(old))
        differ = [
            rep
            for rep in shared
            if any(
                new[rep][key] != old[rep][key]
                for key in set(new[rep]) & set(old[rep])
                if key not in ("cpu_seconds", "commit")
            )
        ]
        out[b.name] = {
            "compared": len(shared),
            "differ": differ,
            "held": bool(shared) and not differ,
        }
    return out


def _drawn(draw: Callable[[], _T]) -> tuple[_T, str]:
    """Return what ``draw`` draws and the commit it was drawn at, refusing a draw no commit vouches for.

    The verdict drivers' start and end checks (:func:`gcpsig.controls.runners._verdict.start_state`,
    :func:`~gcpsig.controls.runners._verdict.unmoved`), as the period harness's ``task`` step runs
    them: ``src/``, this script and ``configs/`` clean at a commit before the draw and the same
    after it. §9.4's lock-in holds every replicate and sizing to one commit, the one it composes at
    (review round 10, I2: until 2026-12-09 this harness ran on any tree and its records named no
    commit). A refusal exits before anything is written.
    """
    driver = Path(__file__)
    try:
        head = start_state(driver)
        out = draw()
        unmoved(head, driver)
    except RuntimeError as refused:
        raise SystemExit(f"refused: {refused}") from refused
    return out, head


def _cpu_seconds() -> float:
    """Return the processor time of this process and of its finished workers."""
    own = resource.getrusage(resource.RUSAGE_SELF)
    workers = resource.getrusage(resource.RUSAGE_CHILDREN)
    return own.ru_utime + own.ru_stime + workers.ru_utime + workers.ru_stime


def main() -> None:
    """Dispatch the subcommands."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--registry", type=Path, required=True)
    egghosts = p.add_mutually_exclusive_group(required=True)
    egghosts.add_argument("--egghosts", type=Path, default=None, help="the egg-host locked file")
    egghosts.add_argument("--snapshot", type=Path, default=None, help="a snapshot (a draft)")
    p.add_argument("--raster", type=Path, required=True)
    p.add_argument("--network-size", default="", help='JSON {"year": eggs}; empty keeps every egg')
    p.add_argument("--null-replicates", type=int, default=2_000)
    p.add_argument("--power-replicates", type=int, default=500)
    p.add_argument("--block", type=int, default=10)
    p.add_argument(
        "--seed",
        type=int,
        default=SEED,
        help="the plan's seed: the design runs' own by default; §9.4's lock run names RNG_SEED's",
    )
    p.add_argument(
        "--background-cell",
        type=float,
        required=True,
        help="every window's per-cell missing rate (model choice 4); no default",
    )
    p.add_argument(
        "--background-outage",
        type=float,
        required=True,
        help="every window's silent-egg rate (model choice 4): no default, the plan states it",
    )
    p.add_argument("--out", type=Path, required=True)
    n = sub.add_parser("count")
    n.add_argument("--plan", type=Path, required=True)
    s = sub.add_parser("size")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--geometry", required=True)
    s.add_argument("--cell", required=True)
    s.add_argument("--replicates", type=int, default=SIZING_REPLICATES)
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--out", type=Path, required=True)
    t = sub.add_parser("task")
    t.add_argument("--plan", type=Path, required=True)
    t.add_argument("--sized", type=Path, required=True)
    t.add_argument("--index", type=int, required=True)
    t.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compose")
    c.add_argument("--plan", type=Path, required=True)
    c.add_argument("--sized", type=Path, required=True)
    c.add_argument("--records", type=Path, required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--base-records", type=Path, help="the base run's records, for the x1 check")
    f = sub.add_parser("followup")
    f.add_argument("--plan", type=Path, required=True)
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--part", choices=("all", "curve", "nulls"), default="all")
    f.add_argument("--null-replicates", type=int, default=NULL_MISSING_REPLICATES)
    f.add_argument("--null-kinds", nargs="+", default=list(NULL_MISSING_KINDS))
    rz = sub.add_parser("resize")
    rz.add_argument("--plan", type=Path, required=True)
    rz.add_argument("--out", type=Path, required=True)
    mt = sub.add_parser("matching")
    mt.add_argument("--plan", type=Path, required=True)
    mt.add_argument("--geometry", required=True)
    mt.add_argument("--cell", required=True)
    mt.add_argument("--magnitudes", type=float, nargs="+", required=True)
    mt.add_argument("--replicates", type=int, required=True)
    mt.add_argument("--first", type=int, default=0)
    mt.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "plan":
        args.out.write_text(json.dumps(build_plan(args)) + "\n", encoding="utf-8")
        return
    raw = args.plan.read_bytes()
    plan = json.loads(raw.decode("utf-8"))
    configure(plan)
    if args.command == "followup":
        out = build_followup_plan(
            plan,
            hashlib.sha256(raw).hexdigest(),
            part=args.part,
            null_replicates=args.null_replicates,
            null_kinds=args.null_kinds,
        )
        args.out.write_text(json.dumps(out) + "\n", encoding="utf-8")
        return
    if args.command == "resize":
        out = build_resize_plan(plan, hashlib.sha256(raw).hexdigest())
        args.out.write_text(json.dumps(out) + "\n", encoding="utf-8")
        return
    if args.command == "count":
        print(len(tasks(plan)))
        return
    if args.command == "matching":
        start = _cpu_seconds()
        shares, head = _drawn(
            lambda: matching_shares(
                plan,
                args.geometry,
                Cell.parse(args.cell),
                args.magnitudes,
                args.replicates,
                first=args.first,
            )
        )
        shares |= {"commit": head, "cpu_seconds": _cpu_seconds() - start}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(shares, indent=1) + "\n", encoding="utf-8")
        return
    if args.command == "size":
        names = [g["name"] for g in plan["geometries"]]
        slot = names.index(args.geometry)
        geometry = geometry_from_json(plan["geometries"][slot])
        cell = Cell.parse(args.cell)
        model = plan_model(plan)
        start = _cpu_seconds()
        result, head = _drawn(
            lambda: size_cell(
                geometry, slot, cell, args.replicates, args.workers, sizing_rule(plan), model
            )
        )
        result |= {
            "commit": head,
            "sizing": sizing_rule(plan),
            "geometry": args.geometry,
            "cell": args.cell,
            "replicates": args.replicates,
            "cpu_seconds": _cpu_seconds() - start,
            "finished": datetime.now(UTC).isoformat(),
            **record_entries(model),
        }
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / f"{args.geometry}__{args.cell.replace(':', '-')}.json").write_text(
            json.dumps(result, indent=1) + "\n", encoding="utf-8"
        )
        return
    magnitudes = {}
    for f in sorted(args.sized.glob("*.json")):
        row = json.loads(f.read_text(encoding="utf-8"))
        magnitudes[f"{row['geometry']}|{row['cell']}"] = row
    if args.command == "task":
        task = tasks(plan)[args.index]
        name = f"{task['geometry']}__{task['cell'].replace(':', '-')}__{task['first']:05d}.json"
        target = args.out / name
        if target.exists():
            return  # a pack run again skips what it has recorded
        drawn, head = _drawn(lambda: run_block(plan, magnitudes, task))
        rows = [{**row, "commit": head} for row in drawn]
        args.out.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        partial.write_text(json.dumps(rows) + "\n", encoding="utf-8")
        partial.rename(target)
        return
    records = read_records(args.records)
    composed: dict[str, Any] = compose(plan, magnitudes, records)
    if "followup" in plan:
        composed["followup"] = compose_followup(records)
        if args.base_records is not None:
            composed["followup"]["crn"] = crn_check(records, read_records(args.base_records))
    args.out.write_text(json.dumps(composed, indent=1) + "\n", encoding="utf-8")


def matching_shares(
    plan: Mapping[str, Any],
    geometry_name: str,
    cell: Cell,
    magnitudes: Sequence[float],
    replicates: int,
    *,
    first: int = 0,
) -> dict[str, Any]:
    """Return, at each magnitude and replicate, how a cell's events were admitted and matched.

    Each replicate is the power task's own (replicate numbers ``first`` to ``first + replicates``
    − 1, the same draws at every magnitude), drawn under the plan's model with no view, so no
    feature is computed: what it records is each replicate's ``windows`` (:class:`ReplicateData`),
    and at each magnitude the mean share of events that kept ten matched baselines
    (:func:`full_share`). It is what the outage arm's central top is read from (amendment
    2026-12-09, eleventh entry: the lock-in run reads each replicate's share at the background
    alone, magnitude 0, and at each rung, and :func:`read_outage_ladder` reads them); no top is set
    here.

    Raises
    ------
    ValueError
        If the plan's model matches no baseline (:data:`DESIGN_MODEL`), so there is no match to
        read.
    """
    model = plan_model(plan)
    if model.pools is None:
        raise ValueError("a design run's plan matches no baseline: it has no matching share")
    names = [g["name"] for g in plan["geometries"]]
    slot = names.index(geometry_name)
    geometry = geometry_from_json(plan["geometries"][slot])
    by_magnitude: dict[str, Any] = {}
    for m in magnitudes:
        windows = [
            simulate(geometry, slot, cell, m, r, views=frozenset(), model=model).windows
            for r in range(first, first + replicates)
        ]
        by_magnitude[repr(float(m))] = {
            "events_full_share_mean": float(statistics.fmean(full_share(w) for w in windows)),
            "windows": windows,
        }
    return {
        "geometry": geometry_name,
        "cell": cell.name,
        "first": first,
        "replicates": replicates,
        **record_entries(model),
        "by_magnitude": by_magnitude,
    }


def read_records(directory: Path) -> dict[str, list[dict[str, Any]]]:
    """Return a records directory's rows by ``geometry|cell``, as the task files name them."""
    records: dict[str, list[dict[str, Any]]] = {}
    for f in sorted(directory.glob("*.json")):
        g, c, _ = f.stem.split("__")
        records.setdefault(f"{g}|{c.replace('-', ':', 1)}", []).extend(
            json.loads(f.read_text(encoding="utf-8"))
        )
    return records


if __name__ == "__main__":
    main()
