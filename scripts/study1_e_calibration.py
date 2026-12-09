r"""Calibrate E, §7.8-D2's roster-epoch count, on a synthetic main set (§9.5): driver and design note.

**RETIRED** (amendment 2026-12-08, seventh entry): §9.5 is retired and E is ten by rule. The
``--sizing-probe`` plan stays, for the reach probe its diagnostics entry cites; the real plan is
removed with ``s1-era-epoch-count-calibration``'s build. What follows is the superseded design.

**Why.** §7.8-D2's era check cuts the main set's daily header rosters into E epochs, places 200
pseudo-event sets an epoch within it, matches their baselines on the whole main set, and adopts
the era-augmented §4.5 match if any epoch fails. §9.5 (amendment 2026-12-05, second entry) sets E
before any main-set file is read: at each E ∈ {1, …, 10}, the check as §7.8-D2 runs it on a clean
synthetic archive and on one with a planted era imbalance, P(adopt) read on each, and E the
maximiser of P(adopt | planted) − P(adopt | clean), a tie to the smaller E. "The planted
mechanism, its placement and the replicate counts are fixed in a design note before any
replicate." This docstring is that note's design half; ``docs/drafts/s9_5_design_note.md`` carries
it with the prices and the questions left to the owner. The harness is
:mod:`gcpsig.controls.runners.e_calibration`.

**Decided (the owner, 2026-12-06; design notes 2026-12-06, fourth entry, item 7).**

- (a) *Rosters and coverage.* §9.4's geometry supplies the rosters and the event times: the 468
  parsed main-set events at their §5.3 headline windows (T = 900 s), 467 windows since a window
  two events register identically is read once (§4.2; the owner's decision of 2026-12-08, item
  25 (a): #116 is read through #115, through :func:`gcpsig.controls.era_freeze.main_set_plan`),
  and each egg with an egg-host period open, thinned at random year by year to at most 65 eggs.
  The thinning is §9.4's
  own draw, :func:`study1_battery_calibration.thin_rosters` at §9.4's lock-in seed
  (``study1_battery_lockin.lock_seed("central") + 7``, the central plan's thinning seed), drawn
  once; a year keeps the eggs on its events' thinned rosters. Each kept egg reports every second
  its period is open in that year, and no day is missing (:func:`~gcpsig.controls.runners.
  e_calibration.coverage_of`). The cut reads each day's roster, the eggs reporting on it; §4.5's
  matcher reads the per-second valid-cell index of the same coverage. §4.2's seven unsynchronised
  eggs are dropped from both, as the real header rosters and the real index drop them.
- (b) *The plant.* A smooth calendar drift in per-egg trial variance, linear over the main set:
  ``s(t) = 1 + a·(t − t0)/(t1 − t0)``, t0 = 2000-01-01T00:00Z, t1 = 2016-01-01T00:00Z. It is
  aligned with no E's cut. Each trial is drawn by inverse CDF from Binomial(200, ½) on a uniform
  drawn by counter (Philox4x64 at the egg and the second); the planted trial is
  ``100 + √s(t)·(x − 100)`` on the same uniform, so it has mean 100 and variance 50·s(t), and at
  ``a = 0`` it is the clean trial. (The variance law is ``VarianceInflationGenerator(s(t))``'s; its
  Gaussian marginal is not taken, so that the two archives share every draw and differ only by
  the drift. Kept by the owner's decision, Q4 below.)
- (d) *Ties* are exact equality of the two rates' difference, compared as fractions.

**Decided (the owner's decision, 2026-12-06; design notes 2026-12-06, sixth entry, item 2).** Six
of the note's questions, each the recommended answer, each as built:

- Q2: §9.4's year-by-year thinning as written; the year-cut artefact it leaves (every synthetic
  cut falls on 1 January) is disclosed with the result;
- Q3: the order §9.1, then §9.5's sizing, then §9.5's read, then K;
- Q4: the planted trial is the scaled binomial, (b) above;
- Q5: the read scores Test A on the era check's registered permutation seeds, shared with every
  other check of §9.5 and with the real check;
- Q6: ``a_max`` = 4 with 8 reads; a target out of reach in that bracket is reported and goes back
  to the owner, not widened here;
- Q11: §9.4's thinning comes before §4.2's unsynchronised eggs are removed.

Decided earlier (the fifth entry, item 3): the pilot runs one trial redraw (Q8), and the era check
runs on its two engine changes in §9.5 and in the real check (Q9). Decided later (the ninth entry,
item 1): the real run's sizing scores on the era check's sum engine (Q12), about 160 core-hours at
its default counts instead of about 6,060; the pilot, built and submitted before that decision,
keeps production's engine for its sizing. Open, for the real run and not the pilot: Q1 (G, or E
fixed by rule), Q7 (R) and Q10 (the egg-host locked file).

**The size of the plant.** ``a`` is the magnitude at which the headline's pooled Test A on the
synthetic main set has Type-I 0.10: all 467 windows at their registered places, each against its
§4.5 baselines matched on the coverage index (registry order, occupancy, the Phase-3 matcher),
pooled, linear kernel, L = 5, T = 900 s, τ_s = 3, the selected c, B = 10,000, Type-I the share of
p < 0.05. A real run scores it on the era check's sum engine (Q12, below, "Its engines"), the
pilot on production's. Each sizing replicate draws its own match and its own trials (streams
9_503 and 9_504); every magnitude reads the same replicates and the same permutation seeds
(9_505), so the steps compare paired counts. The bisection (:func:`~gcpsig.controls.runners.e_calibration.sizing_state`)
reads ``a_max`` first, and if its Type-I is below 0.10 stops and reports the target unreachable in
the bracket; otherwise it bisects ``[0, a_max]`` for ``steps`` reads in all, and ``a`` is the
smallest magnitude read with Type-I ≥ 0.10. Defaults: 400 replicates, ``a_max = 4``, 8 reads.

**The read.** For each E in the grid and each placement set g of G:

1. The cut at E of the coverage's daily rosters (:func:`gcpsig.controls.era_freeze.cut_main_set`)
   and each epoch's registered events.
2. Each group's 200 placements, §6.8.2's within the group's span with §4.5 baselines from the
   whole main set, the Phase-5 draw sharing the matcher's stream and an event with an empty match
   drawn again (:func:`~gcpsig.controls.era_freeze.draw_group_placement`), on the stream
   ``(9_501, E, g, first epoch, last epoch, replicate)``; then §7.8-D2's merge rule on their
   baseline floors (:func:`~gcpsig.controls.era_freeze.merge_plan`), drawing a merged group's
   placements when the rule asks for them.
3. For each trial redraw d: both archives on the trial key ``(9_502, g, d)``, the same at every E,
   the planted one at the sized ``a``. Each replicate is scored as the era check's driver scores
   it (features, the replicate contract, Test A at c and B = 10,000, the check's own permutation
   seeds) and each archive's check is §7.8-D2's verdict on its p-values, both conjuncts
   unadjusted across epochs (:func:`~gcpsig.controls.runners.era_check.era_check_verdict`).

So the placements and their matches are shared by both archives and every redraw, the trial
streams by every E, and the planted archive is the clean one under the plant: every difference the
read takes is paired. P(adopt | archive, E) is the share of the G × redraws checks that adopt.
The selection is :func:`~gcpsig.controls.runners.e_calibration.select_epoch_count`.

**Seeds** (:data:`SEED`). A real run draws from ``RNG_SEED`` on §9.5's streams 9_501–9_505, and
scores Test A on the era check's own permutation seeds
(:func:`~gcpsig.controls.runners.era_check.era_check_seed`, ``RNG_SEED``), as the check registers
them. The pre-R pilot draws everything from
:data:`~gcpsig.controls.runners.e_calibration.MEASUREMENT_SEED` (2026120621), and the sizing reach
probe from :data:`~gcpsig.controls.runners.e_calibration.PROBE_SEED` (2026120701), each a dated
measurement's own seed (amendment 2026-10-08), fixed here before any replicate.

**c.** A real run reads §9.1's selected c from the event-set verdict (``--event-set-verdict``,
``result.selection.selected_c``). The order is §9.1, then §9.5's sizing, then its read, then K,
which writes the selected E to ``configs/registered.yaml``. The pilot runs at c = 0.5, the
provisional value (``docs/phase6_diagnostics.md`` 2026-08-24; register S10); c does not move a
price.

**The pilot** (``plan --pilot``): E = 10 alone (the most merging), one placement set, one trial
redraw (the owner's decision of 2026-12-06, the note's Q8), both archives, at a provisional plant
``a = 1`` (variance doubled by the span's end); 4 sizing replicates at the bisection's first two
magnitudes (``a_max`` = 4, then 2). Every record carries its seed, commit, and each piece's wall
seconds and peak memory: ``matching`` for a placement or a sizing match, ``features_<archive>``
and ``test_a_<archive>`` for a scored replicate, ``features`` and ``test_a`` for a sizing p. It
measures prices. Its P(adopt) and Type-I are reported, as one check an archive and four
replicates read, and select nothing. Priced at about 103 core-hours from the pieces measured on
Vanda (``docs/phase6_diagnostics.md`` 2026-12-06, second entry; the note's §11): about 77 of
placements, 10.5 of checks and 15.7 of sizing.

**The sizing reach probe** (``plan --sizing-probe``; 2026-12-07). The pilot's sizing read 0 of 4
at a = a_max = 4 (``docs/phase6_diagnostics.md`` 2026-12-07), which four replicates cannot tell
from the 0.10 target. If the real sizing reads below 0.10 there, §9.5 selects no E and returns to
the owner (amendment 2026-12-07, third entry), so the owner measures that fork before choosing G
and R: the sizing's first read alone, as a dated pre-R measurement. Fixed here before any
replicate (:data:`PROBE_SHAPE`):

- the real sizing's geometry: every main-set event on the pinned registry snapshot at its
  registered window, against §4.5 baselines matched on the coverage index, and the egg-host
  snapshot the pilot read (``--snapshot`` under the draft mapping's pin; a locked file is refused);
- the headline's pooled Test A on the sum engine (the real sizing's, Q12), B = 10,000, c = 0.5 (the
  provisional c every §9.5 price was measured at);
- 400 replicates read at a = 4 (one read, no bisection), each with its own match and trials, on
  §9.5's sizing streams 9_503 to 9_505;
- beside it, the owner's diagnostic reads beyond the bracket (2026-12-07): a = 40 and a = 400
  (:data:`~gcpsig.controls.runners.e_calibration.PROBE_DIAGNOSTIC_MAGNITUDES`) on the same 400
  replicates, each replicate's match drawn once and read at all three magnitudes with its one
  trial key and one permutation seed, so the three reads are paired;
- its own seed, :data:`~gcpsig.controls.runners.e_calibration.PROBE_SEED` (2026120701), fixed in
  code before any replicate and different from every other §9.5 seed. The diagnostic reads add no
  stream: each stream is keyed by the replicate alone, so the read at a = 4 is the one a probe
  without them draws.

It refuses another span, registry, B, the locked egg-host file or any flag its shape fixes.
``size`` reads each replicate at every magnitude owed (:func:`sizing_reads_owed`).
``compose`` writes ``OUT/sizing_probe.json`` under
:data:`~gcpsig.controls.runners.e_calibration.SIZING_PROBE_ID`, not §9.5's verdict: the read at
a = 4, its Type-I (the share of p < 0.05) with its Clopper–Pearson interval, and whether it reaches
0.10 by the bisection's own rule (:func:`~gcpsig.controls.runners.e_calibration.sizing_reach`),
decided there alone; the reads at a = 40 and 400 as ``diagnostic_beyond_bracket``, each Type-I with
its interval, recorded as diagnosis that decides nothing (``decides`` false, no ``reaches``); and
each replicate's mean span position, events against baselines, from its match
(:func:`~gcpsig.controls.runners.e_calibration.span_positions`), so the drift's first-order
contrast ``a·(b − e)/(1 + a·e)`` sits beside each rate. It sizes no plant, places and checks
nothing, and selects nothing. Priced at about 112 core-hours from the pilot's pieces: each
replicate's match once (735 s, about 82 core-hours) and each magnitude's features and Test A
(81 + 10 s, about 10 core-hours a magnitude), 400 × (735 + 3 × 91) s.

**Its engines.** The checks score as the era check scores (the owner's decision of 2026-12-06,
design notes fifth entry, item 3): each window's feature at depth 5 without the echo, and Test A
by sufficient sums (``docs/optimization_ledger.md`` rows 25 and 26; measured against production
at its geometry, ``docs/phase6_diagnostics.md`` 2026-12-06, second entry). The sizing is the
headline's pooled Test A, and its engine is fixed by the run's kind (:data:`SIZING_ENGINE`),
written into the plan (``sizing_engine``) and into every sizing record (``engine``):

- a real run's sizing scores on the era check's sum engine, ``linear_sum_permutation_test`` on the
  same φ-weighted features, B and permutation seeds (stream 9_505) as production's would read (the
  owner's decision of 2026-12-06, Q12; design notes ninth entry). At 468 + 4,680 rows it is about
  9.8 s a replicate on Vanda against production's 6,646 s. Its evidence at the sizing's geometry
  is 20 replicates with no p changed (row 26), with a measurement of at least 100 more prepared
  (``scripts/study1_era_engine_bench.py``'s ``sizing`` step), not yet run;
- a synthetic stand-in, a dry run of the real one, does the same;
- the pilot's keeps production's engine (``run_test_a_on_features``), as it was built and submitted
  before Q12 was answered.

Headline Test A on the archive keeps production's engine. ``size`` refuses a plan whose engine is
not its kind's (a plan written before the field existed among them), and ``compose`` a sizing
record scored on another engine than the plan's.

Steps
-----
- ``plan --registry R (--egghosts LOCKED | --snapshot S) --out OUT (--real | --pilot |
  --synthetic-stand-in | --sizing-probe)``: the geometry, the coverage, the cut at every E of the grid, the seeds,
  the counts, c, the plant's bracket and the sizing's engine, written once to ``OUT/plan.json``.
  Reads no archive file. A real run also takes ``--central-plan`` (§9.4's lock-in central plan,
  whose thinned rosters must be this plan's) and ``--event-set-verdict``. It refuses up front,
  before it loads the registry or reads §9.1's verdict, what ``compose`` would refuse days later: an
  egg-host file whose sha256 is not the one the auxiliary manifest pins
  (:func:`~gcpsig.controls.runners.e_calibration.egghosts_failures`, which raises
  :class:`~gcpsig.controls.runners.e_calibration.EggHostsNotLockedError` while the manifest pins
  none), and a sizing count other than the registered one
  (:data:`~gcpsig.controls.runners.e_calibration.SIZING_REPLICATES`, read through
  :data:`~gcpsig.controls.runners.e_calibration.REGISTERED_ECHO` as ``compose`` reads it).
- ``place --task K --tasks N --workers W --out OUT``: one round of the placements the merge rule
  needs next, at every E and set. Exits 4 while another round is owed, 0 once every plan is
  decided.
- ``size --task K --tasks N --workers W --out OUT``: the sizing matches not yet drawn, and the p of
  each replicate at the bisection's next magnitude, on the plan's engine (on a probe's plan, with
  its diagnostic reads in the same round, every magnitude on the replicate's one match). Exits 4
  while another magnitude is owed.
- ``run --task K --tasks N --workers W --out OUT``: every replicate of every check owed, on both
  archives. A real run's plant is the sized ``a``; the pilot's its provisional one.
- ``compose --out OUT``: the rates, the selection (a real or stand-in run over the whole grid), the
  sizing path and its engine, the plan's construction (``config_echo``) and the prices by piece,
  written once to ``OUT/e_calibration.json`` as a lock-in verdict
  (:class:`~gcpsig.controls.runners.e_calibration.ECalibrationResult` under
  :data:`~gcpsig.controls.runners.e_calibration.E_CALIBRATION_ID`, with its import manifest) and
  read back as K's writer reads it (:func:`~gcpsig.controls.runners.e_calibration.
  verdict_failures`). It refuses a plan written at another commit, a record without its seed, its
  commit or its pieces' timings, and a sizing record scored on another engine than the plan's. A
  real run or a stand-in whose plant is out of reach in the bracket (Q6) has no check to read: its
  verdict records the sizing and selects nothing, and K's writer refuses it as undecided. So does
  one whose largest P(adopt | planted) − P(adopt | clean) is zero or below: no E is selected
  (amendment 2026-12-07, third entry). The verdict records which (``no_selection``).
  On a sizing reach probe's plan it writes the probe's own record instead
  (``OUT/sizing_probe.json``, above).
- ``status --out OUT``: what is recorded.

Each recording step refuses a tree that cannot vouch for a run and checks nothing moved before each
record (:func:`gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.runners.
_verdict.unmoved`). Any refusal exits 1.

**The order** (2026-12-07; the design note's §14). §9.5 runs after the registration commit R and
before K, which writes the E it selects (the order §9.1, §9.5's sizing, its read, K: Q3). A real
run's ``plan`` and ``compose`` each refuse outside that window, exiting 3 before they read or write
anything, unless the pre-registration records R, the step's commit contains it, ``src/`` and this
driver are R's, and no commit has added ``configs/registered.yaml``
(:func:`gcpsig.acquisition.phase1_run.read_lock_state`,
:func:`~gcpsig.controls.runners.e_calibration.order_failures`); each records the lock state it was
admitted under. The pilot and a stand-in are dated measurements and dry runs on synthetic data,
and take neither. K's writer reads the selected E from a real run's verdict alone, tied to R by the
lock-in gate's import tie (``registered_writer``, ``era_check.epoch_count``).

The real run's job is ``scripts/hpc/lockin/study1_e_calibration.pbs``.

The pilot's job is ``scripts/hpc/calibration/study1_e_calibration_pilot.pbs``, and the sizing
reach probe's ``scripts/hpc/calibration/study1_e_sizing_probe.pbs``.

References
----------
- ``docs/pre_registration.md`` §9.5, §7.8-D2, §9.4 (Geometry), §6.8.2, §4.5, §6.1; amendment
  2026-12-05 (second entry); ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry).
- ``docs/phase3_diagnostics.md`` 2026-12-06: the matcher's read at the main set's scale.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import multiprocessing
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_battery_lockin as lockin

import gcpsig.controls.era_freeze as ef
import gcpsig.controls.runners.e_calibration as ec
import gcpsig.controls.runners.null_control_records as store
from gcpsig.acquisition.phase1_run import (
    REGISTRY_SNAPSHOT_SHA256,
    ContactOrderError,
    read_lock_state,
)
from gcpsig.acquisition.registry import EventRegistry, load_event_registry
from gcpsig.alternatives import egghosts as eh
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import (
    read_verdict_envelope,
    start_state,
    unmoved,
    write_verdict,
)
from gcpsig.controls.runners.aggregator import EVENT_SET_CONTROL_ID
from gcpsig.controls.runners.era_check import MergedEpoch
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, match_contrast
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE

_REPO = Path(__file__).resolve().parents[1]
PLAN_FILE = "plan.json"
RESULT_FILE = "e_calibration.json"
#: ``place`` and ``size``'s exit while another round is owed.
PENDING = 4
#: The exit of a refusal by the Lock-in clause's order, as the other lock-in drivers exit.
ORDER_REFUSED = 3
REAL, PILOT, STAND_IN = ec.REAL_KIND, ec.PILOT_KIND, ec.STAND_IN_KIND
PROBE = ec.PROBE_KIND
PROBE_RESULT_FILE = "sizing_probe.json"
#: §9.4's thinning: "at most 65 eggs, the late-era network size of §6.8.7", every main-set year.
NETWORK_SIZE: Final[int] = 65
#: §9.4's central plan's geometry the gates read.
THINNED_GEOMETRY: Final[str] = "main_thinned"
#: The defaults a real run reads; each is the owner's to change in the note before any replicate.
DEFAULT_SETS: Final[int] = 4
DEFAULT_REDRAWS: Final[int] = 100
#: The sizing's 400 replicates a read: the registered count, which a real verdict's reader holds.
DEFAULT_SIZING_REPLICATES: Final[int] = ec.SIZING_REPLICATES
DEFAULT_SIZING_STEPS: Final[int] = ec.SIZING_STEPS
DEFAULT_A_MAX: Final[float] = ec.A_MAX
#: The pilot's shape, fixed in the note before any replicate.
PILOT_SHAPE: Final[dict[str, Any]] = {
    "epochs": [10],
    "sets": 1,
    "redraws": 1,
    "sizing_replicates": 4,
    "sizing_steps": 2,
    "a_max": DEFAULT_A_MAX,
    "magnitude": 1.0,
    "c_phi": ec.PILOT_C_PHI,
}
PILOT_REASON = (
    "the pre-R pilot of §9.5: a dated measurement at its own seed, provisional c and plant; it "
    "prices the pieces and selects nothing"
)
#: The sizing reach probe's shape (2026-12-07), fixed before any replicate: the sizing's first read
#: alone, at the bracket's top a_max = 4, on the real sizing's 400 replicates, no bisection (one
#: read), at the provisional c every §9.5 price was measured at; and beside it the owner's
#: diagnostic reads beyond the bracket, a = 40 and 400, on the same replicates, matches and seeds,
#: which decide nothing. No E is read: it places and checks nothing.
PROBE_SHAPE: Final[dict[str, Any]] = {
    "epochs": [],
    "sets": 1,
    "redraws": 1,
    "sizing_replicates": ec.SIZING_REPLICATES,
    "sizing_steps": 1,
    "a_max": ec.A_MAX,
    "magnitude": None,
    "c_phi": ec.PILOT_C_PHI,
    "diagnostic_magnitudes": list(ec.PROBE_DIAGNOSTIC_MAGNITUDES),
}
PROBE_REASON = (
    "§9.5's sizing reach probe: a dated pre-R measurement at its own seed and the provisional c, "
    "the sizing's first read alone; it sizes no plant and selects nothing"
)
#: The plan's flags the probe's fixed shape replaces, which it refuses rather than ignore.
PROBE_FIXED: Final[tuple[str, ...]] = (
    "epochs",
    "sets",
    "redraws",
    "sizing_replicates",
    "sizing_steps",
    "a_max",
    "magnitude",
    "c_phi",
    "replicates",
    "exploratory_reason",
    "central_plan",
    "event_set_verdict",
)
#: The sizing's Test A engine by the run's kind (:func:`gcpsig.controls.runners.e_calibration.
#: sizing_p`): the era check's sum engine in a real run (the owner's decision of 2026-12-06, Q12;
#: design notes ninth entry) and in a stand-in, its dry run; production's in the pilot, which was
#: built and submitted before Q12 was answered. Written into the plan and every sizing record.
SIZING_ENGINE: Final[dict[str, str]] = {
    REAL: ec.SIZING_ENGINE_SUM,
    STAND_IN: ec.SIZING_ENGINE_SUM,
    PILOT: ec.SIZING_ENGINE_PRODUCTION,
    PROBE: ec.SIZING_ENGINE_SUM,
}
#: Each kind's seed: ``RNG_SEED`` for a real run and its stand-in, and each dated measurement's own
#: (amendment 2026-10-08), the pilot's and the sizing reach probe's, fixed in code before any
#: replicate.
SEED: Final[dict[str, int]] = {
    REAL: RNG_SEED,
    STAND_IN: RNG_SEED,
    PILOT: ec.MEASUREMENT_SEED,
    PROBE: ec.PROBE_SEED,
}

_REFUSED = (
    ValueError,
    TypeError,
    FileExistsError,
    FileNotFoundError,
    RuntimeError,
    KeyError,
    LookupError,
    ProtocolViolationError,
)
_WORKER: dict[str, Any] = {}


# ----------------------------------------------------------------------------------- plumbing


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read(path: Path) -> dict[str, Any]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path} is not a JSON object")
    return doc


def _write_once(path: Path, doc: Mapping[str, Any], commit: str) -> None:
    unmoved(commit, Path(__file__))
    write_exclusive(path, (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def _plan(out: Path) -> dict[str, Any]:
    plan = _read(out / PLAN_FILE)
    if plan.get("control_id") != ec.E_CALIBRATION_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a §9.5 plan")
    return plan


def _span(plan: Mapping[str, Any]) -> tuple[date, date]:
    return date.fromisoformat(plan["first"]), date.fromisoformat(plan["last"])


def admit_calibration_order() -> dict[str, Any]:
    """Refuse a real run's step outside the Lock-in clause's window for §9.5: after R, before K.

    Returns the lock state the step was admitted under, which the plan and the verdict record.

    Raises
    ------
    ContactOrderError
        Listing :func:`~gcpsig.controls.runners.e_calibration.order_failures`: R missing from the
        pre-registration or from the step's history, ``src/`` or this driver not R's, or K there.
    """
    state = read_lock_state(_REPO, driver=Path(__file__))
    failures = ec.order_failures(state)
    if failures:
        raise ContactOrderError("§9.5's real run runs after R and before K: " + "; ".join(failures))
    return state.as_record()


def _admitted(kind: str) -> dict[str, Any] | None:
    """Admit a real step by the Lock-in clause's order, exiting 3 if it refuses; else ``None``."""
    if kind != REAL:
        return None
    try:
        return admit_calibration_order()
    except ContactOrderError as refused:
        print(f"refused by the Lock-in clause's order: {refused}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None


def _pool_map(fn: Callable[[Any], Any], units: Sequence[Any], workers: int, write: Any) -> None:
    if workers <= 1:
        for unit in units:
            write(fn(unit))
        return
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = [pool.submit(fn, unit) for unit in units]
        for future in as_completed(futures):
            write(future.result())


def _mine(units: Sequence[Any], task: int, tasks: int) -> list[Any]:
    if not 0 <= task < tasks:
        raise ValueError(f"--task {task} is outside 0 .. {tasks - 1}")
    return [u for k, u in enumerate(units) if k % tasks == task]


def _write(out: Path, directory: str, record: Mapping[str, Any], commit: str) -> None:
    store.write_record(
        out,
        directory,
        record,
        commit=commit,
        contact=None,
        unmoved=lambda: unmoved(commit, Path(__file__)),
    )


# -------------------------------------------------------------------------------------- plan


def _locked_source(path: Path) -> dict[str, str]:
    """Return the plan's record of the locked egg-host file it reads (:func:`eh.locked_source`)."""
    return eh.locked_source(path)


def _periods(args: argparse.Namespace) -> tuple[list[eh.Period], dict[str, Any]]:
    """Return the egg-host periods: the locked file, or the snapshot under the draft mapping.

    Read through :func:`eh.read_plan_periods`, as §9.4's harness reads them.
    """
    if not (args.egghosts or args.snapshot):
        raise ValueError("give --egghosts (the locked file) or --snapshot (a draft)")
    return eh.read_plan_periods(
        egghosts=Path(args.egghosts) if args.egghosts else None,
        snapshot=None if args.egghosts else Path(args.snapshot),
        mapping_path=Path(__file__).resolve().parents[1] / "configs" / "device_family_mapping.yaml",
    )


def thinned_rosters(
    periods: Sequence[eh.Period], planned: Sequence[PlannedWindow]
) -> tuple[dict[int, tuple[int, ...]], dict[int, list[int]]]:
    """Return §9.4's thinned roster of each event and the eggs each year keeps.

    An event's roster is every egg with a period open at its start; the thinning is §9.4's draw
    (:func:`study1_battery_calibration.thin_rosters`) at its lock-in seed, 65 eggs a year.
    """
    starts = {w.event_id: w.t_start for w in planned}
    rosters = {
        e: tuple(sorted({p.egg_id for p in periods if p.covers(t)})) for e, t in starts.items()
    }
    years = {e: t.year for e, t in starts.items()}
    sizes = dict.fromkeys(sorted(set(years.values())), NETWORK_SIZE)
    thinned = cal.thin_rosters(rosters, years, sizes, lockin.lock_seed("central") + 7)
    kept: dict[int, set[int]] = {}
    for e, roster in thinned.items():
        kept.setdefault(years[e], set()).update(roster)
    return thinned, {y: sorted(eggs) for y, eggs in sorted(kept.items())}


def central_plan_failures(
    doc: Mapping[str, Any], thinned: Mapping[int, Sequence[int]], planned: Sequence[PlannedWindow]
) -> list[str]:
    """Return how §9.4's central plan's thinned geometry differs from this plan's; empty if not."""
    failures: list[str] = []
    if int(doc.get("seed", -1)) != lockin.lock_seed("central"):
        failures.append("the central plan was not built at §9.4's lock-in seed")
    geometry = next(
        (g for g in doc.get("geometries", []) if g.get("name") == THINNED_GEOMETRY), None
    )
    if geometry is None:
        return [*failures, f"the central plan has no {THINNED_GEOMETRY} geometry"]
    theirs = {
        int(e["event_id"]): (datetime.fromisoformat(e["t_start"]), tuple(e["eggs"]))
        for e in geometry["events"]
    }
    ours = {w.event_id: (w.t_start, tuple(thinned[w.event_id])) for w in planned}
    if set(theirs) != set(ours):
        failures.append(f"events differ: {sorted(set(theirs) ^ set(ours))[:10]}")
    for e in sorted(set(theirs) & set(ours)):
        if theirs[e] != ours[e]:
            failures.append(f"event {e}: its start or thinned roster differs")
    return failures


def _registry(plan: Mapping[str, Any]) -> tuple[EventRegistry, list[PlannedWindow]]:
    path = Path(plan["registry"])
    if _sha256(path) != plan["registry_sha256"]:
        raise ValueError(f"{path} is not the registry the plan was written on")
    registry = load_event_registry(path)
    first, last = _span(plan)
    planned = [w for w in ef.main_set_plan(registry) if first <= w.t_start.date() <= last]
    return registry, planned


def _selected_c(path: Path) -> float:
    envelope = read_verdict_envelope(path)
    if envelope.get("control_id") != EVENT_SET_CONTROL_ID:
        raise ValueError("the event-set verdict is not the event-set calibration's")
    selected = envelope["result"]["selection"]["selected_c"]
    if selected is None:
        raise ValueError("the event-set calibration selected no c")
    return float(selected)


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the geometry, the coverage, the cuts, the seeds and the counts, once."""
    commit = _start()
    out = Path(args.out)
    kind = REAL if args.real else PILOT if args.pilot else PROBE if args.sizing_probe else STAND_IN
    lock_state = _admitted(kind)
    shape: dict[str, Any] = {
        "epochs": list(args.epochs or ec.E_GRID),
        "sets": args.sets if args.sets is not None else DEFAULT_SETS,
        "redraws": args.redraws if args.redraws is not None else DEFAULT_REDRAWS,
        "sizing_replicates": args.sizing_replicates or DEFAULT_SIZING_REPLICATES,
        "sizing_steps": args.sizing_steps or DEFAULT_SIZING_STEPS,
        "a_max": args.a_max if args.a_max is not None else DEFAULT_A_MAX,
        "magnitude": args.magnitude,
        "c_phi": args.c_phi,
    }
    reason = args.exploratory_reason
    if kind == PILOT:
        shape = {**PILOT_SHAPE, "epochs": list(PILOT_SHAPE["epochs"])}
        reason = PILOT_REASON
    if kind == PROBE:
        given = [
            f"--{name.replace('_', '-')}" for name in PROBE_FIXED if getattr(args, name) is not None
        ]
        if given:
            raise ValueError(f"the sizing reach probe's shape is fixed; it takes none of {given}")
        shape = {
            **PROBE_SHAPE,
            "epochs": list(PROBE_SHAPE["epochs"]),
            "diagnostic_magnitudes": [float(a) for a in PROBE_SHAPE["diagnostic_magnitudes"]],
        }
        reason = PROBE_REASON
    replicates = args.replicates or ef.PLACEMENTS_PER_EPOCH
    permutations = args.permutations or B_PREREG
    first = date.fromisoformat(args.first) if args.first else MAIN_SET[0]
    last = date.fromisoformat(args.last) if args.last else MAIN_SET[1]
    if kind == REAL:
        if reason is not None:
            raise ValueError("a real run takes no exploratory reason")
        if (first, last) != MAIN_SET or replicates != ef.PLACEMENTS_PER_EPOCH:
            raise ValueError("a real run reads the whole main set at 200 placements a group")
        if permutations != B_PREREG or shape["epochs"] != list(ec.E_GRID):
            raise ValueError("a real run reads B = 10,000 at every E of §9.5's grid")
        if not (args.egghosts and args.central_plan and args.event_set_verdict):
            raise ValueError(
                "a real run reads the locked egg-host file, §9.4's central plan and §9.1's c"
            )
        if _sha256(Path(args.registry)) != REGISTRY_SNAPSHOT_SHA256:
            raise ValueError("a real run reads the pinned registry snapshot")
        if shape["magnitude"] is not None or shape["c_phi"] is not None:
            raise ValueError("a real run's plant is sized and its c is §9.1's")
        if (shape["a_max"], shape["sizing_steps"]) != (ec.A_MAX, ec.SIZING_STEPS):
            raise ValueError(
                "a real run sizes in the bracket the owner decided (Q6): a_max 4, 8 reads"
            )
        # What compose refuses (2026-12-07), refused here before anything runs: the sizing count
        # compose reads against, and the egg-host file the auxiliary manifest pins (raising
        # EggHostsNotLockedError while it pins none).
        registered = ec.REGISTERED_ECHO["sizing_replicates"]
        if shape["sizing_replicates"] != registered:
            raise ValueError(f"a real run sizes at {registered} replicates a read (§9.5)")
        refused = ec.egghosts_failures({"egghosts": _locked_source(Path(args.egghosts))})
        if refused:
            raise ValueError("a real run reads the locked egg-host file: " + "; ".join(refused))
        shape["c_phi"] = _selected_c(Path(args.event_set_verdict))
    elif kind == PROBE:
        # The real sizing's geometry and B: the whole main set's events on the pinned registry
        # snapshot, each against §4.5 baselines on the coverage index, at B = 10,000.
        if (first, last) != MAIN_SET or permutations != B_PREREG:
            raise ValueError("the sizing reach probe reads the whole main set at B = 10,000")
        if _sha256(Path(args.registry)) != REGISTRY_SNAPSHOT_SHA256:
            raise ValueError("the sizing reach probe reads the pinned registry snapshot")
        if args.egghosts:
            raise ValueError(
                "the sizing reach probe reads the egg-host snapshot the pilot read (--snapshot, "
                "under the mapping's pin), not a locked file"
            )
    elif kind == STAND_IN:
        if shape["c_phi"] is None:
            raise ValueError("a stand-in run takes --c-phi")
        below = replicates < ef.PLACEMENTS_PER_EPOCH or permutations < B_PREREG
        if below and not reason:
            raise ValueError("a stand-in below 200 placements or B = 10,000 takes a reason")
    if any(e not in ec.E_GRID for e in shape["epochs"]):
        raise ValueError(f"every E must be on §9.5's grid {ec.E_GRID}")
    if shape["sets"] < 1 or shape["redraws"] < 1:
        raise ValueError("at least one placement set and one redraw")
    seed = SEED[kind]
    registry_path = Path(args.registry)
    registry = load_event_registry(registry_path)
    planned = [w for w in ef.main_set_plan(registry) if first <= w.t_start.date() <= last]
    periods, source = _periods(args)
    thinned, kept = thinned_rosters(periods, planned)
    central = None
    if args.central_plan:
        failures = central_plan_failures(_read(Path(args.central_plan)), thinned, planned)
        if failures:
            raise ValueError("§9.4's central plan is not this geometry: " + "; ".join(failures[:5]))
        central = _sha256(Path(args.central_plan))
    coverage = ec.coverage_of(periods, kept, first_day=first, last_day=last)
    rosters = coverage.header_rosters({"coverage": "synthetic, §9.5 fork (a)", **source})
    cuts = {}
    for n in ec.E_GRID:
        cut = ef.cut_main_set(rosters, n)
        calendar = RosterEpochs.from_cut(cut)
        events = ef.events_by_epoch(planned, calendar)
        cuts[str(n)] = {
            "epochs": calendar.as_record(),
            "event_counts": {label: len(events[label]) for label in calendar.labels},
            "disagreement": cut.disagreement,
            "optimum_unique": cut.optimum_unique,
        }
    doc = {
        "control_id": ec.E_CALIBRATION_ID,
        "kind": kind,
        "git_commit": commit,
        "seed": seed,
        "first": first.isoformat(),
        "last": last.isoformat(),
        "registry": str(registry_path.resolve()),
        "registry_sha256": _sha256(registry_path),
        "events": len(planned),
        "egghosts": source,
        "central_plan_sha256": central,
        "thinning": {"seed": lockin.lock_seed("central") + 7, "network_size": NETWORK_SIZE},
        "kept_by_year": {str(y): eggs for y, eggs in kept.items()},
        "coverage": coverage.as_record(),
        "rosters_sha256": rosters.as_record()["rosters_sha256"],
        "cuts": cuts,
        "replicates": replicates,
        "n_permutations": permutations,
        "exploratory_reason": reason,
        "sizing_engine": SIZING_ENGINE[kind],
        "lock_state": lock_state,
        **shape,
    }
    out.mkdir(parents=True, exist_ok=True)
    _write_once(out / PLAN_FILE, doc, commit)
    shown = {n: cuts[str(n)]["event_counts"] for n in shape["epochs"]}
    print(
        f"planned {kind}: {len(planned)} events, seed {seed}, c = {shape['c_phi']}, sizing on the "
        f"{doc['sizing_engine']} engine; cuts {shown}"
    )
    return 0


# --------------------------------------------------------------------------------- placements


def _calendar(plan: Mapping[str, Any], n: int) -> tuple[RosterEpochs, list[tuple[str, int]]]:
    cut = plan["cuts"][str(n)]
    calendar = RosterEpochs.from_record(cut["epochs"])
    return calendar, [(label, int(cut["event_counts"][label])) for label in calendar.labels]


def _placement_dir(n: int, g: int, label: str) -> str:
    return f"placements/E{n:02d}/g{g:02d}/{label}"


def _placed(out: Path, commit: str, n: int, g: int, replicates: int) -> ef.Placed:
    def placed(members: tuple[str, ...]) -> int | None:
        directory = _placement_dir(n, g, ef.group_label(members))
        if store.recorded_by_commit(out, directory, replicates).get(commit, 0) < replicates:
            return None
        return min(
            ef.set_baselines(r) for r in store.read_records(out, directory, replicates, commit)
        )

    return placed


def merge_plans(
    out: Path, plan: Mapping[str, Any], commit: str
) -> tuple[dict[tuple[int, int], tuple[MergedEpoch, ...]], list[tuple[int, int, tuple[str, ...]]]]:
    """Return each decided (E, set)'s merge plan, and the groups still owed placements."""
    decided: dict[tuple[int, int], tuple[MergedEpoch, ...]] = {}
    owed: list[tuple[int, int, tuple[str, ...]]] = []
    for n in plan["epochs"]:
        _, counts = _calendar(plan, n)
        for g in range(int(plan["sets"])):
            placed = _placed(out, commit, n, g, int(plan["replicates"]))
            pending = ef.pending_groups(counts, placed)
            if pending:
                owed.extend((n, g, members) for members in pending)
            else:
                decided[(n, g)] = ef.merge_plan(counts, placed)
    return decided, owed


def _place_one(unit: tuple[int, int, tuple[str, ...], int]) -> dict[str, Any]:
    n, g, members, replicate = unit
    w = _WORKER
    calendar, _ = _calendar(w["plan"], n)
    started = time.perf_counter()
    placement = ef.draw_group_placement(
        w["registry"],
        w["planned"],
        calendar,
        members,
        index=w["index"],
        pool=_span(w["plan"]),
        replicate=replicate,
        rng=ec.placement_rng(w["seed"], n, g, ec.group_positions(calendar, members), replicate),
    )
    matching = {"wall_s": time.perf_counter() - started, "peak_rss_gb": ec.peak_rss_gb()}
    record = ef.placement_record(members, replicate, placement)
    return {**record, "E": n, "set": g, "seed": w["seed"], "pieces": {"matching": matching}}


def _index(plan: Mapping[str, Any]) -> ArchiveIndex:
    return ec.Coverage.from_record(plan["coverage"]).index()


def cmd_place(args: argparse.Namespace) -> int:
    """Draw this task's share of the placements the merge rule needs next, at every E and set."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    _, owed = merge_plans(out, plan, commit)
    if not owed:
        print("every merge plan is decided")
        return 0
    replicates = int(plan["replicates"])
    units = [(n, g, m, r) for n, g, m in owed for r in range(replicates)]
    todo = [
        u
        for u in _mine(units, args.task, args.tasks)
        if not store.recorded(out, _placement_dir(u[0], u[1], ef.group_label(u[2])), u[3], commit)
    ]
    print(f"owed {[(n, g, ef.group_label(m)) for n, g, m in owed]}; {len(todo)} placements here")
    registry, planned = _registry(plan)
    _WORKER.update(
        plan=plan, registry=registry, planned=planned, index=_index(plan), seed=plan["seed"]
    )
    started = time.monotonic()

    def write(record: dict[str, Any]) -> None:
        _write(out, _placement_dir(record["E"], record["set"], record["group"]), record, commit)
        print(
            f"E{record['E']} g{record['set']} {record['group']} {record['replicate']}: "
            f"{time.monotonic() - started:.0f} s",
            flush=True,
        )

    _pool_map(_place_one, todo, args.workers, write)
    _, owed = merge_plans(out, plan, commit)
    return PENDING if owed else 0


# ------------------------------------------------------------------------------------- sizing


def _sizing_dir(magnitude: float | None) -> str:
    return "sizing/match" if magnitude is None else f"sizing/a{magnitude!r}"


def sizing_rates(out: Path, plan: Mapping[str, Any], commit: str) -> dict[float, tuple[int, int]]:
    """Return each magnitude's Type-I count over the sizing replicates, where all are recorded."""
    n = int(plan["sizing_replicates"])
    rates: dict[float, tuple[int, int]] = {}
    root = out / "sizing"
    if not root.exists():
        return rates
    for folder in sorted(root.glob("a*")):
        magnitude = float(folder.name[1:])
        directory = _sizing_dir(magnitude)
        if store.recorded_by_commit(out, directory, n).get(commit, 0) < n:
            continue
        records = store.read_records(out, directory, n, commit)
        rates[magnitude] = ec.type_i_count(float(r["p"]) for r in records)
    return rates


def sizing_of(out: Path, plan: Mapping[str, Any], commit: str) -> ec.SizingState:
    """Return the bisection's state from what is recorded."""
    return ec.sizing_state(
        sizing_rates(out, plan, commit), a_max=float(plan["a_max"]), steps=int(plan["sizing_steps"])
    )


def sizing_engine(plan: Mapping[str, Any]) -> str:
    """Return the plan's sizing engine, refusing one that is not its kind's (:data:`SIZING_ENGINE`).

    A plan written before the engine was recorded names none and is refused, so a sizing cannot
    resume on another engine than the one its kind is planned with.
    """
    engine = plan.get("sizing_engine")
    expected = SIZING_ENGINE.get(str(plan.get("kind")))
    if expected is None or engine != expected:
        raise ValueError(
            f"a {plan.get('kind')!r} plan sizes on the {expected!r} engine; this plan names "
            f"{engine!r}"
        )
    return expected


def sizing_match(
    plan: Mapping[str, Any],
    *,
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    index: ArchiveIndex,
    seed: int,
    replicate: int,
) -> tuple[MatchedWindow, ...]:
    """Return a sizing replicate's §4.5 match on the coverage index, as ``size`` draws it.

    Every event's window in registry order, matched with the occupancy carried
    (``match_contrast``, τ_s = 3) over the plan's span, on the replicate's own stream
    (:func:`~gcpsig.controls.runners.e_calibration.sizing_match_rng`).
    """
    first, last = _span(plan)
    return match_contrast(
        [(p.t_start, p.duration_seconds) for p in planned],
        tau=SUBPATH_TAU_HEADLINE,
        index=index,
        first_day=first,
        last_day=last,
        registry=registry,
        rng=ec.sizing_match_rng(seed, replicate),
    )


def sizing_reads_owed(out: Path, plan: Mapping[str, Any], commit: str) -> tuple[float, ...]:
    """Return the magnitudes the sizing reads next, in order; empty once nothing is owed.

    The bisection's next magnitude (:func:`sizing_of`), and on a sizing reach probe's plan each of
    its diagnostic reads beyond the bracket (``diagnostic_magnitudes``) not yet recorded in full.
    Any other plan owes at most its bisection's one magnitude a round.
    """
    state = sizing_of(out, plan, commit)
    owed: tuple[float, ...] = () if state.next_magnitude is None else (float(state.next_magnitude),)
    if plan["kind"] == PROBE:
        done = sizing_rates(out, plan, commit)
        owed += tuple(float(a) for a in plan["diagnostic_magnitudes"] if float(a) not in done)
    return owed


def _sizing_match_record(replicate: int) -> dict[str, Any]:
    """Return a sizing replicate's match: the one recorded, else drawn now and recorded once."""
    w = _WORKER
    out, plan, commit, seed = w["out"], w["plan"], w["commit"], int(w["seed"])
    path = store.record_path(out, _sizing_dir(None), replicate)
    if path.exists():
        recorded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["record"]
        return recorded
    started = time.perf_counter()
    matched = sizing_match(
        plan,
        registry=w["registry"],
        planned=w["planned"],
        index=w["index"],
        seed=seed,
        replicate=replicate,
    )
    matching = {"wall_s": time.perf_counter() - started, "peak_rss_gb": ec.peak_rss_gb()}
    match = {
        **ec.sizing_record(replicate, w["planned"], matched),
        "seed": seed,
        "pieces": {"matching": matching},
    }
    _write(out, _sizing_dir(None), match, commit)
    return match


def _size_one(unit: tuple[int, tuple[float, ...]]) -> list[dict[str, Any]]:
    """Score one sizing replicate at each of its owed magnitudes, every one on the same match.

    The match is drawn (or read) once (:func:`_sizing_match_record`), and each magnitude reads it
    at the replicate's one trial key and one permutation seed: every difference between the
    magnitudes is paired (common random numbers).
    """
    replicate, magnitudes = unit
    w = _WORKER
    plan, seed, engine = w["plan"], int(w["seed"]), w["engine"]
    match = _sizing_match_record(replicate)
    records = []
    for magnitude in magnitudes:
        archive = ec.TrialArchive(
            w["index"], ec.sizing_trial_key(seed, replicate), magnitude=magnitude
        )
        p, pieces = ec.sizing_p(
            match,
            source=archive.window,
            c_phi=float(plan["c_phi"]),
            n_permutations=int(plan["n_permutations"]),
            seed=ec.sizing_test_a_seed(seed, replicate),
            engine=engine,
            exploratory_reason=plan["exploratory_reason"],
        )
        records.append(
            {
                "replicate": replicate,
                "magnitude": magnitude,
                "seed": seed,
                "engine": engine,
                "p": p,
                "pieces": pieces,
            }
        )
    return records


def cmd_size(args: argparse.Namespace) -> int:
    """Read the sizing replicates at the magnitudes owed (:func:`sizing_reads_owed`)."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    engine = sizing_engine(plan)
    owed = sizing_reads_owed(out, plan, commit)
    if not owed:
        state = sizing_of(out, plan, commit)
        print(f"sizing done: a = {state.sized} (reachable: {state.reachable}); path {state.path}")
        return 0
    todo = []
    for s in _mine(range(int(plan["sizing_replicates"])), args.task, args.tasks):
        magnitudes = tuple(a for a in owed if not store.recorded(out, _sizing_dir(a), s, commit))
        if magnitudes:
            todo.append((s, magnitudes))
    print(f"sizing at a = {list(owed)} on the {engine} engine: {len(todo)} replicates here")
    registry, planned = _registry(plan)
    _WORKER.update(
        out=out,
        plan=plan,
        commit=commit,
        registry=registry,
        planned=planned,
        index=_index(plan),
        seed=plan["seed"],
        engine=engine,
    )

    def write(records: list[dict[str, Any]]) -> None:
        for record in records:
            _write(out, _sizing_dir(record["magnitude"]), record, commit)
            print(
                f"sizing a = {record['magnitude']} {record['replicate']}: p = {record['p']:.4f}",
                flush=True,
            )

    _pool_map(_size_one, todo, args.workers, write)
    return PENDING if sizing_reads_owed(out, plan, commit) else 0


# ---------------------------------------------------------------------------------------- run


def _check_dir(n: int, g: int, d: int, label: str) -> str:
    return f"checks/E{n:02d}/g{g:02d}/d{d:03d}/{label}"


def plant_of(out: Path, plan: Mapping[str, Any], commit: str) -> float:
    """Return the planted archive's magnitude: the pilot's provisional one, or the sized one."""
    if plan["kind"] == PILOT or plan.get("magnitude") is not None:
        return float(plan["magnitude"])
    state = sizing_of(out, plan, commit)
    if state.sized is None:
        raise ValueError(f"the plant is not sized (reachable: {state.reachable}); run size first")
    return float(state.sized)


def _check_seed(plan: Mapping[str, Any]) -> int | None:
    """Return the check's permutation seed: the registered one (None, RNG_SEED) unless the pilot's."""
    return None if int(plan["seed"]) == RNG_SEED else int(plan["seed"])


def _run_one(unit: tuple[int, int, int, str, int]) -> dict[str, Any]:
    n, g, d, label, replicate = unit
    w = _WORKER
    plan = w["plan"]
    epoch = {m.label: m for m in w["decided"][(n, g)]}[label]
    directory = _placement_dir(n, g, label)
    record = json.loads(
        store.record_path(w["out"], directory, replicate).read_text(encoding="utf-8")
    )
    key = ec.trial_key(int(plan["seed"]), g, d)
    archives = {
        "clean": ec.TrialArchive(w["index"], key).window,
        "planted": ec.TrialArchive(w["index"], key, magnitude=w["magnitude"]).window,
    }
    scored = ec.score_replicate(
        record["record"],
        epoch=epoch,
        replicate=replicate,
        archives=archives,
        c_phi=float(plan["c_phi"]),
        n_permutations=int(plan["n_permutations"]),
        seed=_check_seed(plan),
        exploratory_reason=plan["exploratory_reason"],
    )
    return {
        "replicate": replicate,
        "E": n,
        "set": g,
        "redraw": d,
        "epoch": label,
        "seed": int(plan["seed"]),
        "magnitude": w["magnitude"],
        "windows": epoch.n_events + ef.set_baselines(record["record"]),
        **scored,
    }


def check_units(
    plan: Mapping[str, Any], decided: Mapping[tuple[int, int], Sequence[MergedEpoch]]
) -> list[tuple[int, int, int, str, int]]:
    """Return every replicate of every check the plan owes, in a fixed order."""
    return [
        (n, g, d, m.label, r)
        for n in plan["epochs"]
        for g in range(int(plan["sets"]))
        for d in range(int(plan["redraws"]))
        for m in decided[(n, g)]
        for r in range(int(plan["replicates"]))
    ]


def cmd_run(args: argparse.Namespace) -> int:
    """Score this task's owed replicates on both archives."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    decided, owed = merge_plans(out, plan, commit)
    if owed:
        raise LookupError(f"placements are owed: {owed[:3]}; run place first")
    magnitude = plant_of(out, plan, commit)
    todo = [
        u
        for u in _mine(check_units(plan, decided), args.task, args.tasks)
        if not store.recorded(out, _check_dir(*u[:4]), u[4], commit)
    ]
    print(f"run at a = {magnitude}: {len(todo)} replicates here")
    _WORKER.update(out=out, plan=plan, decided=decided, index=_index(plan), magnitude=magnitude)
    started = time.monotonic()

    def write(record: dict[str, Any]) -> None:
        directory = _check_dir(record["E"], record["set"], record["redraw"], record["epoch"])
        _write(out, directory, record, commit)
        print(
            f"{directory} {record['replicate']}: p = {record['p']} at "
            f"{time.monotonic() - started:.0f} s",
            flush=True,
        )

    _pool_map(_run_one, todo, args.workers, write)
    return 0


# ------------------------------------------------------------------------------------ compose


def _records(out: Path, directory: str, n: int) -> list[dict[str, Any]]:
    docs = []
    for r in range(n):
        path = store.record_path(out, directory, r)
        if not path.exists():
            raise FileNotFoundError(f"{directory} replicate {r} is not recorded")
        docs.append(_read(path))
    return docs


def _checked(
    docs: Iterable[Mapping[str, Any]], *, seed: int, commit: str, pieces: Sequence[str], where: str
) -> list[dict[str, Any]]:
    records = []
    for doc in docs:
        failures = ec.record_failures(doc, seed=seed, commit=commit, pieces=pieces)
        if failures:
            raise ValueError(f"{where}: a record cannot be composed: {'; '.join(failures)}")
        records.append(dict(doc["record"]))
    return records


def _cost(entries: Sequence[Mapping[str, float]]) -> dict[str, Any]:
    walls = [float(e["wall_s"]) for e in entries]
    return {
        "n": len(walls),
        "wall_s_total": sum(walls),
        "wall_s_mean": sum(walls) / len(walls) if walls else None,
        "wall_s_max": max(walls) if walls else None,
        "peak_rss_gb_max": max((float(e["peak_rss_gb"]) for e in entries), default=None),
    }


#: The plan's fields a verdict echoes (``config_echo``), with the commit it was written at.
ECHOED: Final[tuple[str, ...]] = (
    "kind",
    "seed",
    "first",
    "last",
    "registry_sha256",
    "events",
    "egghosts",
    "central_plan_sha256",
    "thinning",
    "rosters_sha256",
    "replicates",
    "n_permutations",
    "epochs",
    "sets",
    "redraws",
    "sizing_replicates",
    "sizing_steps",
    "a_max",
    "magnitude",
    "c_phi",
    "sizing_engine",
    "exploratory_reason",
    "lock_state",
)


def _echo(out: Path, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Return the plan's construction as a record echoes it, with its commit and bytes' sha256."""
    echo = {key: plan.get(key) for key in ECHOED}
    echo.update(plan_commit=plan["git_commit"], plan_sha256=_sha256(out / PLAN_FILE))
    return echo


def _sizing_read(
    out: Path, plan: Mapping[str, Any], commit: str, magnitude: float, engine: str
) -> list[dict[str, Any]]:
    """Return one magnitude's p records, each checked as the plan's.

    Each is held to the plan's seed, ``commit``, its pieces' timings
    (:func:`~gcpsig.controls.runners.e_calibration.record_failures`) and the plan's engine.
    """
    records = _checked(
        _records(out, _sizing_dir(magnitude), int(plan["sizing_replicates"])),
        seed=int(plan["seed"]),
        commit=commit,
        pieces=("features", "test_a"),
        where=_sizing_dir(magnitude),
    )
    for rec in records:
        if rec.get("engine") != engine:
            raise ValueError(
                f"{_sizing_dir(magnitude)}: replicate {rec.get('replicate')} was scored on "
                f"the {rec.get('engine')!r} engine, not the plan's {engine!r}"
            )
    return records


def sizing_costs(
    out: Path,
    plan: Mapping[str, Any],
    commit: str,
    sizing: ec.SizingState,
    engine: str,
    costs: dict[str, list[dict[str, float]]],
) -> list[dict[str, Any]]:
    """Read every sizing record on ``sizing``'s path into ``costs``, refusing one that cannot vouch.

    Each read's p records (:func:`_sizing_read`) and each replicate's match are held to the plan's
    seed and ``commit`` with their pieces' timings
    (:func:`~gcpsig.controls.runners.e_calibration.record_failures`), and each p to the plan's
    engine. Returns the replicates' match records, as checked; none where nothing is read.
    """
    for magnitude, _, _ in sizing.path:
        for rec in _sizing_read(out, plan, commit, magnitude, engine):
            costs.setdefault("sizing_features", []).append(rec["pieces"]["features"])
            costs.setdefault("sizing_test_a", []).append(rec["pieces"]["test_a"])
    if not sizing.path:
        return []
    matches = _checked(
        _records(out, _sizing_dir(None), int(plan["sizing_replicates"])),
        seed=int(plan["seed"]),
        commit=commit,
        pieces=("matching",),
        where=_sizing_dir(None),
    )
    for rec in matches:
        costs.setdefault("sizing_matching", []).append(rec["pieces"]["matching"])
    return matches


def compose_probe(out: Path, plan: Mapping[str, Any], commit: str) -> ec.SizingReachResult:
    """Return the sizing reach probe's result: its first read's Type-I, interval and reach.

    Its records are read as :func:`compose` reads a sizing's (:func:`sizing_costs`), and a plan
    written at another commit than ``commit`` is refused. Whether it reaches is the bisection's
    first read at a_max alone (:func:`~gcpsig.controls.runners.e_calibration.sizing_reach`). Its
    diagnostic reads beyond the bracket are read the same way (:func:`_sizing_read`) and recorded
    as diagnosis that decides nothing
    (:func:`~gcpsig.controls.runners.e_calibration.diagnostic_beyond_bracket`), each beside the
    drift's first-order contrast from the replicates' matches
    (:func:`~gcpsig.controls.runners.e_calibration.span_positions`).

    Raises
    ------
    LookupError
        If the first read or a diagnostic read is not recorded on every replicate.
    """
    if plan.get("kind") != PROBE:
        raise ValueError(f"a {plan.get('kind')!r} plan is not the sizing reach probe's")
    if plan.get("git_commit") != commit:
        raise ValueError(
            f"the plan was written at {plan.get('git_commit')!r}, not at this commit {commit!r}"
        )
    engine = sizing_engine(plan)
    sizing = sizing_of(out, plan, commit)
    if sizing.reachable is None:
        raise LookupError(f"the sizing's first read is not recorded in full ({sizing.path}); size")
    beyond = [float(a) for a in plan["diagnostic_magnitudes"]]
    recorded = sizing_rates(out, plan, commit)
    missing = [a for a in beyond if a not in recorded]
    if missing:
        raise LookupError(f"the diagnostic reads at a = {missing} are not recorded in full; size")
    costs: dict[str, list[dict[str, float]]] = {}
    matches = sizing_costs(out, plan, commit, sizing, engine, costs)
    counts = {}
    for a in beyond:
        records = _sizing_read(out, plan, commit, a, engine)
        counts[a] = ec.type_i_count(float(r["p"]) for r in records)
        costs.setdefault("diagnostic_features", []).extend(r["pieces"]["features"] for r in records)
        costs.setdefault("diagnostic_test_a", []).extend(r["pieces"]["test_a"] for r in records)
    positions = [ec.span_positions(m) for m in matches]
    reach = ec.sizing_reach(sizing)
    reach["first_order_contrast"] = ec.first_order_contrast(positions, reach["a"])
    return ec.SizingReachResult(
        kind=PROBE,
        config_echo={**_echo(out, plan), "diagnostic_magnitudes": beyond},
        seed=int(plan["seed"]),
        c_phi=float(plan["c_phi"]),
        n_permutations=int(plan["n_permutations"]),
        sizing=ec.sizing_record_of(sizing, engine),
        reach=reach,
        diagnostic_beyond_bracket=ec.diagnostic_beyond_bracket(
            counts, positions, a_max=float(plan["a_max"])
        ),
        span_positions=ec.span_record(positions),
        cost={piece: _cost(entries) for piece, entries in sorted(costs.items())},
    )


def compose(
    out: Path,
    plan: Mapping[str, Any],
    commit: str,
    *,
    lock_state: Mapping[str, Any] | None = None,
) -> ec.ECalibrationResult:
    """Return the calibration's result from every record, refusing one that cannot vouch for it.

    A plan written at another commit than ``commit`` is refused, as a record is. Where a real run's
    or a stand-in's plant is sized and out of reach in the bracket, no check can run (``run``
    refuses), so none is read and nothing is selected.
    """
    if plan.get("git_commit") != commit:
        raise ValueError(
            f"the plan was written at {plan.get('git_commit')!r}, not at this commit {commit!r}"
        )
    seed = int(plan["seed"])
    replicates = int(plan["replicates"])
    engine = sizing_engine(plan)
    sizing = sizing_of(out, plan, commit)
    out_of_reach = plan.get("magnitude") is None and sizing.reachable is False
    decided, owed = ({}, []) if out_of_reach else merge_plans(out, plan, commit)
    if owed:
        raise LookupError(f"placements are owed: {owed[:3]}")
    costs: dict[str, list[dict[str, float]]] = {}
    per_window: dict[str, list[float]] = {}
    for (n, g), merged in decided.items():
        for m in merged:
            for rec in _checked(
                _records(out, _placement_dir(n, g, m.label), replicates),
                seed=seed,
                commit=commit,
                pieces=("matching",),
                where=_placement_dir(n, g, m.label),
            ):
                costs.setdefault("matching", []).append(rec["pieces"]["matching"])
    checks: list[dict[str, Any]] = []
    for n in [] if out_of_reach else plan["epochs"]:
        for g in range(int(plan["sets"])):
            plan_ng = decided[(n, g)]
            for d in range(int(plan["redraws"])):
                p_values: dict[str, dict[str, list[float]]] = {a: {} for a in ec.ARCHIVES}
                for m in plan_ng:
                    where = _check_dir(n, g, d, m.label)
                    pieces = [f"{p}_{a}" for a in ec.ARCHIVES for p in ("features", "test_a")]
                    for rec in _checked(
                        _records(out, where, replicates),
                        seed=seed,
                        commit=commit,
                        pieces=pieces,
                        where=where,
                    ):
                        for a in ec.ARCHIVES:
                            p_values[a].setdefault(m.label, []).append(float(rec["p"][a]))
                        for piece in pieces:
                            costs.setdefault(piece, []).append(rec["pieces"][piece])
                            if piece.startswith("features"):
                                per_window.setdefault(piece, []).append(
                                    float(rec["pieces"][piece]["wall_s"]) / int(rec["windows"])
                                )
                verdicts = {}
                for a in ec.ARCHIVES:
                    v = ec.check_verdict(
                        p_values[a],
                        plan=plan_ng,
                        c_phi=float(plan["c_phi"]),
                        n_permutations=int(plan["n_permutations"]),
                        seed=_check_seed(plan),
                        exploratory_reason=plan["exploratory_reason"],
                    )
                    verdicts[a] = v.adopt_era_augmented_match
                checks.append(
                    {
                        "E": n,
                        "set": g,
                        "redraw": d,
                        "merged_epochs": len(plan_ng),
                        "adopt": verdicts,
                    }
                )
    rates, selection = ec.rates_and_selection(checks, kind=str(plan["kind"]))
    sizing_costs(out, plan, commit, sizing, engine, costs)
    return ec.ECalibrationResult(
        kind=str(plan["kind"]),
        config_echo=_echo(out, plan),
        lock_state=None if lock_state is None else dict(lock_state),
        seed=seed,
        c_phi=float(plan["c_phi"]),
        magnitude=plan["magnitude"] if plan.get("magnitude") is not None else sizing.sized,
        sizing=ec.sizing_record_of(sizing, engine),
        rates=rates,
        selection=selection,
        no_selection=ec.no_selection_of(sizing, selection),
        checks=checks,
        merged_epoch_counts={f"E{n:02d}/g{g:02d}": len(m) for (n, g), m in sorted(decided.items())},
        cost={piece: _cost(entries) for piece, entries in sorted(costs.items())},
        features_s_per_window={
            piece: sum(v) / len(v) for piece, v in sorted(per_window.items()) if v
        },
    )


def cmd_compose(args: argparse.Namespace) -> int:
    """Compose the rates, the selection, the sizing and the prices; write the verdict once.

    A real run's result is read first as K's writer reads it
    (:func:`~gcpsig.controls.runners.e_calibration.verdict_failures`, at the c it ran at), and one
    that does not read is not written and exits 1. A real run whose plant is out of reach in the
    bracket is written: it reads, and K's writer refuses it as undecided.
    """
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    if plan["kind"] == PROBE:
        return _compose_probe(out, plan, commit)
    lock_state = _admitted(str(plan["kind"]))
    result = compose(out, plan, commit, lock_state=lock_state)
    unmoved(commit, Path(__file__))
    as_read = {
        "control_id": ec.E_CALIBRATION_ID,
        "git_commit": commit,
        "result": json.loads(json.dumps(dataclasses.asdict(result))),
    }
    failures = ec.verdict_failures(as_read, c_phi=None)
    if plan["kind"] == REAL and failures:
        print("refused: the verdict would not read: " + "; ".join(failures), file=sys.stderr)
        return 1
    write_verdict(
        result,
        out / RESULT_FILE,
        control_id=ec.E_CALIBRATION_ID,
        notes=f"§9.5's calibration of E, a {plan['kind']} run",
        git_commit=commit,
    )
    print(
        json.dumps(
            {"rates": result.rates, "selection": result.selection, "sizing": result.sizing},
            indent=1,
        )
    )
    if plan["kind"] != REAL:
        print(f"a {plan['kind']} run's verdict: K's writer refuses it ({failures[0]})")
    return 0


def _compose_probe(out: Path, plan: Mapping[str, Any], commit: str) -> int:
    """Write the sizing reach probe's record once, under its own id and file, and print its read."""
    probe = compose_probe(out, plan, commit)
    unmoved(commit, Path(__file__))
    write_verdict(
        probe,
        out / PROBE_RESULT_FILE,
        control_id=ec.SIZING_PROBE_ID,
        notes="§9.5's sizing reach probe: the sizing's first read alone, a dated measurement",
        git_commit=commit,
    )
    read = probe.reach
    print(
        f"sizing reach probe at a = {read['a']}: Type-I {read['type_i']['k']} of "
        f"{read['type_i']['n']}, 95% interval {read['type_i']['interval']}; reaches "
        f"{read['target']}: {read['reaches']}; first-order contrast "
        f"{read['first_order_contrast']['mean']:.4%}"
    )
    for d in probe.diagnostic_beyond_bracket["reads"]:
        print(
            f"  diagnosis beyond the bracket, decides nothing: a = {d['a']}: Type-I "
            f"{d['type_i']['k']} of {d['type_i']['n']}, 95% interval {d['type_i']['interval']}; "
            f"first-order contrast {d['first_order_contrast']['mean']:.4%}"
        )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print what is recorded, by step."""
    out = Path(args.out)
    plan = _plan(out)
    commit = _start()
    decided, owed = merge_plans(out, plan, commit)
    print(f"merge plans decided: {len(decided)}; groups owed placements: {len(owed)}")
    state = sizing_of(out, plan, commit)
    print(f"sizing: path {state.path}, next {state.next_magnitude}, sized {state.sized}")
    if not owed:
        units = check_units(plan, decided)
        done = sum(store.record_path(out, _check_dir(*u[:4]), u[4]).exists() for u in units)
        print(f"checks: {done} of {len(units)} replicates recorded")
    return 0


# -------------------------------------------------------------------------------------- main


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("plan")
    kind = p.add_mutually_exclusive_group(required=True)
    kind.add_argument("--real", action="store_true", help="§9.5's calibration, after R")
    kind.add_argument("--pilot", action="store_true", help="the pre-R pilot, its shape fixed")
    kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
    kind.add_argument(
        "--sizing-probe", action="store_true", help="the sizing's first read alone, pre-R"
    )
    p.add_argument("--registry", required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--egghosts", default=None, help="the egg-host locked file")
    source.add_argument("--snapshot", default=None, help="the egg-host snapshot (a draft)")
    p.add_argument("--central-plan", default=None, help="§9.4's lock-in central plan")
    p.add_argument("--event-set-verdict", default=None, help="§9.1's verdict: the selected c")
    p.add_argument("--out", required=True)
    p.add_argument("--epochs", type=int, nargs="+", default=None)
    p.add_argument("--sets", type=int, default=None)
    p.add_argument("--redraws", type=int, default=None)
    p.add_argument("--sizing-replicates", type=int, default=None)
    p.add_argument("--sizing-steps", type=int, default=None)
    p.add_argument("--a-max", type=float, default=None)
    p.add_argument("--magnitude", type=float, default=None, help="a fixed plant (a stand-in)")
    p.add_argument("--c-phi", type=float, default=None)
    p.add_argument("--first", default=None)
    p.add_argument("--last", default=None)
    p.add_argument("--replicates", type=int, default=None)
    p.add_argument("--permutations", type=int, default=None)
    p.add_argument("--exploratory-reason", default=None)
    p.set_defaults(fn=cmd_plan)
    for name, fn in (("place", cmd_place), ("size", cmd_size), ("run", cmd_run)):
        s = sub.add_parser(name)
        s.add_argument("--task", type=int, default=0)
        s.add_argument("--tasks", type=int, default=1)
        s.add_argument("--workers", type=int, default=1)
        s.add_argument("--out", required=True)
        s.set_defaults(fn=fn)
    for name, fn in (("compose", cmd_compose), ("status", cmd_status)):
        s = sub.add_parser(name)
        s.add_argument("--out", required=True)
        s.set_defaults(fn=fn)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; ``place`` and ``size`` exit 4 while a round is owed."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
